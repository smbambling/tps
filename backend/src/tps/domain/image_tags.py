"""Which image tag is newer (D-72), pure.

A tag reads as a version followed by suffixes: `3.12.16-slim-bookworm` is version 3.12.16
with the variant `slim` and the distro `bookworm`. The distro is fixed: `15.20-trixie`
compares only with `-trixie` tags, and a tag with no distro only with tags with none. A
suffix the installed tag names must be there (`-slim`); one it doesn't name is ignored,
and the plain form is suggested when it exists. The line is the version less its last part
(`15.20` → 15, `3.12.16` → 3.12). Floating tags (`latest`, `15`, `trixie`) name no
version: as installed they compare nothing, and among fetched tags they are skipped, as
are pre-releases (`19rc2`, `v3.17.0-rc.1`).

Which registry TPS can ask is decided here too; the providers only fetch.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from tps.domain.image_contents import DEBIAN_CODENAMES, UBUNTU_CODENAMES
from tps.schemas.common import ImageSource, PackageType
from tps.schemas.evidence import ImageTag
from tps.schemas.inventory import Platform, Service, SoftwareProductDraft

Registry = Literal["dockerhub", "quay", "registry"]

_VERSION = re.compile(r"^[vV]?(\d+(?:\.\d+)*)$")
_PRERELEASE = re.compile(r"^(?:\d+(?:\.\d+)*)?(?:a|b|alpha|beta|rc|dev|pre|preview)\.?\d*$")
_DISTRO = re.compile(
    r"^(?:alpine|ubi|centos|rockylinux|almalinux|amazonlinux|al|fedora|"
    r"windowsservercore|nanoserver|ltsc|el|rhel|opensuse|leap)\d*(?:\.\d+)*$"
)
_DISTRO_NAMES = frozenset(
    {*DEBIAN_CODENAMES, *UBUNTU_CODENAMES, "sid", "alpine", "distroless", "chainguard", "wolfi"}
)
_REGISTRIES: dict[str, Registry] = {
    "docker.io": "dockerhub",
    "index.docker.io": "dockerhub",
    "registry-1.docker.io": "dockerhub",
    "registry.hub.docker.com": "dockerhub",
    "quay.io": "quay",
}
_NAMES: dict[Registry, str] = {"dockerhub": "Docker Hub", "quay": "Quay"}


def is_distro(token: str) -> bool:
    t = token.lower()
    return t in _DISTRO_NAMES or _DISTRO.match(t) is not None


@dataclass(frozen=True)
class ParsedTag:
    numbers: tuple[int, ...] | None  # None: no version (floating or unreadable)
    distro: str | None
    variants: tuple[str, ...]  # the other suffixes, in order
    prerelease: bool

    @property
    def comparable(self) -> bool:
        """Names a version with a line: at least two parts, not a pre-release."""
        return self.numbers is not None and len(self.numbers) >= 2 and not self.prerelease

    @property
    def line(self) -> tuple[int, ...]:
        return (self.numbers or ())[:-1]


def parse(tag: str) -> ParsedTag:
    tokens = [t for t in tag.strip().split("-") if t]
    numbers: tuple[int, ...] | None = None
    prerelease = False
    if tokens and (m := _VERSION.match(tokens[0])):
        numbers = tuple(int(n) for n in m[1].split("."))
        tokens = tokens[1:]
    elif tokens and _PRERELEASE.match(tokens[0].lstrip("vV")) and tokens[0][:1].isdigit():
        prerelease = True  # `19rc2`
        tokens = tokens[1:]
    distro: str | None = None
    variants: list[str] = []
    for t in tokens:
        if _PRERELEASE.match(t.lower()):
            prerelease = True
        elif distro is None and is_distro(t):
            distro = t.lower()
        else:
            variants.append(t.lower())
    return ParsedTag(numbers, distro, tuple(variants), prerelease)


def query_filter(tag: str) -> str:
    """The name filter for one tag line in use: its distro, else its last suffix, else none
    (every tag, as far as the provider pages)."""
    p = parse(tag)
    if p.distro:
        return p.distro
    return p.variants[-1] if p.variants else ""


# --- Registries ---


@dataclass(frozen=True)
class Upstream:
    host: str  # `docker.io`
    path: str  # `library/postgres`
    registry: Registry  # Docker Hub's or Quay's API, else the standard registry API (M51b)

    @property
    def name(self) -> str:
        return _NAMES.get(self.registry, self.host)

    @property
    def official_name(self) -> str | None:
        """A Docker Hub official image's name (`library/postgres` → `postgres`), whose
        still-built tags the official-images list names."""
        ns, _, name = self.path.partition("/")
        if self.registry != "dockerhub" or ns != "library" or not name or "/" in name:
            return None
        return name


def upstream(repository: str | None) -> Upstream | None:
    """The registry a catalog repository (`docker.io/library/postgres`) is on. A mirror on a
    base image row is never asked: tags are looked up at the upstream repository."""
    if not repository or "/" not in repository:
        return None
    host, _, path = repository.strip().strip("/").partition("/")
    host = host.lower()
    if not host or not path:
        return None
    return Upstream(host, path, _REGISTRIES.get(host, "registry"))


# --- Comparison ---


@dataclass(frozen=True)
class TagComparison:
    """`update_to`: the newest tag in the installed line, when newer. `newer_line`: the
    newest tag overall, when newer and not the arrow target (the parentheses). `installed`:
    the installed tag as the registry lists it now (its current digest)."""

    comparable: bool
    update_to: ImageTag | None = None
    newer_line: ImageTag | None = None
    installed: ImageTag | None = None


def _matches(installed: ParsedTag, candidate: ParsedTag) -> bool:
    """Same distro, every named suffix, and at least as many version parts (`3.13` floats
    over 3.13.x, so it never stands in for `3.12.16`)."""
    if not candidate.comparable or candidate.distro != installed.distro:
        return False
    if len(candidate.numbers or ()) < len(installed.numbers or ()):
        return False
    rest = iter(candidate.variants)
    return all(v in rest for v in installed.variants)  # named suffixes, in order


def _key(numbers: tuple[int, ...]) -> tuple[int, ...]:
    return numbers + (0,) * (8 - len(numbers))


def compare(installed_tag: str, tags: Iterable[ImageTag]) -> TagComparison:
    listed = list(tags)
    current = next((t for t in listed if t.name == installed_tag), None)
    me = parse(installed_tag)
    if not me.comparable or me.numbers is None:
        return TagComparison(False, installed=current)
    best: dict[tuple[int, ...], tuple[int, ImageTag]] = {}  # version → (extra suffixes, tag)
    for t in listed:
        p = parse(t.name)
        if not _matches(me, p) or p.numbers is None:
            continue
        extra = len(p.variants) - len(me.variants)
        key = _key(p.numbers)
        if key not in best or extra < best[key][0]:
            best[key] = (extra, t)
    mine = _key(me.numbers)
    newer = sorted((k for k in best if k > mine), reverse=True)
    width = len(me.line)
    in_line = next((k for k in newer if k[:width] == _key(me.line)[:width]), None)
    update_to = best[in_line][1] if in_line is not None else None
    newest = best[newer[0]][1] if newer else None
    return TagComparison(
        True,
        update_to=update_to,
        newer_line=newest if newest is not None and newest is not update_to else None,
        installed=current,
    )


def no_longer_rebuilt(tag: str, official_tags: Iterable[str] | None) -> bool:
    """The official-images list no longer builds this tag (M51b): a note, never a finding."""
    return official_tags is not None and tag.strip() not in set(official_tags)


def kept(tag: ImageTag, filters: Iterable[str], installed: Iterable[str]) -> bool:
    """Whether a tag from a full listing (the registry API filters nothing) is kept as
    evidence: an installed tag, or one that names a version and matches a line's filter
    (as Docker Hub's and Quay's own name filters would). Signatures and floating tags go."""
    if tag.name in set(installed):
        return True
    p = parse(tag.name)
    return p.numbers is not None and any(f in tag.name for f in filters)


def rebuilt(recorded_digest: str | None, installed: ImageTag | None) -> bool:
    """The tag was republished since its digest was recorded: a note, never an update."""
    if not recorded_digest or installed is None or not installed.digest:
        return False
    return recorded_digest.strip().lower() != installed.digest.lower()


# --- What to fetch ---


def tags_in_use(
    platforms: Iterable[Platform],
    services: Iterable[Service],
    products: Iterable[SoftwareProductDraft] = (),
) -> dict[str, set[str]]:
    """Per image product, the tags its base image rows record (image platforms and service
    instances' container images) and (D-73) its external builds in the catalog: one
    name-filtered query per tag line, plus each tag's current digest. A custom image's
    builds are the team's and are never asked of a registry."""
    out: dict[str, set[str]] = {}
    for prod in products:
        if prod.package_type == PackageType.IMAGE and prod.image_source == ImageSource.EXTERNAL:
            for b in prod.builds:
                if b.tag.strip():
                    out.setdefault(prod.product_id, set()).add(b.tag.strip())
    items = [i for p in platforms for i in p.installations]
    items += [i for s in services for prof in s.component_profiles for i in prof.installations]
    for i in items:
        if i.base_image is not None and i.base_image.tag.strip():
            out.setdefault(i.product_id, set()).add(i.base_image.tag.strip())
    return out
