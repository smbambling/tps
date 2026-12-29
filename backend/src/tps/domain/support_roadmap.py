"""Support roadmap and Roadmap at a glance (D-53, D-54). Pure; dates and counts only.

Rows: each service (its own software), then the platforms grouped by their OS layer
product, by their orchestration product (the catalog's Orchestration flag), and "Other
platforms" for those with neither; a platform can sit in several rows. Platform rows
describe the platforms' own software only, never the services they host (and a service
row never inherits its hosts', domain-invariants). Container images are their own group
(D-66): one row per base image product, its ends from the contents of every stage using
it (build stages included, a version only in build stages marked so), then "Tools in
images" for the software outside the base images; images never sit in a platform row.

Each row gives its support ends ahead (Amber and Green bands) placed in the four calendar
quarters after the assessment date's quarter, then "2028+". Ends later in the assessment
date's own quarter fall in the first column, so nothing between today and the timeline is
lost. A row with no support end ahead is left out (D-54): past-end software is listed by
Upgrades due. Versions are major.minor (`report.version_label`), each counted once per
row. The glance still counts the records with software past end.

Quarter chips and the sort (D-62): each column has a stable key ("2027-Q1", `later`); the
picked keys narrow the columns, the rows (those with an end in a picked column) and the
counts; none picked, or all, is everything, and an unknown key is ignored. Soonest end
orders each group by its earliest shown end, then the default order.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from tps.domain import images, report
from tps.domain.currency import months_between
from tps.schemas.common import BaseImageRole, SupportEndsBand
from tps.schemas.report import (
    LATER_KEY,
    GlanceTile,
    RecordRef,
    RoadmapChip,
    RoadmapQuarter,
    RoadmapRow,
    RoadmapSort,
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
TOOLS_KEY = "tools"
TOOLS_LABEL = "Tools in images"

VersionKey = tuple[str, str | None]  # product_id, major.minor
RecordKey = tuple[Literal["platform", "image", "service"], str]


# --- Quarters ---


def _quarter_start(year: int, q: int) -> date:
    return date(year + (q - 1) // 4, (q - 1) % 4 * 3 + 1, 1)


def quarters(on: date) -> tuple[list[RoadmapQuarter], date, str]:
    """The four calendar quarters after `on`'s quarter, the first day after them and the
    label for the rest ("2028+", or "Q2 2028+" when the cut is mid-year). A quarter in the
    year the timeline starts in is labelled without its year ("Q1"); later years keep it
    ("Q1 2028")."""
    current = (on.month - 1) // 3 + 1
    first_year = _quarter_start(on.year, current + 1).year
    out: list[RoadmapQuarter] = []
    for n in range(1, QUARTERS + 1):
        start = _quarter_start(on.year, current + n)
        end = _quarter_start(on.year, current + n + 1) - timedelta(days=1)
        q = f"Q{(start.month - 1) // 3 + 1}"
        out.append(
            RoadmapQuarter(
                key=f"{start.year}-{q}",
                label=q if start.year == first_year else f"{q} {start.year}",
                first_day=start,
                last_day=end,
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
) -> tuple[list[list[RoadmapVersion]], list[RoadmapVersion]]:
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
    return [sorted(c, key=_by_date) for c in cols], sorted(later, key=_by_date)


def ahead(row: RoadmapRow) -> bool:
    """The row has a support end in a quarter or later (D-54: else it is left out)."""
    return bool(row.later) or any(row.quarters)


# --- Rows ---


def service_installations(s: EvaluatedService) -> list[tuple[str, EvaluatedInstallation]]:
    """The service's own software, keyed by instance (host software never counts)."""
    return [(inst.instance_id, i) for inst in s.instances for i in inst.installations]


def service_row(s: EvaluatedService, on: date, qs: Sequence[RoadmapQuarter]) -> RoadmapRow:
    owned = service_installations(s)
    cols, later = _timeline(owned, on, qs)
    no_date = _collect(owned, SupportEndsBand.GRAY)
    return RoadmapRow(
        kind="service",
        key=s.service_id,
        label=s.display_name,
        business_criticality=s.assessment.business_criticality,
        records=[RecordRef(kind="service", record_id=s.service_id, display_name=s.display_name)],
        no_date_count=len(no_date),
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
    cols, later = _timeline(owned, on, qs)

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
        no_date_count=with_band(SupportEndsBand.GRAY),
        quarters=cols,
        later=later,
    )


def _earliest(row: RoadmapRow) -> date:
    ends = [
        v.support_end_date
        for v in (*(v for c in row.quarters for v in c), *row.later)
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
    return [r for r in out if ahead(r)]


def _image_row(
    key: str,
    label: str,
    owned: Sequence[tuple[EvaluatedPlatform, EvaluatedInstallation]],
    on: date,
    qs: Sequence[RoadmapQuarter],
) -> RoadmapRow:
    """One image row (D-66): `owned` is each image with the installations the row covers."""
    members = list({p.platform_id: p for p, _ in owned}.values())
    pairs = [(p.platform_id, i) for p, i in owned]
    cols, later = _timeline(pairs, on, qs)
    roles: dict[VersionKey, set[BaseImageRole | None]] = {}
    for _, i in owned:
        roles.setdefault(_key(i), set()).add(i.image_role)

    def marked(v: RoadmapVersion) -> RoadmapVersion:
        build = roles.get((v.product_id, v.version)) == {BaseImageRole.BUILD}
        return v.model_copy(update={"image_role": BaseImageRole.BUILD}) if build else v

    gray = {p.platform_id for p, i in owned if i.support_ends_band == SupportEndsBand.GRAY}
    return RoadmapRow(
        kind="image",
        key=key,
        label=label,
        records=[
            RecordRef(kind="image", record_id=p.platform_id, display_name=p.display_name)
            for p in members
        ],
        no_date_count=len(gray),
        quarters=[[marked(v) for v in c] for c in cols],
        later=[marked(v) for v in later],
    )


def image_rows(
    platforms: Sequence[EvaluatedPlatform], on: date, qs: Sequence[RoadmapQuarter]
) -> list[RoadmapRow]:
    """Container images by base image (D-66): one row per base image product (by earliest
    end, then name), its contents in every stage of every image using it; then Tools in
    images (the software outside the base images). Rows with nothing ahead are left out."""
    groups: dict[str, tuple[str, list[tuple[EvaluatedPlatform, EvaluatedInstallation]]]] = {}
    tools: list[tuple[EvaluatedPlatform, EvaluatedInstallation]] = []
    for p in platforms:
        if not images.is_image(p):
            continue
        refs = {b.installation_id: b for b in p.base_images}
        for b in p.base_images:
            groups.setdefault(b.product_id, (b.product_display_name, []))
        for i in p.installations:
            ref = refs.get(i.image_installation_id or "")
            if ref is not None:
                groups[ref.product_id][1].append((p, i))
            else:
                tools.append((p, i))
    out = sorted(
        (_image_row(pid, name, owned, on, qs) for pid, (name, owned) in groups.items() if owned),
        key=lambda r: (_earliest(r), r.label.casefold()),
    )
    if tools:
        out.append(_image_row(TOOLS_KEY, TOOLS_LABEL, tools, on, qs))
    return [r for r in out if ahead(r)]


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


def picked_columns(qs: Sequence[RoadmapQuarter], picked: Iterable[str]) -> set[str]:
    """The picked column keys on this timeline (D-62); none, or all of them, is every one."""
    keys = [q.key for q in qs] + [LATER_KEY]
    chosen = {k.strip() for k in picked} & set(keys)
    return chosen or set(keys)


def narrow(row: RoadmapRow, qs: Sequence[RoadmapQuarter], keys: set[str]) -> RoadmapRow:
    """The row's ends in the picked columns only (D-62)."""
    return row.model_copy(
        update={
            "quarters": [c for q, c in zip(qs, row.quarters, strict=True) if q.key in keys],
            "later": row.later if LATER_KEY in keys else [],
        }
    )


def by_soonest(rows: Sequence[RoadmapRow]) -> list[RoadmapRow]:
    """Earliest shown end first; a stable sort keeps the default order on ties (D-62)."""
    return sorted(rows, key=_earliest)


def support_roadmap(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    picked: Iterable[str] = (),
    sort: RoadmapSort = "default",
) -> SupportRoadmap:
    on = snap.assessment_date
    qs, _, later_label = quarters(on)
    keys = picked_columns(qs, picked)
    everything = len(keys) == len(qs) + 1
    platforms, services = _scope(snap, team_id)
    orchestration = {p.product_id for p in snap.products if p.orchestration}

    def shown(rows: Iterable[RoadmapRow]) -> list[RoadmapRow]:
        out = [r for r in (narrow(r, qs, keys) for r in rows) if ahead(r)]
        return by_soonest(out) if sort == "soonest" else out

    service_rows = shown(r for r in (service_row(s, on, qs) for s in services) if ahead(r))
    hosts = [p for p in platforms if not images.is_image(p)]
    rows = shown(platform_rows(hosts, orchestration, on, qs))
    image_group = shown(image_rows(platforms, on, qs))
    return SupportRoadmap(
        chips=[
            RoadmapChip(key=k, label=lbl, picked=not everything and k in keys)
            for k, lbl in [*((q.key, q.label) for q in qs), (LATER_KEY, later_label)]
        ],
        sort=sort,
        quarters=[q for q in qs if q.key in keys],
        later_shown=LATER_KEY in keys,
        later_label=later_label,
        services=service_rows,
        platforms=rows,
        images=image_group,
        platform_count=len({x.record_id for r in rows for x in r.records}),
        image_count=len({x.record_id for r in image_group for x in r.records}),
        service_count=len(service_rows),
    )


# --- Roadmap at a glance ---


def _tile(
    kind: Literal["past_end", "quarter", "later"],
    key: str | None,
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
        key=key,
        label=label,
        record_count=len(records),
        platform_count=sum(1 for k, _ in records if k == "platform"),
        image_count=sum(1 for k, _ in records if k == "image"),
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
        *(((images.record_kind(p), p.platform_id), i) for p in platforms for i in p.installations),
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
            "past_end",
            None,
            "Past end",
            owned,
            lambda i: i.support_ends_band == SupportEndsBand.RED,
            on,
        ),
        *(_tile("quarter", q.key, q.label, owned, in_col(n), on) for n, q in enumerate(qs)),
        _tile("later", LATER_KEY, later_label, owned, in_col(None), on),
    ]
