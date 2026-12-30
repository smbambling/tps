"""D-74: the containers a compose file names, pure (M60).

Reads the top-level `services` map of a pasted or uploaded `docker-compose.yml`: each key is
a container name, its `image` the container's image after `${VAR}` defaults (no `.env` is
read). Nothing is pulled, built or run. Each service is matched to a catalog container image
by repository and to one of its builds by tag, then against the draft's containers by name,
and listed for the user to tick.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

import yaml

from tps.domain import image_names
from tps.domain.dockerfile import CatalogImage, match, pull_name
from tps.domain.service_builds import CONTAINER_NAME
from tps.schemas.common import ImageSource, PackageType
from tps.schemas.images import ComposeRead, ComposeService, ComposeState
from tps.schemas.inventory import SetContainer, SoftwareProductDraft

MAX_CHARS = 256 * 1024

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class _Image:
    image: CatalogImage
    source: ImageSource
    tags: frozenset[str]
    digests: Mapping[str, str]  # digest → tag


class _Unread(ValueError):
    pass


class _Loader(yaml.SafeLoader):
    """Plain YAML (anchors and merge keys included) plus Compose's own `!reset` (the value
    is dropped) and `!override` (the value as written); any other tag is refused."""


def _reset(loader: yaml.SafeLoader, node: yaml.Node) -> None:
    return None


def _override(loader: yaml.SafeLoader, node: yaml.Node) -> object:
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node, deep=True)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_scalar(cast(yaml.ScalarNode, node))


_Loader.add_constructor("!reset", _reset)
_Loader.add_constructor("!override", _override)


def _interpolate(text: str) -> str:
    """Compose interpolation with no environment: `$$` is `$`, `${X:-w}` and `${X-w}` give
    `w` (itself interpolated), `${X:+w}` and `${X+w}` give nothing. `$X`, `${X}` and the
    required forms `${X:?e}` / `${X?e}` have no value: `_Unread` names them."""
    out: list[str] = []
    missing: list[str] = []
    i = 0
    while i < len(text):
        c = text[i]
        if c != "$":
            out.append(c)
            i += 1
            continue
        nxt = text[i + 1 : i + 2]
        if nxt == "$":
            out.append("$")
            i += 2
            continue
        if nxt == "{":
            depth, j = 1, i + 2
            while j < len(text) and depth:
                if text.startswith("${", j):
                    depth += 1
                    j += 2
                    continue
                if text[j] == "}":
                    depth -= 1
                j += 1
            if depth:
                raise _Unread("The image has a ${ with no closing }.")
            inner = text[i + 2 : j - 1]
            m = _NAME.match(inner)
            if not m:
                raise _Unread(f"${{{inner}}} is not a variable Compose reads.")
            name, rest = m.group(0), inner[m.end() :]
            if rest.startswith((":-", "-")):
                out.append(_interpolate(rest[2:] if rest.startswith(":-") else rest[1:]))
            elif rest.startswith((":+", "+")):
                pass
            elif rest == "" or rest.startswith((":?", "?")):
                missing.append(name)
            else:
                raise _Unread(f"${{{inner}}} is not a variable Compose reads.")
            i = j
            continue
        m = _NAME.match(text, i + 1)
        if m:
            missing.append(m.group(0))
            i = m.end()
            continue
        out.append("$")
        i += 1
    if missing:
        listed = ", ".join(dict.fromkeys(missing))
        raise _Unread(
            f"{listed} has no default and TPS reads no .env file, so the image can't be read. "
            "Give it a default (${NAME:-value}) or add this container by hand."
        )
    return "".join(out)


def catalog(products: Sequence[SoftwareProductDraft]) -> list[_Image]:
    """The catalog's container images with their full repositories, tags and digests. A
    custom image with no repository is matched by its name alone."""
    out: list[_Image] = []
    for p in sorted(products, key=lambda p: p.product_id):
        if p.package_type != PackageType.IMAGE:
            continue
        repo = ""
        if p.image_repository:
            try:
                repo = image_names.parse(p.image_repository).repository
            except image_names.InvalidImageName:
                continue
        tags = frozenset(b.tag.strip() for b in p.builds)
        digests = {b.digest: b.tag.strip() for b in p.builds if b.digest}
        out.append(
            _Image(CatalogImage(p.product_id, p.display_name, repo), p.image_source, tags, digests)
        )
    return out


def _find(
    name: image_names.ImageName, images: Sequence[_Image]
) -> tuple[_Image | None, str | None, str | None]:
    """The catalog image by repository (through a mirror, as D-71), else a custom image with
    no repository named like the image. Returns the image, the mirror and a note."""
    with_repo = [i.image for i in images if i.image.repository]
    found, registry, note = match(name, with_repo)
    if found is not None:
        return next(i for i in images if i.image is found), registry, None
    if note is not None:
        return None, None, note
    last = image_names.last_part(name.repository)
    bare = [i for i in images if not i.image.repository and i.image.display_name.lower() == last]
    if len(bare) == 1:
        return bare[0], None, None
    return None, None, None


def _service(
    key: str, spec: object, images: Sequence[_Image], draft: Mapping[str, SetContainer]
) -> ComposeService:
    existing = draft.get(key)
    have = existing.image if existing else None

    def unread(note: str, written: str | None = None) -> ComposeService:
        return ComposeService(
            name=key,
            written=written,
            image=None,
            repository=None,
            pull_name=None,
            tag=None,
            digest=None,
            registry=None,
            product_id=None,
            product_name=None,
            state="unread",
            existing=have,
            note=note,
        )

    if not isinstance(spec, dict):
        return unread("This service is not a map of settings, so it names no image.")
    s = cast(dict[str, Any], spec)
    notes: list[str] = []
    if not CONTAINER_NAME.fullmatch(key):
        notes.append(
            f"{key} is not a container name TPS accepts (a letter or digit, then letters, "
            "digits, _, . or -); rename it after adding."
        )
    profiles = s.get("profiles")
    if isinstance(profiles, list) and profiles:
        listed = ", ".join(str(p) for p in cast(list[object], profiles))
        notes.append(f"Only in the profile {listed}: Compose starts it only with that profile.")
    raw = s.get("image")
    if raw is None:
        if "build" in s:
            note = " ".join(
                [
                    "Built here (build with no image): pick its custom build in the catalog.",
                    *notes,
                ]
            )
            return unread(note).model_copy(update={"state": "built_here"})
        if "extends" in s:
            return unread(
                " ".join(["Its image comes from extends, which TPS doesn't follow.", *notes])
            )
        return unread(" ".join(["This service names no image.", *notes]))
    if not isinstance(raw, str):
        return unread("The image is not text, so it names no image.")
    written = raw
    try:
        reference = _interpolate(written).strip()
    except _Unread as exc:
        return unread(" ".join([str(exc), *notes]), written)
    try:
        name = image_names.parse(reference)
    except image_names.InvalidImageName as exc:
        return unread(" ".join([str(exc), *notes]), written)
    tag, digest = name.tag, name.digest
    if tag is None and digest is None:
        tag = "latest"
        notes.insert(0, "No tag, so Docker uses latest. Pin a tag, such as one with the distro.")
    if "extends" in s:
        notes.append("It also extends another service, which TPS doesn't follow.")
    found, registry, ambiguous = _find(name, images)
    state: ComposeState
    build_tag = tag
    if found is None:
        state = "not_in_catalog"
        if ambiguous:
            notes.insert(0, ambiguous)
    else:
        if tag is None and digest is not None:
            build_tag = found.digests.get(digest)
        if build_tag is None or build_tag not in found.tags:
            state = "tag_not_build"
        elif have is None:
            state = "new"
        elif have.product_id == found.image.product_id and have.tag == build_tag:
            state = "inside"
        else:
            state = "differs"
    return ComposeService(
        name=key,
        written=written,
        image=reference,
        repository=name.repository,
        pull_name=pull_name(name.repository),
        tag=build_tag if found is not None and build_tag else tag,
        digest=digest,
        registry=registry,
        product_id=found.image.product_id if found else None,
        product_name=found.image.display_name if found else None,
        state=state,
        existing=have,
        note=" ".join(notes) or None,
    )


def read(
    text: str,
    products: Sequence[SoftwareProductDraft],
    draft: Sequence[SetContainer] = (),
) -> ComposeRead:
    """Every service in the file as a container to tick, matched to the catalog's images
    and builds and to the draft's containers by name."""
    if len(text) > MAX_CHARS:
        return ComposeRead(
            notes=[f"The compose file is over {MAX_CHARS // 1024} KB; TPS reads up to that size."]
        )
    try:
        doc: object = yaml.load(text, Loader=_Loader)  # a SafeLoader
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (line {mark.line + 1})" if mark is not None else ""
        return ComposeRead(notes=[f"The file is not valid YAML{where}, so nothing was read."])
    if not isinstance(doc, dict):
        return ComposeRead(notes=["The file is not a compose file: it holds no services map."])
    top = cast(dict[str, Any], doc)
    notes: list[str] = []
    if top.get("include"):
        notes.append("The file includes other compose files, which TPS doesn't follow.")
    services = top.get("services")
    if not isinstance(services, dict) or not services:
        return ComposeRead(notes=[*notes, "No services found."])
    images = catalog(products)
    by_name = {c.name: c for c in draft}
    out = [
        _service(str(k), v, images, by_name)
        for k, v in cast(dict[object, object], services).items()
    ]
    kept = [c.name for c in draft if c.name not in {s.name for s in out}]
    if kept:
        notes.append(f"In the draft but not in this file, kept: {', '.join(kept)}.")
    return ComposeRead(services=out, notes=notes)
