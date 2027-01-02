"""Summary, the leadership view (D-46, D-53, D-55): pure, every number a count or a date.

Roadmap at a glance (`domain/support_roadmap.py`),
Unplanned work and By team (tickets of the latest three-month group), Risk by criticality
(records by business criticality and support-ends band), Customer-facing exposure
(services marked customer-facing, their own software beside their hosts') and
Internal-facing exposure (Customer-facing No, D-91), each with its CVE counts from
`domain/vulnerabilities.py` when the stored reads are given (D-91 §3, §6). Where to
focus is on Priorities (`domain/priorities.py`), Completed work by month on Completed
work (`domain/work_months.py`). No scores, no effort or staffing.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Literal, NamedTuple

from tps.domain import report, support_roadmap, vulnerabilities
from tps.domain.report import version_name
from tps.domain.work_months import latest_groups, tickets_in_window
from tps.schemas.common import (
    BusinessCriticality,
    CustomerFacing,
    MatrixBand,
    SummaryStatus,
    SupportEndsBand,
)
from tps.schemas.inventory import UNASSIGNED_TEAM_ID
from tps.schemas.report import (
    CustomerFacingExposure,
    ExposureHost,
    ExposureRow,
    ExposureVersion,
    HomeStatusCount,
    HomeSummary,
    HomeView,
    ReadDates,
    RiskCell,
    RiskRow,
    TeamRecordRef,
    TeamRow,
    UnplannedWork,
)
from tps.schemas.snapshot import (
    EvaluatedInstallation,
    EvaluatedPlatform,
    EvaluatedService,
    ReportRollup,
    ReportSnapshot,
)

Kind = Literal["platform", "service"]  # where an installation runs (Missing data keeps it)
RiskKind = Literal["platform", "service"]


class Placed(NamedTuple):
    """One installation where it runs: each installation once (a shared set once)."""

    kind: Kind
    record_id: str
    record_name: str
    installation: EvaluatedInstallation


def placed(
    platforms: Iterable[EvaluatedPlatform], services: Iterable[EvaluatedService]
) -> list[Placed]:
    seen: set[tuple[str, ...]] = set()
    out: list[Placed] = []
    for p in platforms:
        for i in p.installations:
            if ("platform", p.platform_id, i.installation_id) not in seen:
                seen.add(("platform", p.platform_id, i.installation_id))
                out.append(Placed("platform", p.platform_id, p.display_name, i))
    for s in services:
        for inst in s.instances:
            for i in inst.installations:
                if i.support_from_images:
                    continue  # D-78: a custom chart's rollup; its images' contents count
                # Instances sharing a software set hold the same installations (D-42);
                # a chart's components are keyed by the chart's set too.
                key = ("service", s.service_id, inst.component_profile_id, i.installation_id)
                if key not in seen:
                    seen.add(key)
                    out.append(Placed("service", s.service_id, s.display_name, i))
    return out


# --- Summary line ---


def summary(
    platforms: Sequence[EvaluatedPlatform],
    services: Sequence[EvaluatedService],
    where: Sequence[Placed],
) -> HomeSummary:
    p_recs = [report.platform_record(p) for p in platforms]
    s_recs = [report.service_record(s) for s in services]
    statuses: list[HomeStatusCount] = []
    for status in (
        SummaryStatus.RED,
        SummaryStatus.AMBER,
        SummaryStatus.UPDATE,
        SummaryStatus.GRAY,
    ):
        pn = sum(1 for r in p_recs if report.has_status(r, status))
        sn = sum(1 for r in s_recs if report.has_status(r, status))
        statuses.append(
            HomeStatusCount(status=status, count=pn + sn, platform_count=pn, service_count=sn)
        )
    return HomeSummary(
        statuses=statuses,
        record_count=len(platforms) + len(services),
        platform_count=len(platforms),
        service_count=len(services),
        installation_count=len(where),
        dated_installation_count=sum(1 for w in where if w.installation.support_end_date),
    )


# --- Risk by criticality (D-53) ---

CRITICALITY_ORDER = (
    BusinessCriticality.CRITICAL,
    BusinessCriticality.HIGH,
    BusinessCriticality.MODERATE,
    BusinessCriticality.LOW,
    BusinessCriticality.NOT_ASSESSED,
)
# D-98: risk rises to the right, as on the risk matrix and the TPS mark.
BAND_ORDER = (
    SupportEndsBand.OPEN,  # D-79: No end yet
    SupportEndsBand.GREEN,
    SupportEndsBand.GRAY,
    SupportEndsBand.AMBER,
    SupportEndsBand.RED,
)

_L, _M, _H, _E = MatrixBand.LOW, MatrixBand.MODERATE, MatrixBand.HIGH, MatrixBand.EXTREME
# D-98: each cell's shade, criticality against support-ends band (in BAND_ORDER). Supported
# and No end yet are low at every criticality; Not assessed has no place on the matrix.
MATRIX: Mapping[BusinessCriticality, tuple[MatrixBand, ...]] = {
    BusinessCriticality.CRITICAL: (_L, _L, _H, _H, _E),
    BusinessCriticality.HIGH: (_L, _L, _M, _H, _E),
    BusinessCriticality.MODERATE: (_L, _L, _M, _M, _H),
    BusinessCriticality.LOW: (_L, _L, _L, _L, _M),
}


def matrix_band(crit: BusinessCriticality, band: SupportEndsBand) -> MatrixBand | None:
    """A Risk by criticality cell's shade (D-98); None for Not assessed."""
    row = MATRIX.get(crit)
    return row[BAND_ORDER.index(band)] if row else None


def risk_by_criticality(
    platforms: Sequence[EvaluatedPlatform], services: Sequence[EvaluatedService]
) -> list[RiskRow]:
    """Records (platforms and services, each once) by business criticality and their
    own support-ends band, the band the list pages' status filter uses."""
    records: list[tuple[RiskKind, BusinessCriticality, SupportEndsBand]] = [
        *(("platform", p.assessment.business_criticality, p.support_ends_band) for p in platforms),
        *(("service", s.assessment.business_criticality, s.support_ends_band) for s in services),
    ]
    rows: list[RiskRow] = []
    for crit in CRITICALITY_ORDER:
        cells: list[RiskCell] = []
        for band in BAND_ORDER:
            kinds = [k for k, c, b in records if c == crit and b == band]
            cells.append(
                RiskCell(
                    band=band,
                    matrix_band=matrix_band(crit, band),
                    count=len(kinds),
                    platform_count=kinds.count("platform"),
                    service_count=kinds.count("service"),
                )
            )
        rows.append(
            RiskRow(business_criticality=crit, cells=cells, count=sum(c.count for c in cells))
        )
    return rows


# --- Unplanned work and By team (D-53) ---


def unplanned(
    snap: ReportSnapshot,
    platforms: Sequence[EvaluatedPlatform],
    services: Sequence[EvaluatedService],
) -> UnplannedWork:
    """The unplanned share of the latest three-month group and the one before, each ticket
    once however many of the records it is attributed to."""
    tickets = tickets_in_window(
        snap,
        service_ids={s.service_id for s in services},
        platform_ids={p.platform_id for p in platforms},
    )
    latest, previous = latest_groups(tickets, snap.assessment_date)
    return UnplannedWork(latest=latest, previous=previous)


def _refs(
    platforms: Sequence[EvaluatedPlatform], services: Sequence[EvaluatedService]
) -> list[TeamRecordRef]:
    refs = [
        *(
            TeamRecordRef(kind="platform", record_id=p.platform_id, display_name=p.display_name)
            for p in platforms
        ),
        *(
            TeamRecordRef(kind="service", record_id=s.service_id, display_name=s.display_name)
            for s in services
        ),
    ]
    return sorted(refs, key=lambda r: r.display_name.lower())


def by_team(
    snap: ReportSnapshot,
    platforms: Sequence[EvaluatedPlatform],
    services: Sequence[EvaluatedService],
) -> list[TeamRow]:
    """Each team with records (Unassigned included): records by their own support-ends band,
    and the tickets of the latest three-month group attributed to any of its records. A
    ticket on records of two teams counts once for each, so rows can add up to more than
    Unplanned work's count. Most EOL records first, then Ends soon, then name; Unassigned
    last."""
    teams: dict[str, tuple[str, list[EvaluatedPlatform], list[EvaluatedService]]] = {}
    for p in platforms:
        teams.setdefault(p.team_id, (p.team_name, [], []))[1].append(p)
    for s in services:
        teams.setdefault(s.team_id, (s.team_name, [], []))[2].append(s)
    rows: list[TeamRow] = []
    for team_id, (name, ps, ss) in teams.items():
        bands = [r.support_ends_band for r in (*ps, *ss)]
        tickets = tickets_in_window(
            snap,
            service_ids={s.service_id for s in ss},
            platform_ids={p.platform_id for p in ps},
        )
        latest, _ = latest_groups(tickets, snap.assessment_date)
        unassigned = team_id == UNASSIGNED_TEAM_ID
        rows.append(
            TeamRow(
                team_id=team_id,
                display_name=name,
                record_count=len(bands),
                platform_count=len(ps),
                service_count=len(ss),
                eol_count=bands.count(SupportEndsBand.RED),
                ends_soon_count=bands.count(SupportEndsBand.AMBER),
                work=latest,
                records=_refs(ps, ss) if unassigned else [],
            )
        )
    return sorted(
        rows,
        key=lambda r: (
            r.team_id == UNASSIGNED_TEAM_ID,
            -r.eol_count,
            -r.ends_soon_count,
            r.display_name.lower(),
        ),
    )


# --- Customer-facing exposure (D-53) ---


def _worst_per_product(
    installations: Iterable[EvaluatedInstallation],
) -> list[EvaluatedInstallation]:
    """Each product once, at its most-at-risk installation, in report order."""
    worst: dict[str, EvaluatedInstallation] = {}
    for i in sorted(installations, key=lambda i: i.sort_key):
        worst.setdefault(i.product_id, i)
    return list(worst.values())


def _version(i: EvaluatedInstallation) -> ExposureVersion:
    """The hover's words (D-53): "PostgreSQL 9.0 ended 2015-10-08", "nginx 1.20, no date";
    inside an image (M52) it names the image: "Debian 11 in postgres:14.3-bullseye …"."""
    name = version_name(i)
    where = f"{name} in {i.image_reference}" if i.image_reference else name
    end = i.support_end_date
    if end is None:
        text = f"{where}, no date"
    else:
        text = f"{where} {'ended' if i.support_ends_band == SupportEndsBand.RED else 'ends'} {end}"
    return ExposureVersion(
        name=name,
        support_ends_band=i.support_ends_band,
        support_end_date=end,
        text=text,
    )


def _host(p: EvaluatedPlatform) -> ExposureHost:
    """The platform's own software only (D-50): a host's status is shown beside the
    service's, never folded into it."""
    ended = [
        i for i in _worst_per_product(p.installations) if i.support_ends_band == SupportEndsBand.RED
    ]
    ended.sort(key=lambda i: (i.support_end_date is None, i.support_end_date or date.max))
    return ExposureHost(
        platform_id=p.platform_id,
        display_name=p.display_name,
        support_ends_band=p.support_ends_band,
        past_end=[_version(i) for i in ended],
    )


def exposure_row(
    s: EvaluatedService,
    platforms: Mapping[str, EvaluatedPlatform],
    vulns: vulnerabilities.Stored | None = None,
) -> ExposureRow:
    own = [i for inst in s.instances for i in inst.installations if not i.support_from_images]
    host_ids = dict.fromkeys(inst.hosting_platform_id for inst in s.instances)
    software = report.software_counts(own)
    shown, shown_count = _support_shown(s.support_ends_band, software)
    hosts = sorted(
        (_host(platforms[h]) for h in host_ids if h in platforms),
        key=lambda h: h.display_name.lower(),
    )
    return ExposureRow(
        service_id=s.service_id,
        display_name=s.display_name,
        business_criticality=s.assessment.business_criticality,
        support_ends_band=s.support_ends_band,
        support_shown_band=shown,
        support_shown_count=shown_count,
        software=software,
        versions=[_version(i) for i in _worst_per_product(own)],
        hosts=hosts,
        host_past_end_count=sum(1 for h in hosts if h.support_ends_band == SupportEndsBand.RED),
        own_cves=vulnerabilities.counts(
            vulns, vulnerabilities.for_service(s.service_id, s.display_name)
        )
        if vulns
        else None,
        host_cves=vulnerabilities.counts(
            vulns, vulnerabilities.for_hosts(s.service_id, s.display_name, host_ids)
        )
        if vulns
        else None,
    )


def _support_shown(band: SupportEndsBand, software: ReportRollup) -> tuple[SupportEndsBand, int]:
    """D-100: Service software's Support in the exposure panels. No end yet (D-79: supported,
    no end announced) is no risk to the service, so it reads as Supported there, counted with
    the Supported products; every other band as it is. Display only: the service's own band,
    its order and every count elsewhere keep No end yet."""
    count = {
        SupportEndsBand.RED: software.red_count,
        SupportEndsBand.AMBER: software.amber_count,
        SupportEndsBand.GRAY: software.gray_count,
        SupportEndsBand.OPEN: software.open_count,
        SupportEndsBand.GREEN: software.green_count,
    }
    if band in (SupportEndsBand.OPEN, SupportEndsBand.GREEN):
        return SupportEndsBand.GREEN, software.green_count + software.open_count
    return band, count[band]


def customer_facing(
    snap: ReportSnapshot,
    services: Sequence[EvaluatedService],
    vulns: vulnerabilities.Stored | None = None,
    *,
    marked_as: CustomerFacing = CustomerFacing.YES,
) -> CustomerFacingExposure:
    """Services marked customer-facing (or, D-91 §2, marked No), most critical first, then
    by their own status (the report's `sort_key`). Hosts are looked up among all platforms:
    a service's host may belong to another team."""
    platforms = {p.platform_id: p for p in snap.platforms}
    marked = sorted(
        (s for s in services if s.customer_facing == marked_as),
        key=lambda s: (CRITICALITY_ORDER.index(s.assessment.business_criticality), s.sort_key),
    )
    return CustomerFacingExposure(
        rows=[exposure_row(s, platforms, vulns) for s in marked],
        service_count=len(services),
        not_assessed_count=sum(
            1 for s in services if s.customer_facing == CustomerFacing.NOT_ASSESSED
        ),
    )


# --- The view ---


def home_view(
    snap: ReportSnapshot,
    *,
    team_id: str | None,
    vulns: vulnerabilities.Stored | None = None,
    read: ReadDates | None = None,
) -> HomeView:
    platforms = sorted(
        (p for p in snap.platforms if team_id is None or p.team_id == team_id),
        key=lambda p: p.sort_key,
    )
    services = sorted(
        (s for s in snap.services if team_id is None or s.team_id == team_id),
        key=lambda s: s.sort_key,
    )
    where = placed(platforms, services)
    return HomeView(
        meta=report.meta(snap),
        summary=summary(platforms, services, where),
        risk_by_criticality=risk_by_criticality(platforms, services),
        glance=support_roadmap.glance(snap, team_id=team_id),
        unplanned=unplanned(snap, platforms, services),
        by_team=by_team(snap, platforms, services),
        customer_facing=customer_facing(snap, services, vulns),
        internal_facing=customer_facing(snap, services, vulns, marked_as=CustomerFacing.NO),
        read_dates=read
        or ReadDates(evidence=snap.evidence_refreshed_at, vulnerabilities=None, jira=None),
    )
