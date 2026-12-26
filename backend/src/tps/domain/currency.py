"""Version currency against release evidence (SPEC §5, D-7). Pure.

Only a confirmed newer stable release within the comparison scope is an update.
Release age or count never matters. Missing or unparseable data → None (Gray).
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from tps.domain import versions
from tps.schemas.common import ComparisonScope
from tps.schemas.evidence import ReleaseEvidence


@dataclass(frozen=True)
class Comparison:
    update_available: bool | None
    latest: ReleaseEvidence | None


UNKNOWN = Comparison(None, None)


def scope_prefix(recorded: versions.Version, line: str | None) -> tuple[int, ...]:
    """The lifecycle version line when one matched, otherwise major.minor."""
    prefix = versions.line_prefix(line)
    if prefix and versions.in_line(recorded, prefix):
        return prefix
    return recorded.numbers[:2]


def compare(
    recorded: str | None,
    releases: Iterable[ReleaseEvidence],
    scope: ComparisonScope,
    line: str | None = None,
) -> Comparison:
    current = versions.parse(recorded)
    if current is None:
        return UNKNOWN
    prefix = scope_prefix(current, line) if scope == ComparisonScope.SAME_LINE else ()
    best: tuple[versions.Version, ReleaseEvidence] | None = None
    for rel in releases:
        v = versions.parse(rel.version)
        if v is None or v.prerelease or rel.prerelease:
            continue
        if prefix and not versions.in_line(v, prefix):
            continue
        if best is None or v.key > best[0].key:
            best = (v, rel)
    if best is None:
        return UNKNOWN
    return Comparison(update_available=best[0].key > current.key, latest=best[1])


@dataclass(frozen=True)
class OtherReleases:
    """Both scopes side by side (D-31), for display only: neither changes the band."""

    line_label: str | None  # e.g. "7.x"; None when the version is unparseable
    latest_in_line: str | None  # newest stable in the release line, when newer than recorded
    newest_stable: str | None  # newest stable overall, when newer than recorded


def other_releases(
    recorded: str | None,
    releases: Iterable[ReleaseEvidence],
    line: str | None = None,
) -> OtherReleases:
    current = versions.parse(recorded)
    if current is None:
        return OtherReleases(None, None, None)
    rels = list(releases)
    prefix = scope_prefix(current, line)
    label = ".".join(str(n) for n in prefix) + ".x" if prefix else None

    def newer(scope: ComparisonScope) -> str | None:
        c = compare(recorded, rels, scope, line)
        return c.latest.version if c.update_available and c.latest else None

    return OtherReleases(
        line_label=label,
        latest_in_line=newer(ComparisonScope.SAME_LINE),
        newest_stable=newer(ComparisonScope.LATEST_STABLE),
    )


def minor_release_dates(releases: Iterable[ReleaseEvidence]) -> Mapping[tuple[int, int], date]:
    """Earliest stable release date per (major, minor): feeds the K3s/RKE2 N−2 rule."""
    out: dict[tuple[int, int], date] = {}
    for rel in releases:
        v = versions.parse(rel.version)
        if v is None or v.prerelease or rel.prerelease or rel.released_on is None:
            continue
        if len(v.numbers) < 2:
            continue
        minor = (v.numbers[0], v.numbers[1])
        if minor not in out or rel.released_on < out[minor]:
            out[minor] = rel.released_on
    return out
