"""Support roadmap and Roadmap at a glance (D-53). Pure; dates and counts only.

Rows: each service (its own software), then the platforms grouped by their OS layer
product, by their orchestration product (the catalog's Orchestration flag), and "Other
platforms" for those with neither; a platform can sit in several rows. Platform rows
describe the platforms' own software only, never the services they host (and a service
row never inherits its hosts', domain-invariants).

Each row gives what is past its support end today (the Red band), and the support ends
(Amber and Green bands) placed in the four calendar quarters after the assessment date's
quarter, then "2028+". Ends later in the assessment date's own quarter fall in the first
column, so nothing between today and the timeline is lost. Versions are major.minor
(`report.version_label`), each counted once per row.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from tps.domain import report
from tps.domain.currency import months_between
from tps.schemas.common import SupportEndsBand
from tps.schemas.report import (
    GlanceTile,
    RecordRef,
    RoadmapQuarter,
    RoadmapRow,
    RoadmapVersion,
    SupportRoadmap,
)
from tps.schemas.snapshot import (
    EvaluatedInstallation,
    EvaluatedPlatform,
    EvaluatedService,
    ReportSnapshot,
)

QUARTERS = 4
OTHER_KEY = "other"
OTHER_LABEL = "Other platforms"

VersionKey = tuple[str, str | None]  # product_id, major.minor
RecordKey = tuple[Literal["platform", "service"], str]


# --- Quarters ---


def _quarter_start(year: int, q: int) -> date:
    return date(year + (q - 1) // 4, (q - 1) % 4 * 3 + 1, 1)


def quarters(on: date) -> tuple[list[RoadmapQuarter], date, str]:
    """The four calendar quarters after `on`'s quarter, the first day after them and the
    label for the rest ("2028+", or "Q2 2028+" when the cut is mid-year)."""
    current = (on.month - 1) // 3 + 1
    out: list[RoadmapQuarter] = []
    for n in range(1, QUARTERS + 1):
        start = _quarter_start(on.year, current + n)
        end = _quarter_start(on.year, current + n + 1) - timedelta(days=1)
        out.append(
            RoadmapQuarter(
                label=f"Q{(start.month - 1) // 3 + 1} {start.year}", first_day=start, last_day=end
            )
        )
    later = out[-1].last_day + timedelta(days=1)
    label = f"{later.year}+" if later.month == 1 else f"Q{(later.month - 1) // 3 + 1} {later.year}+"
    return out, later, label


def place(end: date, qs: Sequence[RoadmapQuarter]) -> int | None:
    """Column of an end on or after the assessment date: 0-3, or None for later."""
    for n, q in enumerate(qs):
        if end <= q.last_day:
            return n
    return None


# --- Versions ---


@dataclass
class _Version:
    first: EvaluatedInstallation
    end: date | None
    records: set[str] = field(default_factory=set[str])


def _key(i: EvaluatedInstallation) -> VersionKey:
    return (i.product_id, report.version_label(i))


def _collect(
    owned: Iterable[tuple[str, EvaluatedInstallation]], band: SupportEndsBand
) -> dict[VersionKey, _Version]:
    """Versions in one band, each with the owners (platforms, instances) running it."""
    out: dict[VersionKey, _Version] = {}
    for owner, i in owned:
        if i.support_ends_band != band:
            continue
        v = out.setdefault(_key(i), _Version(i, i.support_end_date))
        if i.support_end_date and (v.end is None or i.support_end_date < v.end):
            v.end = i.support_end_date
        v.records.add(owner)
    return out


def _version(v: _Version, on: date) -> RoadmapVersion:
    return RoadmapVersion(
        product_id=v.first.product_id,
        product_display_name=v.first.product_display_name,
        version=report.version_label(v.first),
        support_ends_band=v.first.support_ends_band,
        support_end_date=v.end,
        months_past_end=months_between(v.end, on) if v.end and v.end < on else None,
        record_count=len(v.records),
    )


def _by_date(v: RoadmapVersion) -> tuple[date, str, str]:
    return (v.support_end_date or date.max, v.product_display_name.casefold(), v.version or "")


def _timeline(
    owned: Sequence[tuple[str, EvaluatedInstallation]],
    on: date,
    qs: Sequence[RoadmapQuarter],
) -> tuple[list[RoadmapVersion], list[list[RoadmapVersion]], list[RoadmapVersion]]:
    past = sorted(
        (_version(v, on) for v in _collect(owned, SupportEndsBand.RED).values()), key=_by_date
    )
    cols: list[list[RoadmapVersion]] = [[] for _ in qs]
    later: list[RoadmapVersion] = []
    upcoming = {
        **_collect(owned, SupportEndsBand.GREEN),
        **_collect(owned, SupportEndsBand.AMBER),
    }
    for v in upcoming.values():
        if v.end is None:
            continue
        col = place(v.end, qs)
        (later if col is None else cols[col]).append(_version(v, on))
    return past, [sorted(c, key=_by_date) for c in cols], sorted(later, key=_by_date)


def _oldest(past: Sequence[RoadmapVersion]) -> int | None:
    months = [v.months_past_end for v in past if v.months_past_end is not None]
    return max(months) if months else None


# --- Rows ---


def service_installations(s: EvaluatedService) -> list[tuple[str, EvaluatedInstallation]]:
    """The service's own software, keyed by instance (host software never counts)."""
    return [(inst.instance_id, i) for inst in s.instances for i in inst.installations]


def service_row(s: EvaluatedService, on: date, qs: Sequence[RoadmapQuarter]) -> RoadmapRow:
    owned = service_installations(s)
    past, cols, later = _timeline(owned, on, qs)
    no_date = _collect(owned, SupportEndsBand.GRAY)
    return RoadmapRow(
        kind="service",
        key=s.service_id,
        label=s.display_name,
        business_criticality=s.assessment.business_criticality,
        records=[RecordRef(kind="service", record_id=s.service_id, display_name=s.display_name)],
        past_end_count=len(past),
        oldest_months_past_end=_oldest(past),
        no_date_count=len(no_date),
        past_end=past,
        quarters=cols,
        later=later,
    )


def _platform_row(
    kind: Literal["os", "orchestration", "other"],
    key: str,
    label: str,
    platforms: Sequence[EvaluatedPlatform],
    on: date,
    qs: Sequence[RoadmapQuarter],
) -> RoadmapRow:
    owned = [(p.platform_id, i) for p in platforms for i in p.installations]
    past, cols, later = _timeline(owned, on, qs)

    def with_band(band: SupportEndsBand) -> int:
        return sum(
            1 for p in platforms if any(i.support_ends_band == band for i in p.installations)
        )

    return RoadmapRow(
        kind=kind,
        key=key,
        label=label,
        records=[
            RecordRef(kind="platform", record_id=p.platform_id, display_name=p.display_name)
            for p in platforms
        ],
        past_end_count=with_band(SupportEndsBand.RED),
        oldest_months_past_end=_oldest(past),
        no_date_count=with_band(SupportEndsBand.GRAY),
        past_end=past,
        quarters=cols,
        later=later,
    )


def _earliest(row: RoadmapRow) -> date:
    ends = [
        v.support_end_date
        for v in (*row.past_end, *(v for c in row.quarters for v in c), *row.later)
        if v.support_end_date
    ]
    return min(ends, default=date.max)


def platform_rows(
    platforms: Sequence[EvaluatedPlatform],
    orchestration: set[str],
    on: date,
    qs: Sequence[RoadmapQuarter],
) -> list[RoadmapRow]:
    """OS layer groups, then orchestration groups (each by earliest end, then name), then
    Other platforms. Platforms keep the report's risk order inside a row. An orchestration
    product recorded as a platform's OS layer (an integrated OpenShift) groups as
    orchestration only, so it has one row."""
    os_groups: dict[str, tuple[str, list[EvaluatedPlatform]]] = {}
    orch_groups: dict[str, tuple[str, list[EvaluatedPlatform]]] = {}
    other: list[EvaluatedPlatform] = []
    for p in platforms:
        found = False
        for groups, os_layer in ((os_groups, True), (orch_groups, False)):
            for i in p.installations:
                orch = i.product_id in orchestration
                if (i.is_os_layer and not orch) if os_layer else orch:
                    _, members = groups.setdefault(i.product_id, (i.product_display_name, []))
                    if p not in members:
                        members.append(p)
                    found = True
        if not found:
            other.append(p)

    def rows(
        kind: Literal["os", "orchestration"], groups: dict[str, tuple[str, list[EvaluatedPlatform]]]
    ) -> list[RoadmapRow]:
        out = [_platform_row(kind, pid, name, ps, on, qs) for pid, (name, ps) in groups.items()]
        return sorted(out, key=lambda r: (_earliest(r), r.label.casefold()))

    out = [*rows("os", os_groups), *rows("orchestration", orch_groups)]
    if other:
        out.append(_platform_row("other", OTHER_KEY, OTHER_LABEL, other, on, qs))
    return out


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


def support_roadmap(snap: ReportSnapshot, *, team_id: str | None) -> SupportRoadmap:
    on = snap.assessment_date
    qs, _, later_label = quarters(on)
    platforms, services = _scope(snap, team_id)
    orchestration = {p.product_id for p in snap.products if p.orchestration}
    return SupportRoadmap(
        quarters=qs,
        later_label=later_label,
        services=[service_row(s, on, qs) for s in services],
        platforms=platform_rows(platforms, orchestration, on, qs),
        platform_count=len(platforms),
        service_count=len(services),
    )


# --- Roadmap at a glance ---


def _tile(
    kind: Literal["past_end", "quarter", "later"],
    label: str,
    owned: Sequence[tuple[RecordKey, EvaluatedInstallation]],
    keep: Callable[[EvaluatedInstallation], bool],
    on: date,
) -> GlanceTile:
    hits = [(r, i) for r, i in owned if keep(i)]
    records = {r for r, _ in hits}
    versions: dict[VersionKey, _Version] = {}
    for r, i in hits:
        v = versions.setdefault(_key(i), _Version(i, i.support_end_date))
        if i.support_end_date and (v.end is None or i.support_end_date < v.end):
            v.end = i.support_end_date
        v.records.add(f"{r[0]}:{r[1]}")
    return GlanceTile(
        kind=kind,
        label=label,
        record_count=len(records),
        platform_count=sum(1 for k, _ in records if k == "platform"),
        service_count=sum(1 for k, _ in records if k == "service"),
        versions=sorted((_version(v, on) for v in versions.values()), key=_by_date),
    )


def glance(snap: ReportSnapshot, *, team_id: str | None) -> list[GlanceTile]:
    """Records with software past end, then records with a support end in each roadmap
    quarter and later: the roadmap's rows, each record once (a platform in two rows
    counts once)."""
    on = snap.assessment_date
    qs, _, later_label = quarters(on)
    platforms, services = _scope(snap, team_id)
    owned: list[tuple[RecordKey, EvaluatedInstallation]] = [
        *((("platform", p.platform_id), i) for p in platforms for i in p.installations),
        *((("service", s.service_id), i) for s in services for _, i in service_installations(s)),
    ]
    upcoming = (SupportEndsBand.AMBER, SupportEndsBand.GREEN)

    def in_col(col: int | None) -> Callable[[EvaluatedInstallation], bool]:
        return lambda i: (
            i.support_ends_band in upcoming
            and i.support_end_date is not None
            and place(i.support_end_date, qs) == col
        )

    return [
        _tile(
            "past_end", "Past end", owned, lambda i: i.support_ends_band == SupportEndsBand.RED, on
        ),
        *(_tile("quarter", q.label, owned, in_col(n), on) for n, q in enumerate(qs)),
        _tile("later", later_label, owned, in_col(None), on),
    ]
