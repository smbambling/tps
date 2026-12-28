"""Summary, the leadership view (D-46, D-53): pure, every number a count or a date.

Headline (D-48), summary line, Roadmap at a glance (`domain/support_roadmap.py`),
Unplanned work and By team (tickets of the latest three-month group), Risk by criticality
(records by business criticality and support-ends band), and until M35 Status by service
(top 5 by the report's `sort_key`). Where to focus is on Priorities
(`domain/priorities.py`), Completed work by month on Completed work
(`domain/work_months.py`). No scores, no effort or staffing.
"""

from collections.abc import Iterable, Sequence
from typing import Literal, NamedTuple

from tps.domain import focus, report, support_roadmap
from tps.domain.report import version_name
from tps.domain.work_months import latest_groups, tickets_in_window
from tps.schemas.common import (
    BusinessCriticality,
    FocusRule,
    JiraWorkType,
    SummaryStatus,
    SupportEndsBand,
    label,
)
from tps.schemas.inventory import UNASSIGNED_TEAM_ID
from tps.schemas.report import (
    FocusItem,
    HomeHeadline,
    HomeRecordRow,
    HomeStatusCount,
    HomeSummary,
    HomeView,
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
    ReportSnapshot,
    SnapshotTicket,
)

TOP_RECORDS = 5  # Status by service

Kind = Literal["platform", "service"]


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
BAND_ORDER = (
    SupportEndsBand.RED,
    SupportEndsBand.AMBER,
    SupportEndsBand.GREEN,
    SupportEndsBand.GRAY,
)


def risk_by_criticality(
    platforms: Sequence[EvaluatedPlatform], services: Sequence[EvaluatedService]
) -> list[RiskRow]:
    """Records (platforms and services, each once) by business criticality and their own
    support-ends band, the band the list pages' status filter uses."""
    records: list[tuple[Kind, BusinessCriticality, SupportEndsBand]] = [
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


# --- Status by service (until M35) ---


def _record_row(
    kind: Kind,
    r: EvaluatedPlatform | EvaluatedService,
    installations: Sequence[EvaluatedInstallation],
    tickets: Sequence[SnapshotTicket],
    *,
    record_id: str,
    instance_count: int,
) -> HomeRecordRow:
    worst: dict[str, EvaluatedInstallation] = {}
    for i in sorted(installations, key=lambda i: i.sort_key):
        worst.setdefault(i.product_id, i)
    eol = [i for i in worst.values() if i.support_ends_band == SupportEndsBand.RED]
    ended = [i.support_end_date for i in eol if i.support_end_date]
    return HomeRecordRow(
        kind=kind,
        record_id=record_id,
        display_name=r.display_name,
        team_name=r.team_name,
        support_ends_band=r.support_ends_band,
        earliest_support_end_date=r.earliest_support_end_date,
        software=report.software_counts(installations),
        eol_versions=list(dict.fromkeys(version_name(i) for i in eol)),
        oldest_end_date=min(ended) if ended else None,
        product_count=len(worst),
        instance_count=instance_count,
        ticket_count=len(tickets),
        unplanned_count=sum(1 for t in tickets if t.work_type == JiraWorkType.UNPLANNED),
    )


def service_row(snap: ReportSnapshot, s: EvaluatedService) -> HomeRecordRow:
    return _record_row(
        "service",
        s,
        [i for inst in s.instances for i in inst.installations],
        tickets_in_window(snap, service_ids={s.service_id}, platform_ids=set()),
        record_id=s.service_id,
        instance_count=len(s.instances),
    )


# --- Headline (D-48) ---

# What the top rule says about a record; both default rules fire only for High+ records
# (D-28, D-36), so the headline says "critical" as the rule's label does.
_RULE_WORDS: dict[FocusRule, tuple[str, str]] = {
    FocusRule.CRITICAL_LIFECYCLE: ("has lifecycle risk", "have lifecycle risk"),
    FocusRule.LIKELY_UNSUPPORTED: (
        "may run an unsupported release line",
        "may run an unsupported release line",
    ),
}
_RULE_SHORT: dict[FocusRule, str] = {
    FocusRule.CRITICAL_LIFECYCLE: "lifecycle risk",
    FocusRule.LIKELY_UNSUPPORTED: "a likely unsupported release line",
}


def _records_phrase(n: int) -> str:
    return f"{n} critical record" if n == 1 else f"{n} critical records"


def headline(items: Sequence[FocusItem]) -> HomeHeadline | None:
    """Records with a default suggestion, worded by the first rule (rule order) among
    them: "5 critical records have lifecycle risk"; when not all share it, "6 critical
    records need attention, 5 with lifecycle risk". None when no record has one."""
    shown = focus.shown(items, show_all=False)
    if not shown:
        return None
    rules = {s.rule for i in shown for s in i.suggestions}
    top = min(rules, key=focus.RULE_ORDER.index)
    with_top = sum(1 for i in shown if any(s.rule == top for s in i.suggestions))
    n = len(shown)
    one, many = _RULE_WORDS.get(top, ("needs attention", "need attention"))
    if with_top == n:
        text = f"{_records_phrase(n)} {one if n == 1 else many}"
    else:
        short = _RULE_SHORT.get(top, label(top).lower())
        verb = "needs" if n == 1 else "need"
        text = f"{_records_phrase(n)} {verb} attention, {with_top} with {short}"
    return HomeHeadline(record_count=n, rule=top, rule_count=with_top, text=text)


# --- The view ---


def home_view(snap: ReportSnapshot, *, team_id: str | None) -> HomeView:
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
        headline=headline(report.focus_items(snap, team_id=team_id)),
        summary=summary(platforms, services, where),
        risk_by_criticality=risk_by_criticality(platforms, services),
        glance=support_roadmap.glance(snap, team_id=team_id),
        unplanned=unplanned(snap, platforms, services),
        by_team=by_team(snap, platforms, services),
        services=[service_row(snap, s) for s in services[:TOP_RECORDS]],
        service_total=len(services),
    )
