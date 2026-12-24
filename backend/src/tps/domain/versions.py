"""Version parsing and ordering for currency comparisons (SPEC §5). Pure.

`v1.30.4+k3s2` → numbers (1, 30, 4), distribution revision 2. Distribution revisions
(`+k3sN`, `+rke2rN`) are comparable and sort last; other build metadata is ignored.
A `-suffix` marks a pre-release. Anything else is unparseable (→ Gray currency).
"""

import re
from dataclasses import dataclass

_VERSION = re.compile(r"^[vV]?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$")
_DISTRO = re.compile(r"^(?:k3s|rke2r)(\d+)$")
_WIDTH = 6


@dataclass(frozen=True, order=True)
class Version:
    key: tuple[int, ...]  # numbers padded to a fixed width, then the distro revision
    numbers: tuple[int, ...]
    prerelease: bool


def parse(text: str | None) -> Version | None:
    if not text:
        return None
    m = _VERSION.match(text.strip())
    if not m:
        return None
    numbers = tuple(int(n) for n in m[1].split("."))
    if len(numbers) > _WIDTH:
        return None
    revision = 0
    if m[3]:
        d = _DISTRO.match(m[3])
        revision = int(d[1]) if d else 0
    padded = numbers + (0,) * (_WIDTH - len(numbers))
    return Version(key=(*padded, revision), numbers=numbers, prerelease=m[2] is not None)


def line_prefix(line: str | None) -> tuple[int, ...] | None:
    """A release line such as `15`, `1.30` or `v2.9.x` as a numeric prefix."""
    if not line:
        return None
    cleaned = line.strip().removesuffix(".x")
    v = parse(cleaned)
    return v.numbers if v and not v.prerelease else None


def in_line(version: Version, prefix: tuple[int, ...]) -> bool:
    padded = version.numbers + (0,) * (len(prefix) - len(version.numbers))
    return padded[: len(prefix)] == prefix
