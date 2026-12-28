"""Upgrades due (D-53): which installed versions to upgrade, to what, most urgent first.
Pure; facts already on the evaluated installations, nothing new ranked.

An installation needs upgrade work in the first band that holds it: past its support
end or EOL (support-ends band Red, or the EOL phase with no date), support ends within 6
months (Amber), a Likely unsupported
release line (D-36), or another confirmed newer release (version currency Amber, D-39).
One row per installed product version (as recorded, a leading v ignored), with the
records it runs on; each installation once and a shared software set once
(`home.placed`). A service counts its own software only, never its hosts'.

Order: band, then the support end (earliest first, undated last), then the most critical
record affected, then product name and version.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from tps.domain import home, report
from tps.domain.currency import months_between
from tps.schemas.common import (
    CurrencyBand,
    FindingCode,
    ReleaseLineTier,
    UpgradeBand,
)
from tps.schemas.report import RecordRef, UpgradeGroup, UpgradeRow, UpgradesDue
from tps.schemas.snapshot import (
    EvaluatedInstallation,
    EvaluatedPlatform,
    EvaluatedService,
    ReportSnapshot,
)

FIRST = 5  # versions on Priorities before "All N upgrades on Software"
ORDER = tuple(UpgradeBand)
RecordKey = tuple[str, str]


def band(i: EvaluatedInstallation) -> UpgradeBand | None:
    """The installation's Upgrades due band, or None when it needs no upgrade work. Past
    end holds Where to focus's "support ended" and "EOL" findings (an EOL phase with no
    date too), Ends soon its "ends within 6 months"."""
    code = report.finding_code(i)
    if code in (FindingCode.SUPPORT_ENDED, FindingCode.EOL):
        return UpgradeBand.PAST_END
    if code == FindingCode.SUPPORT_ENDS_SOON:
        return UpgradeBand.ENDS_SOON
    a = i.release_line_activity
    if a is not None and a.tier == ReleaseLineTier.LIKELY_UNSUPPORTED:
        return UpgradeBand.LIKELY_UNSUPPORTED
    if i.currency_band == CurrencyBand.AMBER and i.update_to:
        return UpgradeBand.UPDATE
    return None


def is_due(i: EvaluatedInstallation) -> bool:
    return band(i) is not None


def _version_key(i: EvaluatedInstallation) -> tuple[str, str | None]:
    v = i.recorded_version
    return (i.product_id, v.strip().removeprefix("v") if v is not None else None)


@dataclass
class _Row:
    band: UpgradeBand
    first: EvaluatedInstallation  # the most urgent installation: its facts make the row
    installations: int = 0
    records: dict[RecordKey, RecordRef] = field(default_factory=dict[RecordKey, RecordRef])
    criticality: int = len(home.CRITICALITY_ORDER)


def _scope(
    snap: ReportSnapshot, team_id: str | None
) -> tuple[list[EvaluatedPlatform], list[EvaluatedService]]:
    platforms = sorted(
        (p for p in snap.platforms if team_id is None or p.team_id == team_id),
        key=lambda p: p.sort_key,
    )
    services = sorted(
        (s for s in snap.services if team_id is None or s.team_id == team_id),
        key=lambda s: s.sort_key,
    )
    return platforms, services


def _earlier(a: EvaluatedInstallation, b: EvaluatedInstallation) -> bool:
    """a is more urgent than b within a version: band, then earlier support end."""
    ba, bb = band(a), band(b)
    assert ba is not None and bb is not None
    if ba != bb:
        return ORDER.index(ba) < ORDER.index(bb)
    return (a.support_end_date or date.max) < (b.support_end_date or date.max)


def upgrade_rows(snap: ReportSnapshot, *, team_id: str | None) -> list[UpgradeRow]:
    platforms, services = _scope(snap, team_id)
    criticality = {
        **{("platform", p.platform_id): p.assessment.business_criticality for p in platforms},
        **{("service", s.service_id): s.assessment.business_criticality for s in services},
    }
    rows: dict[tuple[str, str | None], _Row] = {}
    for w in home.placed(platforms, services):
        b = band(w.installation)
        if b is None:
            continue
        r = rows.get(_version_key(w.installation))
        if r is None:
            r = rows[_version_key(w.installation)] = _Row(b, w.installation)
        elif _earlier(w.installation, r.first):
            r.band, r.first = b, w.installation
        r.installations += 1
        r.records.setdefault(
            (w.kind, w.record_id),
            RecordRef(kind=w.kind, record_id=w.record_id, display_name=w.record_name),
        )
        r.criticality = min(
            r.criticality, home.CRITICALITY_ORDER.index(criticality[(w.kind, w.record_id)])
        )
    on = snap.assessment_date
    out = [_row(r, on) for r in rows.values()]
    return sorted(out, key=_order)


def _row(r: _Row, on: date) -> UpgradeRow:
    i = r.first
    end = i.support_end_date
    a = i.release_line_activity
    return UpgradeRow(
        band=r.band,
        product_id=i.product_id,
        product_display_name=i.product_display_name,
        version=i.recorded_version,
        lifecycle_status=i.lifecycle_status,
        support_ends_band=i.support_ends_band,
        support_end_date=end,
        months=None if end is None else months_between(min(end, on), max(end, on)),
        release_line_chip=a.chip if r.band == UpgradeBand.LIKELY_UNSUPPORTED and a else None,
        update_to=i.update_to,
        update_to_url=i.update_to_url if i.update_to else None,
        update_basis=i.update_basis,
        chart_version=i.chart_version,
        business_criticality=home.CRITICALITY_ORDER[
            min(r.criticality, len(home.CRITICALITY_ORDER) - 1)
        ],
        installation_count=r.installations,
        records=list(r.records.values()),
    )


def _order(r: UpgradeRow) -> tuple[int, date, int, str, str]:
    return (
        ORDER.index(r.band),
        r.support_end_date or date.max,
        home.CRITICALITY_ORDER.index(r.business_criticality),
        r.product_display_name.casefold(),
        (r.version or "").strip().removeprefix("v"),
    )


def groups(rows: Sequence[UpgradeRow], all_rows: Sequence[UpgradeRow]) -> list[UpgradeGroup]:
    """`rows` (the shown ones) by band, each band with its count among `all_rows`."""
    out: list[UpgradeGroup] = []
    for b in ORDER:
        shown = [r for r in rows if r.band == b]
        if shown:
            out.append(
                UpgradeGroup(band=b, count=sum(1 for r in all_rows if r.band == b), rows=shown)
            )
    return out


def upgrades_due(snap: ReportSnapshot, *, team_id: str | None) -> UpgradesDue:
    rows = upgrade_rows(snap, team_id=team_id)
    return UpgradesDue(count=len(rows), groups=groups(rows[:FIRST], rows))
