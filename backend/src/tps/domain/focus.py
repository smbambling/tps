"""'Where to focus' (D-18, D-28): deterministic rules that combine assessments,
findings and Jira facts. Each suggestion cites the facts that
triggered it. Facts only (D-14): never effort, staffing or capacity.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from tps.domain import policy
from tps.domain.currency import months_between
from tps.schemas.common import (
    BusinessCriticality,
    DocumentationCoverage,
    FindingCode,
    FocusFactCode,
    FocusRule,
    ObservabilityCoverage,
    ReleaseLineTier,
    SinglePointOfFailure,
    WorkFilter,
    label,
)
from tps.schemas.evidence import JiraWorkSummary
from tps.schemas.inventory import OperationalAssessment
from tps.schemas.report import (
    AttentionItem,
    Finding,
    FocusChip,
    FocusFact,
    FocusGroup,
    FocusItem,
    FocusMember,
    FocusRow,
    FocusSuggestion,
    FocusTag,
    FocusWhy,
)
from tps.schemas.snapshot import (
    EvaluatedInstallation,
    EvaluatedPlatform,
    EvaluatedService,
    SortKey,
)

MIN_TICKETS = 5
UNPLANNED_SHARE_PERCENT = 50

HIGH_PLUS = (BusinessCriticality.CRITICAL, BusinessCriticality.HIGH)  # rank order
THIN_OBSERVABILITY = {ObservabilityCoverage.NONE, ObservabilityCoverage.BASIC}
THIN_DOCUMENTATION = {DocumentationCoverage.NONE, DocumentationCoverage.BASIC}
DEFAULT_VISIBLE = {FocusRule.CRITICAL_LIFECYCLE, FocusRule.UPGRADE_WORK}
# D-56: findings that are upgrade work (the Upgrades due record bands; Extended is not).
UPGRADE_FINDINGS = {FindingCode.SUPPORT_ENDED, FindingCode.EOL, FindingCode.SUPPORT_ENDS_SOON}
RULE_ORDER = list(FocusRule)

Summaries = Mapping[tuple[str, str], JiraWorkSummary]


@dataclass(frozen=True)
class FocusInput:
    item_type: Literal["platform", "service"]
    item_id: str
    display_name: str
    assessment: OperationalAssessment
    sort_key: SortKey
    findings: list[Finding] = field(default_factory=list[Finding])
    work: JiraWorkSummary | None = None
    # D-36: installations whose release line is Likely unsupported (no lifecycle evidence).
    quiet_lines: list[EvaluatedInstallation] = field(default_factory=list[EvaluatedInstallation])
    # D-44: chart installation ID → "kube-prometheus-stack 82.2.0", to cite a component's chart.
    chart_names: Mapping[str, str] = field(default_factory=dict[str, str])


def _fact(code: FocusFactCode, value: str) -> FocusFact:
    return FocusFact(code=code, value=value)


def _suggestion(
    rule: FocusRule,
    facts: list[FocusFact],
    findings: list[Finding] | None = None,
    *,
    visible: bool | None = None,
) -> FocusSuggestion:
    return FocusSuggestion(
        rule=rule,
        default_visible=rule in DEFAULT_VISIBLE if visible is None else visible,
        facts=facts,
        findings=findings or [],
    )


def _line_fact(i: EvaluatedInstallation, chart_names: Mapping[str, str]) -> str:
    """Cites the chart itself or the chart a component comes with (D-44 points 6, 7)."""
    a = i.release_line_activity
    assert a is not None
    if i.kind == "chart":
        subject = f"{i.product_display_name} chart {i.recorded_version}"
    elif chart := chart_names.get(i.owner_chart_installation_id or ""):
        subject = f"{i.product_display_name} {i.recorded_version} (from chart {chart})"
    else:
        subject = f"{i.product_display_name} {i.recorded_version}"
    return f"{subject}: no {a.line} release in {a.months_since} months, newest line {a.newest_line}"


def chart_names(installations: Iterable[EvaluatedInstallation]) -> dict[str, str]:
    return {
        i.installation_id: f"{i.product_display_name} {i.recorded_version}"
        for i in installations
        if i.kind == "chart"
    }


def likely_unsupported(
    installations: Iterable[EvaluatedInstallation],
) -> list[EvaluatedInstallation]:
    """Installations on a Likely unsupported release line (D-36), once per ID."""
    seen: set[str] = set()
    out: list[EvaluatedInstallation] = []
    for i in sorted(installations, key=lambda i: i.sort_key):
        a = i.release_line_activity
        if a and a.tier == ReleaseLineTier.LIKELY_UNSUPPORTED and i.installation_id not in seen:
            seen.add(i.installation_id)
            out.append(i)
    return out


def not_assessed(a: OperationalAssessment) -> list[str]:
    dims = [
        (a.business_criticality, "Business criticality"),
        (a.observability_coverage, "Observability"),
        (a.documentation_coverage, "Documentation"),
        (a.staff_proficiency, "Staff proficiency"),
        (a.single_point_of_failure, "Single point of failure"),
    ]
    return [name for value, name in dims if value == "not_assessed"]


def suggestions(x: FocusInput) -> list[FocusSuggestion]:
    """Every rule that fires for one record, in rule order."""
    a = x.assessment
    high = a.business_criticality in HIGH_PLUS
    crit = _fact(FocusFactCode.BUSINESS_CRITICALITY, label(a.business_criticality))
    tickets = x.work.ticket_count if x.work else 0
    out: list[FocusSuggestion] = []

    # 1. High+ criticality with a lifecycle finding.
    if high and x.findings:
        out.append(_suggestion(FocusRule.CRITICAL_LIFECYCLE, [crit], x.findings))

    # 1b. Support unknown, release line likely unsupported (D-36): inferred, so shown by
    #     default only for High+ criticality.
    if x.quiet_lines:
        out.append(
            _suggestion(
                FocusRule.LIKELY_UNSUPPORTED,
                [
                    crit,
                    _fact(
                        FocusFactCode.RELEASE_LINE,
                        "; ".join(_line_fact(i, x.chart_names) for i in x.quiet_lines),
                    ),
                ],
                visible=high,
            )
        )

    # 2. High+ criticality with a single point of failure or thin observability.
    if high:
        facts: list[FocusFact] = []
        if a.single_point_of_failure == SinglePointOfFailure.YES:
            facts.append(
                _fact(FocusFactCode.SINGLE_POINT_OF_FAILURE, label(a.single_point_of_failure))
            )
        if a.observability_coverage in THIN_OBSERVABILITY:
            facts.append(
                _fact(FocusFactCode.OBSERVABILITY_COVERAGE, label(a.observability_coverage))
            )
        if facts:
            out.append(_suggestion(FocusRule.CRITICAL_RESILIENCE, [crit, *facts]))

    # 3. Enough tickets plus an unplanned-heavy mix, one participant, or thin documentation.
    if x.work and tickets >= MIN_TICKETS:
        w = x.work
        facts = []
        if 100 * w.unplanned_count >= UNPLANNED_SHARE_PERCENT * tickets:
            pct = round(100 * w.unplanned_count / tickets)
            facts.append(
                _fact(FocusFactCode.UNPLANNED, f"{w.unplanned_count} of {tickets} ({pct}%)")
            )
        if w.participant_count == 1:
            facts.append(_fact(FocusFactCode.PARTICIPANTS, "1"))
        if a.documentation_coverage in THIN_DOCUMENTATION:
            facts.append(
                _fact(FocusFactCode.DOCUMENTATION_COVERAGE, label(a.documentation_coverage))
            )
        if facts:
            out.append(
                _suggestion(
                    FocusRule.JIRA_STRAIN, [_fact(FocusFactCode.TICKETS, str(tickets)), *facts]
                )
            )

    # 4. Assessment gaps that matter: unknown criticality on a record with findings
    #    or tickets, or High+ criticality with other dimensions not assessed.
    missing = not_assessed(a)
    trigger: list[FocusFact] = []
    if a.business_criticality == BusinessCriticality.NOT_ASSESSED:
        if x.findings:
            trigger.append(_fact(FocusFactCode.NEEDS_ATTENTION, str(len(x.findings))))
        if tickets >= MIN_TICKETS:
            trigger.append(_fact(FocusFactCode.TICKETS, str(tickets)))
    elif high and missing:
        trigger.append(crit)
    if trigger:
        out.append(
            _suggestion(
                FocusRule.ASSESSMENT_GAP,
                [*trigger, _fact(FocusFactCode.NOT_ASSESSED, ", ".join(missing))],
            )
        )

    # 5. Other upgrade work (D-56): below High, the record's own software is past its
    #    support end or EOL, ends within 6 months, or is on a Likely unsupported line. High+
    #    records with the same findings are under rules 1 and 1b.
    due = [f for f in x.findings if f.code in UPGRADE_FINDINGS]
    if not high and (due or x.quiet_lines):
        facts = [crit]
        if not due:
            facts.append(
                _fact(
                    FocusFactCode.RELEASE_LINE,
                    "; ".join(_line_fact(i, x.chart_names) for i in x.quiet_lines),
                )
            )
        out.append(_suggestion(FocusRule.UPGRADE_WORK, facts, due))
    return out


# Below High, most critical first (D-56: Other upgrade work's tie-break).
LOWER = (BusinessCriticality.MODERATE, BusinessCriticality.LOW, BusinessCriticality.NOT_ASSESSED)


def _upgrade_urgency(first: FocusSuggestion) -> tuple[int, date, int]:
    """Other upgrade work (D-56), as Upgrades due ordered it: past end or EOL, then ends
    soon, then a Likely unsupported line only; then the earliest support end."""
    if first.rule != FocusRule.UPGRADE_WORK:
        return (0, date.min, 0)
    codes = {f.code for f in first.findings}
    band = (
        0
        if codes & {FindingCode.SUPPORT_ENDED, FindingCode.EOL}
        else 1
        if FindingCode.SUPPORT_ENDS_SOON in codes
        else 2
    )
    ends = [f.support_end_date for f in first.findings if f.support_end_date]
    return (band, min(ends, default=date.max), 0)


def _rank(
    first: FocusSuggestion, c: BusinessCriticality
) -> tuple[int, int, tuple[int, date, int], int]:
    """A record's place by its first suggestion on view: rule order, then High+ criticality,
    then (Other upgrade work) urgency and the lower criticality."""
    return (
        RULE_ORDER.index(first.rule),
        HIGH_PLUS.index(c) if c in HIGH_PLUS else len(HIGH_PLUS),
        _upgrade_urgency(first),
        LOWER.index(c) if c in LOWER else 0,
    )


def _order(
    x: FocusInput, found: list[FocusSuggestion]
) -> tuple[tuple[int, int, tuple[int, date, int], int], SortKey]:
    return (_rank(found[0], x.assessment.business_criticality), x.sort_key)


def focus(inputs: Iterable[FocusInput]) -> list[FocusItem]:
    """One entry per record with at least one suggestion, most important first."""
    scored = [(x, s) for x in inputs if (s := suggestions(x))]
    scored.sort(key=lambda p: _order(*p))
    return [
        FocusItem(
            item_type=x.item_type,
            item_id=x.item_id,
            display_name=x.display_name,
            business_criticality=x.assessment.business_criticality,
            suggestions=s,
        )
        for x, s in scored
    ]


def shown(items: Iterable[FocusItem], *, show_all: bool) -> list[FocusItem]:
    """The suggestions on view: only `default_visible` ones unless "Show other rules" is
    on; records left with none drop out."""
    out: list[FocusItem] = []
    for item in items:
        kept = [s for s in item.suggestions if show_all or s.default_visible]
        if kept:
            out.append(item.model_copy(update={"suggestions": kept}))
    # A hidden first rule no longer places the record (stable: the report order breaks ties).
    out.sort(key=lambda i: _rank(i.suggestions[0], i.business_criticality))
    return out


# --- The compact table (D-51): rows grouped by their first rule ---

FINDING_ORDER = list(FindingCode)  # most severe first


def _shown_version(v: str) -> str:
    """Display text drops a leading `v` (D-37)."""
    v = v.strip()
    return v[1:] if v[:1] in {"v", "V"} and v[1:2].isdigit() else v


def chip_label(f: Finding) -> str:
    """Product and major.minor line, as Support ends names versions ("CentOS 7.9")."""
    if f.recorded_version is None:
        return f.product_display_name
    shown = _shown_version(f.recorded_version)
    line = policy.minor_line(shown)
    return f"{f.product_display_name} {f'{line[0]}.{line[1]}' if line else shown}"


def finding_sentence(f: Finding) -> str:
    """D-46 wording: "Prometheus 3.9.1: Support ended (2026-02-17) on PROM1 IAD"."""
    version = f" {_shown_version(f.recorded_version)}" if f.recorded_version else ""
    text = f"{f.product_display_name}{version}: {label(f.code)}"
    if f.support_end_date:
        text += f" ({f.support_end_date.isoformat()})"
    names = f.instance_names or f.instance_ids
    if names:
        text += f" on {', '.join(names)}"
    elif f.installation_count > 1:
        text += f" in {f.installation_count} installations"
    return text


def upgrade_target(f: Finding) -> str:
    """D-54: what to upgrade to, for Where to focus's Why hover ("upgrade to 15.20")."""
    if not f.update_to:
        return "no newer release known"
    to = _shown_version(f.update_to)
    if f.update_basis == "chart" and f.chart_version:
        return f"chart {f.chart_version} brings {to}"
    return f"upgrade to {to}"


def chips(findings: Iterable[Finding]) -> list[FocusChip]:
    """Most severe finding first, then the earliest support end (undated last)."""
    ordered = sorted(
        findings,
        key=lambda f: (FINDING_ORDER.index(f.code), f.support_end_date or date.max),
    )
    return [
        FocusChip(
            installation_id=f.installation_id,
            label=chip_label(f),
            support_ends_band=f.support_ends_band,
            support_end_date=f.support_end_date,
            text=finding_sentence(f),
        )
        for f in ordered
    ]


# What a Why count says (D-53): "2 past end", "1 ends soon".
WHY_WORDS: dict[FindingCode, str] = {
    FindingCode.SUPPORT_ENDED: "past end",
    FindingCode.EOL: "EOL",
    FindingCode.SUPPORT_ENDS_SOON: "ends soon",
    FindingCode.EXTENDED: "Extended",
}


def why(findings: Iterable[Finding]) -> list[FocusWhy]:
    """The findings counted by code, most severe first; each count's hover names the
    versions (the chips' sentences, in chip order) with their upgrade target (D-54)."""
    by_code: dict[FindingCode, list[Finding]] = {}
    ordered = sorted(
        findings,
        key=lambda f: (FINDING_ORDER.index(f.code), f.support_end_date or date.max),
    )
    for f in ordered:
        by_code.setdefault(f.code, []).append(f)
    return [
        FocusWhy(
            code=code,
            support_ends_band=fs[0].support_ends_band,
            count=len(fs),
            text=f"{len(fs)} {WHY_WORDS[code]}",
            versions=[f"{finding_sentence(f)}, {upgrade_target(f)}" for f in fs],
        )
        for code, fs in by_code.items()
    ]


def facts_text(s: FocusSuggestion) -> str:
    """The rule's facts as short text; criticality has its own column, so it is left out."""
    return "; ".join(
        f"{label(f.code)}: {f.value}"
        for f in s.facts
        if f.code != FocusFactCode.BUSINESS_CRITICALITY
    )


def _oldest(oldest: date | None, on: date) -> tuple[date | None, int | None, bool]:
    """The oldest support end, its full months past or until, and whether it is past."""
    if oldest is None:
        return (None, None, False)
    return (oldest, months_between(min(oldest, on), max(oldest, on)), oldest < on)


def row(item: FocusItem, on: date) -> FocusRow:
    """One record on view: its first rule's findings as chips (or its facts as text when
    the rule has none), the oldest support end, and its other rules as tags."""
    first, *others = item.suggestions
    found = chips(first.findings)
    ends = [c.support_end_date for c in found if c.support_end_date]
    oldest, months, past = _oldest(min(ends) if ends else None, on)
    return FocusRow(
        item_type=item.item_type,
        item_id=item.item_id,
        display_name=item.display_name,
        business_criticality=item.business_criticality,
        rule=first.rule,
        chips=found,
        oldest_end_date=oldest,
        oldest_months=months,
        oldest_past=past,
        facts_text=None if first.findings else facts_text(first),
        why=why(first.findings),
        tags=[FocusTag(rule=s.rule, text=facts_text(s)) for s in others],
    )


# --- Folding identical platform rows (D-57) ---

FoldKey = tuple[
    FocusRule,
    BusinessCriticality,
    tuple[tuple[str, str], ...],
    str | None,
    tuple[tuple[FocusRule, str], ...],
]


def fold_key(item: FocusItem) -> FoldKey:
    """What must match for platforms to share a row: the first rule on view, criticality,
    the versions behind the Why counts (as the chips name them, each with its finding
    kind), the rule's facts when it has no findings, and the other rules as tags."""
    first, *others = item.suggestions
    return (
        first.rule,
        item.business_criticality,
        tuple(sorted((f.code.value, chip_label(f)) for f in first.findings)),
        None if first.findings else facts_text(first),
        tuple((s.rule, facts_text(s)) for s in others),
    )


def _member(r: FocusRow) -> FocusMember:
    return FocusMember(
        item_id=r.item_id,
        display_name=r.display_name,
        oldest_end_date=r.oldest_end_date,
        oldest_months=r.oldest_months,
        oldest_past=r.oldest_past,
    )


def _merged(members: Sequence[FocusRow], on: date) -> FocusRow:
    """The first member's row naming every member: titled by the versions they share (their
    names for a rule with no findings), the earliest oldest end, and each Why count's hover
    naming every distinct version sentence (the counts are the same)."""
    head = members[0]
    if len(members) == 1:
        return head
    ends = [m.oldest_end_date for m in members if m.oldest_end_date]
    oldest, months, past = _oldest(min(ends) if ends else None, on)
    whys: list[FocusWhy] = []
    for w in head.why:
        versions = list(
            dict.fromkeys(v for m in members for x in m.why if x.code == w.code for v in x.versions)
        )
        whys.append(w.model_copy(update={"versions": versions}))
    return head.model_copy(
        update={
            "oldest_end_date": oldest,
            "oldest_months": months,
            "oldest_past": past,
            "why": whys,
            "fold_label": ", ".join(
                dict.fromkeys(c.label for c in head.chips) or (m.display_name for m in members)
            ),
            "members": [_member(m) for m in members],
        }
    )


def rows(items: Iterable[FocusItem], on: date) -> list[FocusRow]:
    """Every record on view as a row, in order; platforms with the same fold key share one
    row at the first one's place (D-57). Services never fold."""
    folds: list[list[FocusRow]] = []
    at: dict[FoldKey, int] = {}
    for item in items:
        r = row(item, on)
        if item.item_type == "platform":
            key = fold_key(item)
            if key in at:
                folds[at[key]].append(r)
                continue
            at[key] = len(folds)
        folds.append([r])
    return [_merged(f, on) for f in folds]


def groups(rows: Sequence[FocusRow], totals: Mapping[FocusRule, int]) -> list[FocusGroup]:
    """Consecutive rows with one first rule form a group; `totals` counts records on every
    page (a folded row's members each count, D-57)."""
    out: list[FocusGroup] = []
    for r in rows:
        if out and out[-1].rule == r.rule:
            out[-1].rows.append(r)
        else:
            out.append(FocusGroup(rule=r.rule, record_count=totals.get(r.rule, 0), rows=[r]))
    return out


def _findings(attention: Iterable[AttentionItem]) -> dict[str, list[Finding]]:
    return {a.item_id: a.findings for a in attention}


def platform_inputs(
    platforms: Iterable[EvaluatedPlatform], attention: Iterable[AttentionItem], work: Summaries
) -> list[FocusInput]:
    """Uses only the platform's own installations and Jira (never its services')."""
    findings = _findings(attention)
    return [
        FocusInput(
            item_type="platform",
            item_id=p.platform_id,
            display_name=p.display_name,
            assessment=p.assessment,
            sort_key=p.sort_key,
            findings=findings.get(p.platform_id, []),
            work=work.get(("platform", p.platform_id)),
            quiet_lines=likely_unsupported(p.installations),
            chart_names=chart_names(p.installations),
        )
        for p in platforms
    ]


def service_inputs(
    services: Iterable[EvaluatedService], attention: Iterable[AttentionItem], work: Summaries
) -> list[FocusInput]:
    """Findings are the report's (shared-profile findings once); Jira from the
    service-level summary, which counts each ticket once."""
    findings = _findings(attention)
    return [
        FocusInput(
            item_type="service",
            item_id=s.service_id,
            display_name=s.display_name,
            assessment=s.assessment,
            sort_key=s.sort_key,
            findings=findings.get(s.service_id, []),
            work=work.get(("service", s.service_id)),
            quiet_lines=likely_unsupported(i for inst in s.instances for i in inst.installations),
            chart_names=chart_names(i for inst in s.instances for i in inst.installations),
        )
        for s in services
    ]


def platform_focus(
    platforms: Iterable[EvaluatedPlatform], attention: Iterable[AttentionItem], work: Summaries
) -> list[FocusItem]:
    return focus(platform_inputs(platforms, attention, work))


def service_focus(
    services: Iterable[EvaluatedService], attention: Iterable[AttentionItem], work: Summaries
) -> list[FocusItem]:
    return focus(service_inputs(services, attention, work))


def all_work(summaries: Mapping[WorkFilter, list[JiraWorkSummary]]) -> Summaries:
    return {(s.boundary_type, s.boundary_id): s for s in summaries.get(WorkFilter.ALL, [])}
