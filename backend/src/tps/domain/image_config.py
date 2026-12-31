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

from tps.domain import image_contents, image_tags, versions
from tps.schemas.common import ImageSource, PackageType
from tps.schemas.evidence import (
    ImageConfigEvidence,
    ImageConfigVariable,
    ImageDistro,
    ImageTagsEvidence,
)
from tps.schemas.images import (
    ConfigProposal,
    ContentInside,
    DistroProposal,
    PinSuggestion,
    ProposalState,
)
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


short_digest = image_tags.short_digest


def same_digest(a: str | None, b: str | None) -> bool:
    x, y = (a or "").strip().lower(), (b or "").strip().lower()
    return bool(x) and x == y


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
    catalog: Sequence[image_contents.CatalogProduct] = ()  # D-85: the distro's product

    def read(
        self,
        product_id: str,
        tag: str,
        inside: Iterable[tuple[str, str, str | None]],
        digest: str | None = None,
    ) -> tuple[ImageConfigEvidence | None, list[Shipped]]:
        """`inside`: (product ID, display name, recorded version) per content. D-86:
        compared per copy: a build whose `digest` is the one read is that image already, so
        a re-pull brings nothing."""
        reading = self.readings.get((product_id, tag.strip()))
        if reading is None:
            return None, []
        if same_digest(digest, reading.digest):
            return reading, []
        contents = [
            Content(pid, name, version, self.source_keys.get(pid, ()))
            for pid, name, version in inside
        ]
        return reading, shipped(reading, contents, self.variables.get(product_id))

    def distro_note(
        self,
        product_id: str,
        tag: str,
        tags: ImageTagsEvidence | None,
        recorded_digest: str | None,
        marked: tuple[str, str, str | None] | None,
    ) -> tuple[str | None, str | None]:
        """D-85: the build's differing-distro note and its hover (the source). `marked`:
        (product ID, display name, recorded version) of the content marked as its distro."""
        found = distro(tag, tags, self.readings.get((product_id, tag.strip())), recorded_digest)
        text = distro_note(found, marked, self.catalog)
        return (text, found.hover) if text and found else (None, None)


EMPTY = Index({}, {}, {})


@dataclass(frozen=True)
class ConfigRead:
    """D-84 and D-85: one reading of a tag's build steps, at most one per tag and digest.
    `version`: D-84 selects it (it gives the distro too, with no further request); else it
    is a distro read only. `marked`: the build marks a distro, or the last reading was
    stored before M73 (read after the unmarked builds on a first refresh)."""

    product_id: str
    tag: str
    digest: str
    version: bool
    marked: bool = False


def config_reads(
    products: Iterable[SoftwareProductDraft],
    tags: Mapping[str, ImageTagsEvidence],
    last: Mapping[tuple[str, str], ImageConfigEvidence],
) -> list[ConfigRead]:
    """On Refresh evidence, after the tags were fetched: each external build whose tag
    `image_tags.needs_config_read` (D-84) or `needs_distro_read` (D-85) selects, merged so a
    tag is read once per digest (D-86: however many copies record it). In the order the
    budget spends them: version reads, then distro reads of builds with no distro marked,
    then the rest."""
    found: dict[tuple[str, str], ConfigRead] = {}
    for p in products:
        if p.package_type != PackageType.IMAGE or p.image_source != ImageSource.EXTERNAL:
            continue
        ev = tags.get(p.product_id)
        for b in p.builds:
            tag = b.tag.strip()
            prior = last.get((p.product_id, tag))
            digest = prior.digest if prior else None
            contents = [c.version for c in b.contents]
            version = image_tags.needs_config_read(tag, contents, ev, digest)
            distro = image_tags.needs_distro_read(
                tag, ev, digest, prior.distro_checked if prior else False
            )
            current = image_tags.current_digest(tag, ev)
            if not (version or distro) or current is None:
                continue
            marked = any(c.distro for c in b.contents) or (
                prior is not None and not prior.distro_checked
            )
            # D-86: copies of one tag share its one read (the tag's current digest).
            was = found.get((p.product_id, tag))
            if was is not None:
                version, marked = version or was.version, marked and was.marked
            found[(p.product_id, tag)] = ConfigRead(p.product_id, tag, current, version, marked)
    out = list(found.values())
    return sorted(out, key=lambda r: (not r.version, r.marked))


def spend(
    reads: Sequence[ConfigRead], remaining: int | None, reserve: int
) -> tuple[list[ConfigRead], list[ConfigRead]]:
    """D-85's budget for distro-only reads on Docker Hub: (made, deferred). Reads run while
    the remaining-request count stays above the reserve kept for tag lists and version
    reads; an unknown count (no Docker Hub reply this refresh) defers nothing."""
    if remaining is None:
        return list(reads), []
    room = max(0, remaining - reserve)
    return list(reads[:room]), list(reads[room:])


def budget_reason(provider: str, remaining: int | None, reserve: int) -> str:
    left = "no requests" if not remaining else f"{remaining} requests"
    return (
        f"{provider} had {left} left, at or under the {reserve} kept for tag lists and "
        "version reads; read at a later refresh"
    )


# --- D-85: the distro a build's tag ships ---

_DEBIAN_SH = re.compile(r"\bdebian\.sh\b(.*)$")
_QUOTED = re.compile(r"""'([^']*)'|"([^"]*)"|(\S+)""")
_MINIROOTFS = re.compile(r"\balpine-minirootfs-(\d+)\.(\d+)(?:\.\d+)?")
_LABEL = re.compile(r"^\s*LABEL\s+(.*)$", re.IGNORECASE | re.DOTALL)
_BASE_END = re.compile(r"^\s*(CMD|ENTRYPOINT)\b", re.IGNORECASE)
_UBUNTU_VERSION = "org.opencontainers.image.version"
_UBUNTU_REF = "org.opencontainers.image.ref.name"


def _clean(step: str) -> str:
    return _BUILDKIT.sub("", _NOP.sub("", step, count=1)).strip()


def _steps_distro(product: image_contents.Product, version: str, detail: str) -> ImageDistro:
    return ImageDistro(
        name=product.name,
        version=version,
        slug=product.slugs[0],
        source="build_steps",
        detail=detail,
    )


def distro_from_steps(
    steps: Sequence[str], labels: Mapping[str, str] | None = None
) -> ImageDistro | None:
    """D-85: the distro the base layer names, from the first build step: Debian's
    `# debian.sh --arch 'amd64' out/ 'trixie' …` (a codename), `ADD alpine-minirootfs-3.24.1…`;
    or an ubuntu base's `LABEL org.opencontainers.image.version=24.04` among its steps (up
    to its `CMD`), or that label with `ref.name=ubuntu` in the config's labels. Anything
    else (a flattened history, `scratch`, distroless, busybox) reads nothing."""
    cleaned = [c for c in (_clean(s) for s in steps) if c]
    first = cleaned[0] if cleaned else ""
    if m := _DEBIAN_SH.search(first):
        for q in _QUOTED.finditer(m[1]):
            word = next(g for g in q.groups() if g is not None).strip().lower()
            if word in image_contents.DEBIAN_CODENAMES:
                version = image_contents.DEBIAN_CODENAMES[word]
                return _steps_distro(image_contents.DEBIAN, version, f"debian.sh '{word}'")
        return None
    if m := _MINIROOTFS.search(first):
        return _steps_distro(image_contents.ALPINE, f"{m[1]}.{m[2]}", m[0])
    ubuntu_versions = set(image_contents.UBUNTU_CODENAMES.values())
    base: list[str] = []
    for c in cleaned:
        if _BASE_END.match(c):
            break
        base.append(c)
    launchpad = any(re.match(r"^ARG\s+LAUNCHPAD_BUILD_ARCH\b", c) for c in base)
    found: dict[str, str] = {}
    for c in base:
        if m := _LABEL.match(c):
            found.update((k, v.strip("\"'")) for k, v in _LABEL_PAIR.findall(m[1]))
    ref = found.get(_UBUNTU_REF, "").lower()
    version = found.get(_UBUNTU_VERSION, "")
    if (launchpad or ref == "ubuntu") and version in ubuntu_versions:
        return _steps_distro(image_contents.UBUNTU, version, f"{_UBUNTU_VERSION}={version}")
    lab = labels or {}
    version = lab.get(_UBUNTU_VERSION, "").strip()
    if lab.get(_UBUNTU_REF, "").strip().lower() == "ubuntu" and version in ubuntu_versions:
        return _steps_distro(image_contents.UBUNTU, version, f"{_UBUNTU_VERSION}={version}")
    return None


_LABEL_PAIR = re.compile(r"""([A-Za-z0-9_.\-]+)=("[^"]*"|'[^']*'|\S*)""")

SOURCE_TEXT = {
    "official_images": "from Docker's official-images list",
    "build_steps": "from the image's build steps",
}


@dataclass(frozen=True)
class Distro:
    """D-85: what a build's tag ships as its distro and whether it may be offered."""

    read: ImageDistro
    digest: str | None  # the digest the reading describes
    read_on: date | None
    # A suggestion only when the build's recorded digest equals the reading's or none is
    # recorded; otherwise a note ("The tag now ships Debian 13").
    trusted: bool
    # Read from the list only: the list can name a new distro before the image is rebuilt.
    list_only: bool

    @property
    def label(self) -> str:
        return f"{self.read.name} {self.read.version}"

    @property
    def hover(self) -> str:
        when = f", read {self.read_on.isoformat()}" if self.read_on else ""
        at = f" at {short_digest(self.digest)}" if self.digest else ""
        return f"{self.label} {SOURCE_TEXT[self.read.source]} ({self.read.detail}{at}{when})"


def distro(
    tag: str,
    tags: ImageTagsEvidence | None,
    reading: ImageConfigEvidence | None,
    recorded_digest: str | None,
) -> Distro | None:
    """The tag's distro: the build steps when they name one (they win over the list, which
    can change before the images are rebuilt), else the official-images list. Never for a
    tag that names its distro release (`-bookworm` stays D-72's fixed distro)."""
    text = tag.strip()
    if image_tags.names_distro(text):
        return None
    listed = image_contents.distro_from_official(text, tags.official_entries) if tags else None
    recorded = (recorded_digest or "").strip().lower() or None
    if reading is not None and reading.distro_checked and reading.distro is not None:
        d = reading.digest.lower()
        return Distro(
            reading.distro,
            reading.digest,
            reading.retrieved_at.date(),
            trusted=recorded is None or recorded == d,
            list_only=False,
        )
    if listed is None or tags is None:
        return None
    current = image_tags.current_digest(text, tags)
    return Distro(
        listed,
        current,
        tags.retrieved_at.date(),
        trusted=recorded is None or (current is not None and recorded == current.lower()),
        list_only=True,
    )


def _covers(recorded: str | None, read: str) -> bool:
    """A recorded 13.2 or 3.24.1 already says the read 13 or 3.24."""
    if not recorded:
        return False
    r = recorded.strip()
    return r == read or r.startswith(read + ".")


def matches_product(
    read: ImageDistro, product_id: str, catalog: Sequence[image_contents.CatalogProduct]
) -> bool:
    found = image_contents.match(image_contents.DISTROS[read.slug], catalog)
    return found is not None and found.product_id == product_id


def distro_note(
    found: Distro | None,
    marked: tuple[str, str, str | None] | None,
    catalog: Sequence[image_contents.CatalogProduct],
) -> str | None:
    """D-85's note on a build: a marked distro (product ID, name, recorded version) that
    differs from what the tag ships ("You recorded Debian 12; the tag now ships Debian
    13."), or, with none marked, a reading not offered as a suggestion (the build's digest
    is older). Never a finding, band or count."""
    if found is None:
        return None
    gap = (
        " Docker's official-images list names it; the image may not be rebuilt yet."
        if found.list_only
        else ""
    )
    if marked is None:
        return None if found.trusted else f"The tag now ships {found.label}.{gap}"
    pid, name, version = marked
    same = matches_product(found.read, pid, catalog)
    if same and (version is None or _covers(version, found.read.version)):
        return None
    recorded = f"{name} {version}" if version else name
    return f"You recorded {recorded}; the tag now ships {found.label}.{gap}"


# --- The Builds editor's suggestions ---


def editor_proposals(
    tag: str,
    reading: ImageConfigEvidence | None,
    inside: Sequence[ContentInside],
    catalog: Mapping[str, tuple[str, tuple[str, ...]]],
    named: Mapping[str, str] | None,
) -> list[ConfigProposal]:
    """D-84: each content the tag's last reading names, to tick. `catalog`: product ID →
    (display name, source references) of the catalog's software. Only for a tag less precise
    than its contents, or (D-86) a versioned tag with no version recorded inside. D-86: each
    variable matching a catalog product not inside (a named variable first) is offered as
    content to add; one matching several is skipped; one matching no product is listed as
    not in the catalog (named by its `<NAME>`, last), to add there first."""
    text = tag.strip()
    recorded = [c.recorded_version for c in inside]
    if reading is None or not image_tags.reads_steps(text, recorded):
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

    def reason(v: ImageConfigVariable) -> str:
        return f"{v.instruction} {v.name}={v.value} in {text}'s build steps, read {read_on}"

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
                reason=reason(v),
                state="inside" if _same(v.value, c.recorded_version) else "differs",
                existing_installation_id=row.installation_id,
                existing_version=c.recorded_version,
                newer=_newer(v.value, c.recorded_version),
            )
        )
    # D-86 (5): contents to add, from the variables no content inside took.
    taken = {v.name.casefold() for v in found.values()}
    here = {c.product_id for c in inside}
    outside = [
        Content(pid, name, None, source_keys(refs))
        for pid, (name, refs) in sorted(catalog.items(), key=lambda x: x[1][0].casefold())
        if pid not in here
    ]
    wanted = {pid: v.strip().casefold() for pid, v in (named or {}).items() if v.strip()}
    by_variable: dict[str, list[tuple[Content, ImageConfigVariable]]] = {}
    for pid, v in match(reading.variables, outside, named).items():
        if v.name.casefold() not in taken:
            c = next(c for c in outside if c.product_id == pid)
            by_variable.setdefault(v.name.casefold(), []).append((c, v))
    for name, hits in by_variable.items():
        chosen = [h for h in hits if wanted.get(h[0].product_id) == name] or hits
        taken.add(name)  # matched a product, even when ambiguous: never "not in the catalog"
        if len(chosen) != 1:
            continue
        c, v = chosen[0]
        out.append(
            ConfigProposal(
                product_id=c.product_id,
                product_name=c.display_name,
                version=v.value,
                variable=v.name,
                instruction=v.instruction,
                reason=reason(v),
                state="new",
            )
        )
    # D-86 (5, revised): a variable matching no catalog product, to add there first. One a
    # product's name guesses, or one the image names for a product, is never listed here.
    everyone = [*contents, *outside]
    taken |= {v.name.casefold() for v in match(reading.variables, everyone).values()}
    taken |= set(wanted.values())
    for v in reading.variables:
        named_as = _NAME.match(v.name)
        if v.name.casefold() in taken or named_as is None:
            continue
        taken.add(v.name.casefold())
        out.append(
            ConfigProposal(
                product_id=None,
                product_name=named_as.group(1).lower(),
                version=v.value,
                variable=v.name,
                instruction=v.instruction,
                reason=reason(v),
                state="not_in_catalog",
            )
        )
    return out


def pin_suggestion(
    tag: str, contents: Sequence[str | None], tags: ImageTagsEvidence | None
) -> PinSuggestion | None:
    """D-84 (2): a less precise tag (D-86: or an empty build of a versioned tag) with a more
    precise one listed in its line: pin it."""
    text = tag.strip()
    if tags is None or tags.not_checked or not image_tags.reads_steps(text, contents):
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


def editor_distro(
    tag: str,
    tags: ImageTagsEvidence | None,
    reading: ImageConfigEvidence | None,
    recorded_digest: str | None,
    inside: Sequence[ContentInside],
    catalog: Sequence[image_contents.CatalogProduct],
) -> tuple[DistroProposal | None, str | None, str | None]:
    """D-85 in the Builds editor: (the distro to tick, the note, the note's hover). With no
    distro marked, a trusted reading is offered (to add, or to mark a content already
    inside; "add it to the catalog" when the product is missing); a marked distro of the
    same product with no version is offered its version. A marked distro that differs, or a
    reading of another digest, is a note only: nothing changes until the user saves."""
    found = distro(tag, tags, reading, recorded_digest)
    if found is None:
        return None, None, None
    names = {c.product_id: c.display_name for c in catalog}
    marked_row = next((c for c in inside if c.is_os_layer), None)
    marked = (
        (
            marked_row.product_id,
            names.get(marked_row.product_id, marked_row.product_id),
            marked_row.recorded_version,
        )
        if marked_row
        else None
    )
    note_text = distro_note(found, marked, catalog)
    if note_text:
        return None, note_text, found.hover
    if not found.trusted:
        return None, None, None
    product = image_contents.DISTROS[found.read.slug]
    matched = image_contents.match(product, catalog)
    if marked_row is not None:
        if matched is None or marked_row.recorded_version:
            return None, None, None  # the marked distro already says it
        held: ContentInside | None = marked_row
    else:
        held = next((c for c in inside if matched and c.product_id == matched.product_id), None)
    state: ProposalState = (
        "not_in_catalog" if matched is None else "differs" if held is not None else "new"
    )
    return (
        DistroProposal(
            name=product.name,
            version=found.read.version,
            distro=True,
            reason=SOURCE_TEXT[found.read.source].capitalize(),
            product_id=matched.product_id if matched else None,
            product_name=matched.display_name if matched else None,
            state=state,
            existing_installation_id=held.installation_id if held else None,
            existing_version=held.recorded_version if held else None,
            lifecycle_source=f"endoflife:{product.slugs[0]}",
            source=found.read.source,
            hover=found.hover,
        ),
        None,
        None,
    )
