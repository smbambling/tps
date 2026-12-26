"""Version currency against release evidence (SPEC §5, D-7). Pure.

Only a confirmed newer stable release within the comparison scope is an update.
Release age or count never matters. Missing or unparseable data → None (Gray).
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from tps.domain import policy, versions
from tps.schemas.common import ComparisonScope, ReleaseLineTier
from tps.schemas.evidence import ReleaseEvidence
from tps.schemas.snapshot import ReleaseLineActivity

# D-33: a GitHub source read from its releases feed lists only recent releases.
FEED_PROVIDER_NAME = "GitHub releases feed"
QUIET_MONTHS = 6
LIKELY_UNSUPPORTED_MONTHS = 12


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


def newest_stable(releases: Iterable[ReleaseEvidence]) -> ReleaseEvidence | None:
    """The newest stable release by version (pre-releases never count)."""
    best: tuple[versions.Version, ReleaseEvidence] | None = None
    for rel in releases:
        v = versions.parse(rel.version)
        if v is None or v.prerelease or rel.prerelease:
            continue
        if best is None or v.key > best[0].key:
            best = (v, rel)
    return best[1] if best else None


@dataclass(frozen=True)
class OtherReleases:
    """Both scopes side by side (D-31), for display only: neither changes the band."""

    line_label: str | None  # e.g. "7"; None when the version is unparseable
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
    label = _label(prefix) if prefix else None  # "4.2", shown as "newest in 4.2" (D-37)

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


# --- Release line activity (D-36): a fact, never a band ---


def months_between(start: date, end: date) -> int:
    """Full calendar months from `start` to `end` (as Support ends counts them)."""
    months = (end.year - start.year) * 12 + end.month - start.month
    while months > 0 and policy.add_calendar_months(start, months) > end:
        months -= 1
    return max(months, 0)


def _shown(version: str) -> str:
    """Display text drops a leading `v` (D-37); stored values keep it."""
    return version[1:] if version[:1] in {"v", "V"} and version[1:2].isdigit() else version


def _label(prefix: tuple[int, ...]) -> str:
    return ".".join(str(n) for n in prefix)


def release_line_activity(
    recorded: str | None,
    releases: Iterable[ReleaseEvidence],
    assessment_date: date,
    line: str | None = None,
) -> ReleaseLineActivity | None:
    """The installed line's last dated stable release and the newest stable line.

    None when the history may be incomplete (releases feed, no dated stable release in
    the line) or the version is unparseable. A tier needs a newer stable line: Quiet line
    after 6 months without a release in the line, Likely unsupported after 12."""
    current = versions.parse(recorded)
    if current is None:
        return None
    rels = list(releases)
    if any(r.provider_name == FEED_PROVIDER_NAME for r in rels):
        return None
    prefix = scope_prefix(current, line)
    if not prefix:
        return None
    dated: list[tuple[versions.Version, ReleaseEvidence, date]] = []
    for rel in rels:
        v = versions.parse(rel.version)
        if v is None or v.prerelease or rel.prerelease or rel.released_on is None:
            continue
        dated.append((v, rel, rel.released_on))
    in_line = [d for d in dated if versions.in_line(d[0], prefix)]
    if not in_line:
        return None
    _, last, last_on = max(in_line, key=lambda d: d[0].key)
    months = months_between(last_on, assessment_date)
    width = len(prefix)
    newest = max(dated, key=lambda d: d[0].key)
    padded = newest[0].numbers + (0,) * (width - len(newest[0].numbers))
    newer_line = padded[:width] if padded[:width] > prefix else None

    tier: ReleaseLineTier | None = None
    if newer_line is not None:
        if policy.add_calendar_months(last_on, LIKELY_UNSUPPORTED_MONTHS) <= assessment_date:
            tier = ReleaseLineTier.LIKELY_UNSUPPORTED
        elif policy.add_calendar_months(last_on, QUIET_MONTHS) <= assessment_date:
            tier = ReleaseLineTier.QUIET
    name = _label(prefix)
    newest_name = _label(newer_line) if newer_line else None
    chip = note = None
    if tier is not None and newer_line is not None:
        chip = f"{name} line: no release in {months} months"
        note = (
            f"Last {name} release {_shown(last.version)} on {last_on.isoformat()} "
            f"({months} months); newest line {newest_name} ({_shown(newest[1].version)}, "
            f"{newest[2].isoformat()}). "
            "Inferred, not a vendor date. Add support dates to confirm."
        )
    return ReleaseLineActivity(
        line=name,
        last_release=last.version,
        last_release_on=last_on,
        months_since=months,
        newest_line=newest_name,
        newest_release=newest[1].version if newer_line else None,
        newest_release_on=newest[2] if newer_line else None,
        tier=tier,
        chip=chip,
        note=note,
    )
