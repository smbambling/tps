"""D-84: what an overwritten image tag ships, read from its build steps, pure.

ISC publishes `internetsystemsconsortium/bind9:9.18` only, overwritten on every release, so
the tag names no patch version. Its build steps do: `ARG BIND9_VERSION=9.18.50`. Official
images say the same with `ENV` (`NGINX_VERSION`, `PYTHON_VERSION`).

Every `ARG` and `ENV` named `<NAME>_VERSION` whose value reads as a version is a variable;
`<NAME>` is matched with a content's product ID, display name or source key, ignoring case
and punctuation (`BIND9_VERSION` → bind9). A variable the image product names for a content
wins over a guess; one that matches no content is ignored. TPS never pulls, builds or runs
an image: the providers read the step text and the config file only.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from tps.domain import image_tags, versions
from tps.schemas.common import ImageSource, PackageType
from tps.schemas.evidence import ImageConfigEvidence, ImageConfigVariable, ImageTagsEvidence
from tps.schemas.images import ConfigProposal, ContentInside, PinSuggestion
from tps.schemas.inventory import SoftwareProductDraft

# The legacy builder's prefix on a step (`/bin/sh -c #(nop)  ENV NGINX_VERSION=1.27.3`).
_NOP = re.compile(r"^\s*(?:/bin/sh\s+-c\s+)?#\(nop\)\s*")
_BUILDKIT = re.compile(r"\s+# buildkit\s*$")
_STEP = re.compile(r"^\s*(ARG|ENV)\s+(.*)$", re.IGNORECASE | re.DOTALL)
_NAME = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)_VERSION$")
_PAIR = re.compile(r"""([A-Za-z_][A-Za-z0-9_]*)=("[^"]*"|'[^']*'|\S*)""")
_LEADING = re.compile(r"^[vV]?(\d+(?:\.\d+)+)(.*)$")
_PRE = re.compile(r"^[-.~]?(?:a|b|alpha|beta|rc|dev|pre|preview)\d*", re.IGNORECASE)
_NAMING = re.compile(r"^[A-Za-z][A-Za-z0-9_]*_VERSION$")


def as_version(value: str) -> str | None:
    """The version a value reads as (`17.2-1.pgdg120+1` → 17.2), or None: no dotted
    version first, or a pre-release (`3.14.0rc1`)."""
    m = _LEADING.match(value.strip().strip("\"'"))
    if m is None or _PRE.match(m[2]):
        return None
    if m[2][:1].isalnum():
        return None  # `1.2abc`: not a version
    return m[1]


def _pairs(instruction: str, rest: str) -> list[tuple[str, str]]:
    parts = rest.strip().split(None, 1)
    if not parts:
        return []
    if "=" not in parts[0]:
        # `ENV NAME value` (the legacy form); `ARG NAME` with no default names nothing.
        if instruction == "ENV" and len(parts) == 2:
            return [(parts[0], parts[1].strip())]
        return []
    return [(k, v.strip("\"'")) for k, v in _PAIR.findall(rest)]


def version_variables(steps: Iterable[str], env: Iterable[str] = ()) -> list[ImageConfigVariable]:
    """Each `<NAME>_VERSION` `ARG` or `ENV` in the build steps' text (a later definition
    wins), then the config's `Env` (`NAME=value`). Other steps (buildkit's
    `RUN |4 A=1 … /bin/sh -c …` among them) are ignored."""
    found: dict[str, ImageConfigVariable] = {}
    for step in steps:
        m = _STEP.match(_BUILDKIT.sub("", _NOP.sub("", step, count=1)))
        if m is None:
            continue
        kind = "ARG" if m[1].upper() == "ARG" else "ENV"
        for name, value in _pairs(kind, m[2]):
            v = as_version(value) if _NAME.match(name) else None
            if v is not None:
                found[name] = ImageConfigVariable(name=name, value=v, instruction=kind)
    for item in env:
        name, sep, value = item.partition("=")
        v = as_version(value) if sep and _NAME.match(name) else None
        if v is not None and name not in found:
            found[name] = ImageConfigVariable(name=name, value=v, instruction="ENV")
    return list(found.values())


def well_named(name: str) -> bool:
    """A variable name TPS can read: `<NAME>_VERSION`."""
    return _NAMING.match(name.strip()) is not None


# --- Which variable names which content ---


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


@dataclass(frozen=True)
class Content:
    """A content of the build, as matching needs it."""

    product_id: str
    display_name: str
    recorded_version: str | None
    source_keys: tuple[str, ...] = ()  # `bind-9` from `endoflife:bind-9`


def source_keys(refs: Iterable[str | None]) -> tuple[str, ...]:
    """`endoflife:bind-9` → `bind-9`; `github:isc-projects/bind9` → `bind9`."""
    out: list[str] = []
    for r in refs:
        if r and ":" in r:
            key = r.split(":", 1)[1].strip()
            if key:
                out.append(key.rsplit("/", 1)[-1])
    return tuple(out)


def match(
    variables: Sequence[ImageConfigVariable],
    contents: Sequence[Content],
    named: Mapping[str, str] | None = None,
) -> dict[str, ImageConfigVariable]:
    """Content product ID → its variable: the one the image product names for it first
    (case ignored), else `<NAME>` matched with its product ID, display name or source key.
    A content with a named variable the image doesn't define has none (never a guess)."""
    by_name = {v.name.casefold(): v for v in variables}
    out: dict[str, ImageConfigVariable] = {}
    for c in contents:
        wanted = (named or {}).get(c.product_id, "").strip()
        if wanted:
            if (v := by_name.get(wanted.casefold())) is not None:
                out[c.product_id] = v
            continue
        keys = {_norm(c.product_id), _norm(c.display_name), *(_norm(k) for k in c.source_keys)}
        keys.discard("")
        for v in variables:
            m = _NAME.match(v.name)
            if m and _norm(m[1]) in keys:
                out[c.product_id] = v
                break
    return out


# --- What the reading shows ---


@dataclass(frozen=True)
class Shipped:
    """One content's version as the image's build steps state it."""

    product_id: str
    name: str  # the content's display name
    recorded: str | None
    variable: ImageConfigVariable
    newer: bool  # newer than the recorded version: the build's same-line update


def _newer(a: str, b: str | None) -> bool:
    va, vb = versions.parse(a), versions.parse(b)
    return va is not None and vb is not None and va.key > vb.key


def _same(a: str, b: str | None) -> bool:
    va, vb = versions.parse(a), versions.parse(b)
    return va is not None and vb is not None and va.key == vb.key


def shipped(
    reading: ImageConfigEvidence | None,
    contents: Sequence[Content],
    named: Mapping[str, str] | None = None,
) -> list[Shipped]:
    """Each content the reading names, in the build's order (a reading equal to the
    recorded version says nothing new and is left out)."""
    if reading is None:
        return []
    found = match(reading.variables, contents, named)
    out: list[Shipped] = []
    for c in contents:
        v = found.get(c.product_id)
        if v is None or _same(v.value, c.recorded_version):
            continue
        out.append(
            Shipped(
                c.product_id,
                c.display_name,
                c.recorded_version,
                v,
                _newer(v.value, c.recorded_version),
            )
        )
    return out


def ships_text(items: Sequence[Shipped]) -> str | None:
    """`bind9 9.18.50`: what a re-pull brings (the newer readings), or None."""
    newer = [f"{s.name} {s.variable.value}" for s in items if s.newer]
    return ", ".join(newer) or None


def short_digest(digest: str) -> str:
    algo, _, hexa = digest.partition(":")
    return f"{algo}:{hexa[:12]}" if hexa else digest[:19]


def note(tag: str, reading: ImageConfigEvidence, items: Sequence[Shipped]) -> str | None:
    """The hover: each variable with its digest and when it was read; a reading that is
    not newer than the recorded version is a note only."""
    if not items:
        return None
    read_on: date = reading.retrieved_at.date()
    where = (
        f"{short_digest(reading.digest)}, read {read_on.isoformat()} from {reading.provider_name}"
    )
    lines: list[str] = []
    for s in items:
        stated = f"{s.variable.instruction} {s.variable.name}={s.variable.value}"
        if s.newer:
            lines.append(
                f"Re-pull {tag}: ships {s.name} {s.variable.value} "
                f"({stated} in its build steps, {where})"
            )
        else:
            lines.append(
                f"{tag}'s build steps state {stated}, not newer than the recorded "
                f"{s.name} {s.recorded or 'with no version'} ({where})"
            )
    return "\n".join(lines)


# --- The snapshot's index ---


@dataclass(frozen=True)
class Index:
    """The stored readings by (image product, tag), each image product's named variables,
    and each software product's source keys for matching."""

    readings: Mapping[tuple[str, str], ImageConfigEvidence]
    variables: Mapping[str, Mapping[str, str]]
    source_keys: Mapping[str, tuple[str, ...]]

    def read(
        self, product_id: str, tag: str, inside: Iterable[tuple[str, str, str | None]]
    ) -> tuple[ImageConfigEvidence | None, list[Shipped]]:
        """`inside`: (product ID, display name, recorded version) per content."""
        reading = self.readings.get((product_id, tag.strip()))
        if reading is None:
            return None, []
        contents = [
            Content(pid, name, version, self.source_keys.get(pid, ()))
            for pid, name, version in inside
        ]
        return reading, shipped(reading, contents, self.variables.get(product_id))


EMPTY = Index({}, {}, {})


def config_reads(
    products: Iterable[SoftwareProductDraft],
    tags: Mapping[str, ImageTagsEvidence],
    last: Mapping[tuple[str, str], ImageConfigEvidence],
) -> list[tuple[str, str, str]]:
    """D-84 on Refresh evidence: (image product, tag, digest) for each external build
    whose tag `image_tags.needs_config_read` selects, after the tags were fetched."""
    out: list[tuple[str, str, str]] = []
    for p in products:
        if p.package_type != PackageType.IMAGE or p.image_source != ImageSource.EXTERNAL:
            continue
        ev = tags.get(p.product_id)
        for b in p.builds:
            tag = b.tag.strip()
            prior = last.get((p.product_id, tag))
            contents = [c.version for c in b.contents]
            if ev is None or not image_tags.needs_config_read(
                tag, contents, ev, prior.digest if prior else None
            ):
                continue
            current = next(t for t in ev.tags if t.name == tag)
            assert current.digest is not None
            out.append((p.product_id, tag, current.digest))
    return out


# --- The Builds editor's suggestions ---


def editor_proposals(
    tag: str,
    reading: ImageConfigEvidence | None,
    inside: Sequence[ContentInside],
    catalog: Mapping[str, tuple[str, tuple[str, ...]]],
    named: Mapping[str, str] | None,
) -> list[ConfigProposal]:
    """D-84: each content the tag's last reading names, to tick. `catalog`: product ID →
    (display name, source references). Only for a tag less precise than its contents."""
    text = tag.strip()
    if reading is None or not image_tags.less_precise(text, [c.recorded_version for c in inside]):
        return []
    contents = [
        Content(
            c.product_id,
            catalog.get(c.product_id, (c.product_id, ()))[0],
            c.recorded_version,
            source_keys(catalog.get(c.product_id, ("", ()))[1]),
        )
        for c in inside
    ]
    found = match(reading.variables, contents, named)
    read_on = reading.retrieved_at.date().isoformat()
    out: list[ConfigProposal] = []
    for c, row in zip(contents, inside, strict=True):
        v = found.get(c.product_id)
        if v is None:
            continue
        out.append(
            ConfigProposal(
                product_id=c.product_id,
                product_name=c.display_name,
                version=v.value,
                variable=v.name,
                instruction=v.instruction,
                reason=(
                    f"{v.instruction} {v.name}={v.value} in {text}'s build steps, read {read_on}"
                ),
                state="inside" if _same(v.value, c.recorded_version) else "differs",
                existing_installation_id=row.installation_id,
                existing_version=c.recorded_version,
                newer=_newer(v.value, c.recorded_version),
            )
        )
    return out


def pin_suggestion(
    tag: str, contents: Sequence[str | None], tags: ImageTagsEvidence | None
) -> PinSuggestion | None:
    """D-84 (2): a less precise tag with a more precise one listed in its line: pin it."""
    text = tag.strip()
    if tags is None or tags.not_checked or not image_tags.less_precise(text, contents):
        return None
    pin = image_tags.precise_tag(text, tags.tags)
    if pin is None:
        return None
    current = next((t for t in tags.tags if t.name == text), None)
    same = current is not None and current.digest is not None and current.digest == pin.digest
    why = "the same image" if same else f"the newest in {text}'s line"
    return PinSuggestion(
        tag=pin.name,
        reason=(
            f"{tags.provider_name} lists {pin.name}, {why}: pin it so the tag names its version."
        ),
    )
