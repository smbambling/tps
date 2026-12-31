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

from tps.domain import versions
from tps.domain.image_contents import (
    DEBIAN_CODENAMES,
    UBUNTU_CODENAMES,
    distro_from_official,
    distro_release,
)
from tps.schemas.common import ImageSource, PackageType
from tps.schemas.evidence import ImageTag, ImageTagsEvidence
from tps.schemas.inventory import SoftwareProductDraft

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
    as_line: bool = False  # D-84: the tag stands for a content's line (`9.18` with 9.18.20)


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


def _line_of(me: ParsedTag, line_version: str | None) -> tuple[int, ...] | None:
    """D-84: the content version a less precise tag stands for, as its numbers, when the
    tag's version prefixes it (`9.18` with BIND 9.18.20 → 9.18.20), else None."""
    v = versions.parse(line_version) if line_version else None
    if me.numbers is None or me.prerelease or v is None or v.prerelease:
        return None
    n = len(me.numbers)
    return v.numbers if len(v.numbers) > n and v.numbers[:n] == me.numbers else None


def compare(
    installed_tag: str, tags: Iterable[ImageTag], line_version: str | None = None
) -> TagComparison:
    """`line_version` (D-84): a content's recorded version. When the tag is less precise
    than it and prefixes it, the tag is that content's line (`9.18`'s line is 9.18, so
    9.20 is a newer line), and a tag is newer only past the content's version (`3.12-slim`
    with Python 3.12.10 inside: `3.12.16-slim` is the update; with 3.12.16, nothing)."""
    listed = list(tags)
    current = next((t for t in listed if t.name == installed_tag), None)
    me = parse(installed_tag)
    content = _line_of(me, line_version)
    if content is None and (not me.comparable or me.numbers is None):
        return TagComparison(False, installed=current)
    assert me.numbers is not None
    best: dict[tuple[int, ...], tuple[int, ImageTag]] = {}  # version → (extra suffixes, tag)
    for t in listed:
        p = parse(t.name)
        if not _matches(me, p) or p.numbers is None:
            continue
        extra = len(p.variants) - len(me.variants)
        key = _key(p.numbers)
        if key not in best or extra < best[key][0]:
            best[key] = (extra, t)
    mine = _key(content if content is not None else me.numbers)
    line = me.numbers if content is not None else me.line
    newer = sorted((k for k in best if k > mine), reverse=True)
    width = len(line)
    in_line = next((k for k in newer if k[:width] == _key(line)[:width]), None)
    update_to = best[in_line][1] if in_line is not None else None
    newest = best[newer[0]][1] if newer else None
    return TagComparison(
        True,
        update_to=update_to,
        newer_line=newest if newest is not None and newest is not update_to else None,
        installed=current,
        as_line=content is not None,
    )


def same_line(installed_tag: str, other_tag: str, line_version: str | None = None) -> bool:
    """D-80: whether `other_tag`'s version is in `installed_tag`'s line (`15.21-trixie` is
    in 15.20-trixie's; `19.0-trixie` isn't). A tag with no version leaves no line. D-84: a
    tag that stands for a content's line (`9.18`) is its own line."""
    me, other = parse(installed_tag), parse(other_tag)
    as_line = _line_of(me, line_version) is not None
    if (not me.comparable and not as_line) or me.numbers is None or other.numbers is None:
        return True
    line = me.numbers if as_line else me.line
    width = len(line)
    return _key(other.numbers)[:width] == _key(line)[:width]


# --- D-84: an overwritten tag's build steps ---


def short_digest(digest: str) -> str:
    """`sha256:aaa1bbb2ccc3` (12 hex digits): how a digest is shown."""
    algo, _, hexa = digest.partition(":")
    return f"{algo}:{hexa[:12]}" if hexa else digest[:19]


def line_version(tag: str, contents: Iterable[str | None]) -> str | None:
    """The first content version the tag is less precise than and prefixes (`9.18` with
    BIND 9.18.20 → 9.18.20), or None."""
    me = parse(tag)
    return next((v for v in contents if v and _line_of(me, v) is not None), None)


def less_precise(tag: str, contents: Iterable[str | None]) -> bool:
    """D-84 (1): the tag names fewer version parts than a content whose version it
    prefixes, or no version at all (`latest`)."""
    me = parse(tag)
    if me.prerelease:
        return False
    return me.numbers is None or line_version(tag, contents) is not None


def empty_versioned(tag: str, contents: Iterable[str | None]) -> bool:
    """D-86 (4): a versioned tag (`9.18`) with nothing recorded inside it with a version: its
    build steps can say what to record."""
    me = parse(tag)
    return me.numbers is not None and not me.prerelease and not any(v for v in contents)


def reads_steps(tag: str, contents: Iterable[str | None]) -> bool:
    """D-84's condition 1, extended by D-86: less precise than a content (`less_precise`),
    or an empty build of a versioned tag (`empty_versioned`)."""
    listed = list(contents)
    return less_precise(tag, listed) or empty_versioned(tag, listed)


def precise_tag(tag: str, tags: Iterable[ImageTag]) -> ImageTag | None:
    """D-84 (2): a more precise tag in the tag's line with the same suffixes (`3.12.16-slim`
    for `3.12-slim`), to pin: the one with the tag's current digest, else the newest."""
    me = parse(tag)
    if me.numbers is None or me.prerelease:
        return None
    listed = list(tags)
    n = len(me.numbers)
    found = [
        (p.numbers, t)
        for t in listed
        if (p := parse(t.name)).numbers is not None
        and not p.prerelease
        and len(p.numbers) > n
        and p.numbers[:n] == me.numbers
        and p.distro == me.distro
        and p.variants == me.variants
    ]
    if not found:
        return None
    current = next((t for t in listed if t.name == tag), None)
    same = [t for _, t in found if current and current.digest and t.digest == current.digest]
    if same:
        return same[0]
    return max(found, key=lambda x: _key(x[0]))[1]


def needs_config_read(
    tag: str,
    contents: Iterable[str | None],
    evidence: ImageTagsEvidence | None,
    last_digest: str | None,
) -> bool:
    """D-84: read the tag's build steps only when all three hold: (1) it is less precise
    than what is recorded inside it, or (D-86) nothing inside it has a version yet; (2) the
    registry lists no more precise tag in its line (then the editor suggests pinning that
    one); (3) its current digest differs from the one the last reading was taken from. A
    tag whose digest is unknown is not read."""
    if not reads_steps(tag, contents) or evidence is None or evidence.not_checked:
        return False
    if precise_tag(tag, evidence.tags) is not None:
        return False
    current = next((t for t in evidence.tags if t.name == tag), None)
    if current is None or not current.digest:
        return False
    return not last_digest or last_digest.strip().lower() != current.digest.lower()


def names_distro(tag: str) -> bool:
    """D-85: the tag names its distro release (`-bookworm`, `-alpine3.20`, `-ubi9`): its
    distro is fixed (D-72) and never read. A bare `-alpine` or `-slim` names none."""
    for token in tag.strip().lower().split("-"):
        if distro_release(token) is not None:
            return True
        if is_distro(token) and any(c.isdigit() for c in token):
            return True
    return False


def current_digest(tag: str, evidence: ImageTagsEvidence | None) -> str | None:
    """The tag's digest as the registry lists it now, or None."""
    if evidence is None or evidence.not_checked:
        return None
    t = next((t for t in evidence.tags if t.name == tag.strip()), None)
    return t.digest if t is not None and t.digest else None


def needs_distro_read(
    tag: str,
    evidence: ImageTagsEvidence | None,
    last_digest: str | None,
    last_distro_checked: bool,
) -> bool:
    """D-85: read the tag's build steps for its distro only when it names no distro
    release, Docker's official-images list doesn't resolve it (that costs no request), its
    current digest is known, and the last reading was taken from another digest or holds no
    distro reading yet (stored before M73). "Nothing readable" is remembered per digest."""
    if names_distro(tag) or evidence is None:
        return False
    if distro_from_official(tag, evidence.official_entries) is not None:
        return False
    current = current_digest(tag, evidence)
    if current is None:
        return False
    if not last_digest or last_digest.strip().lower() != current.lower():
        return True
    return not last_distro_checked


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


def tags_in_use(products: Iterable[SoftwareProductDraft]) -> dict[str, set[str]]:
    """Per image product, the tags of its external builds in the catalog (D-73): one
    name-filtered query per tag line, plus each tag's current digest. A custom image's
    builds are the team's and are never asked of a registry."""
    out: dict[str, set[str]] = {}
    for prod in products:
        if prod.package_type == PackageType.IMAGE and prod.image_source == ImageSource.EXTERNAL:
            for b in prod.builds:
                if b.tag.strip():
                    out.setdefault(prod.product_id, set()).add(b.tag.strip())
    return out
