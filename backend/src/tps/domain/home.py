"""Summary, the leadership view (D-46, D-53): pure, every number a count or a date.

Headline (D-48), summary line, Risk by criticality (records by business criticality and
support-ends band), Support ends (ended versions by months past end, the next 12
months, no date), Status by service and Platforms most at risk (top 5 by the report's
`sort_key`). Where to focus is on Priorities (`domain/priorities.py`), Completed work by
month on Completed work (`domain/work_months.py`). No scores, no effort or staffing.
"""

from collections.abc import Iterable, Sequence
from datetime import date
from typing import Literal, NamedTuple

from tps.domain import focus, policy, report
from tps.domain.currency import months_between
from tps.domain.work_months import tickets_in_window
from tps.schemas.common import (
    BusinessCriticality,
    FocusRule,
    JiraWorkType,
    SummaryStatus,
    SupportEndsBand,
    label,
)
from tps.schemas.report import (
    FocusItem,
    HomeHeadline,
    HomeRecordRow,
    HomeStatusCount,
    HomeSummary,
    HomeSupportEnds,
    HomeView,
    RecordRef,
    RiskCell,
    RiskRow,
    SupportVersion,
)
from tps.schemas.snapshot import (
    EvaluatedInstallation,
    EvaluatedPlatform,
    EvaluatedService,
    ReportSnapshot,
    SnapshotTicket,
)

TOP_RECORDS = 5  # Status by service, Platforms most at risk
UPCOMING_MONTHS = 12  # Support ends: "Next 12 months"
SCALE_MONTHS = 36  # Support ends bars: a longer run is drawn full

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


def version_label(i: EvaluatedInstallation) -> str | None:
    """major.minor of the recorded version (no leading v), else the version as recorded."""
    if i.recorded_version is None:
        return None
    line = policy.minor_line(i.recorded_version.strip().removeprefix("v"))
    return f"{line[0]}.{line[1]}" if line else i.recorded_version.strip().removeprefix("v")


def version_name(i: EvaluatedInstallation) -> str:
    v = version_label(i)
    return f"{i.product_display_name} {v}" if v else i.product_display_name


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


# --- Support ends ---


def _versions(rows: Iterable[Placed], on: date) -> list[SupportVersion]:
    """Group by product and version label; records in first-seen order."""
    groups: dict[tuple[str, str | None], list[Placed]] = {}
    for w in rows:
        groups.setdefault((w.installation.product_id, version_label(w.installation)), []).append(w)
    out: list[SupportVersion] = []
    for (product_id, version), items in groups.items():
        first = min(items, key=lambda w: w.installation.sort_key).installation
        end = first.support_end_date
        refs: dict[tuple[str, str], RecordRef] = {}
        for w in items:
            refs.setdefault(
                (w.kind, w.record_id),
                RecordRef(kind=w.kind, record_id=w.record_id, display_name=w.record_name),
            )
        records = list(refs.values())
        out.append(
            SupportVersion(
                product_id=product_id,
                product_display_name=first.product_display_name,
                version=version,
                support_ends_band=first.support_ends_band,
                support_end_date=end,
                months_past_end=months_between(end, on) if end and end < on else None,
                records=records,
                platform_count=sum(1 for r in records if r.kind == "platform"),
                service_count=sum(1 for r in records if r.kind == "service"),
            )
        )
    return out


def _by_date_then_name(v: SupportVersion) -> tuple[date, str, str]:
    return (v.support_end_date or date.max, v.product_display_name.casefold(), v.version or "")


def support_ends(where: Sequence[Placed], on: date) -> HomeSupportEnds:
    horizon = policy.add_calendar_months(on, UPCOMING_MONTHS)
    ended = [w for w in where if w.installation.support_ends_band == SupportEndsBand.RED]
    upcoming = [
        w
        for w in where
        if (end := w.installation.support_end_date) is not None
        and w.installation.support_ends_band != SupportEndsBand.RED
        and on <= end <= horizon
    ]
    no_date = [w for w in where if w.installation.support_ends_band == SupportEndsBand.GRAY]
    return HomeSupportEnds(
        ended=sorted(_versions(ended, on), key=_by_date_then_name),
        upcoming=sorted(_versions(upcoming, on), key=_by_date_then_name),
        no_date=sorted(
            _versions(no_date, on),
            key=lambda v: (v.product_display_name.casefold(), v.version or ""),
        ),
        upcoming_months=UPCOMING_MONTHS,
        scale_months=SCALE_MONTHS,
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


# --- Status by service, Platforms most at risk ---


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


def platform_row(snap: ReportSnapshot, p: EvaluatedPlatform) -> HomeRecordRow:
    return _record_row(
        "platform",
        p,
        p.installations,
        tickets_in_window(snap, service_ids=set(), platform_ids={p.platform_id}),
        record_id=p.platform_id,
        instance_count=0,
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
        support_ends=support_ends(where, snap.assessment_date),
        services=[service_row(snap, s) for s in services[:TOP_RECORDS]],
        service_total=len(services),
        platforms=[platform_row(snap, p) for p in platforms[:TOP_RECORDS]],
        platform_total=len(platforms),
    )
