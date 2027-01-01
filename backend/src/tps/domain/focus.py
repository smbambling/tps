"""'Where to focus' (D-18, D-28, D-58): deterministic rules that combine assessments
and findings, every rule always on view; no Jira facts (D-59). Each suggestion cites the facts that
triggered it. Facts only (D-14): never effort, staffing or capacity.
"""

from collections.abc import Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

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
    label,
)
from tps.schemas.inventory import OperationalAssessment
from tps.schemas.report import (
    AttentionItem,
    Finding,
    FocusChip,
    FocusFact,
    FocusGroup,
    FocusItem,
    FocusLikely,
    FocusMember,
    FocusRow,
    FocusSuggestion,
    FocusWhy,
    RecordKind,
)
from tps.schemas.snapshot import (
    EvaluatedInstallation,
    EvaluatedPlatform,
    EvaluatedService,
    SortKey,
)

HIGH_PLUS = (BusinessCriticality.CRITICAL, BusinessCriticality.HIGH)  # rank order
THIN_OBSERVABILITY = {ObservabilityCoverage.NONE, ObservabilityCoverage.BASIC}
# D-63: Documentation shown in the warning tone (a fact only; no rule uses it).
THIN_DOCUMENTATION = {DocumentationCoverage.NONE, DocumentationCoverage.BASIC}
# D-56: findings that are upgrade work (the Upgrades due record bands; Extended is not).
UPGRADE_FINDINGS = {FindingCode.SUPPORT_ENDED, FindingCode.EOL, FindingCode.SUPPORT_ENDS_SOON}
RULE_ORDER = list(FocusRule)


@dataclass(frozen=True)
class FocusInput:
    item_type: RecordKind
    item_id: str
    display_name: str
    assessment: OperationalAssessment
    sort_key: SortKey
    findings: list[Finding] = field(default_factory=list[Finding])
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
    lines: list[str] | None = None,
) -> FocusSuggestion:
    return FocusSuggestion(
        rule=rule,
        facts=facts,
        findings=findings or [],
        lines=lines or [],
    )


def _line_fact(
    i: EvaluatedInstallation, chart_names: Mapping[str, str], newest: str = "newest line"
) -> str:
    """Cites the chart itself or the chart a component comes with (D-44 points 6, 7); the
    Support hover (D-60) says "newest 4.5": users read versions, not lines."""
    a = i.release_line_activity
    assert a is not None
    if i.kind == "chart":
        subject = f"{i.product_display_name} chart {i.recorded_version}"
    elif chart := chart_names.get(i.owner_chart_installation_id or ""):
        subject = f"{i.product_display_name} {i.recorded_version} (from chart {chart})"
    else:
        subject = f"{i.product_display_name} {i.recorded_version}"
    return f"{subject}: no {a.line} release in {a.months_since} months, {newest} {a.newest_line}"


def line_sentence(i: EvaluatedInstallation, chart_names: Mapping[str, str]) -> str:
    """A Likely unsupported version's Support hover sentence (D-60), as a row's lines read."""
    return _line_fact(i, chart_names, "newest")


def _line_facts(x: FocusInput) -> tuple[FocusFact, list[str]]:
    """The release line fact (record pages) and one Support hover sentence per line (D-60)."""
    fact = _fact(
        FocusFactCode.RELEASE_LINE, "; ".join(_line_fact(i, x.chart_names) for i in x.quiet_lines)
    )
    return fact, [_line_fact(i, x.chart_names, "newest") for i in x.quiet_lines]


def chart_names(installations: Iterable[EvaluatedInstallation]) -> dict[str, str]:
    return {
        i.installation_id: f"{i.product_display_name} {i.recorded_version}"
        for i in installations
        if i.kind == "chart"
    }


def likely_unsupported(
    installations: Iterable[EvaluatedInstallation],
) -> list[EvaluatedInstallation]:
    """Installations on a Likely unsupported release line (D-36), once per ID; inside an
    image's base images once per product version, so stages sharing one count once (D-65)."""
    seen: set[tuple[str, ...]] = set()
    out: list[EvaluatedInstallation] = []
    for i in sorted(installations, key=lambda i: i.sort_key):
        a = i.release_line_activity
        key = (
            ("image", i.product_id, i.recorded_version or "")
            if i.image_installation_id
            else ("id", i.installation_id)
        )
        if a and a.tier == ReleaseLineTier.LIKELY_UNSUPPORTED and key not in seen:
            seen.add(key)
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
    out: list[FocusSuggestion] = []

    # 1. High+ criticality with a lifecycle finding.
    if high and x.findings:
        out.append(_suggestion(FocusRule.CRITICAL_LIFECYCLE, [crit], x.findings))

    # 1b. Support unknown, version likely unsupported (D-36, D-60): High+ only; below High
    #     it is Other upgrade work (D-58).
    if high and x.quiet_lines:
        fact, lines = _line_facts(x)
        out.append(_suggestion(FocusRule.LIKELY_UNSUPPORTED, [crit, fact], lines=lines))

    # 2. High+ criticality with thin observability (D-63: a single point of failure alone
    #    is no longer a rule; the Assessment tab shows it).
    if high and a.observability_coverage in THIN_OBSERVABILITY:
        obs = _fact(FocusFactCode.OBSERVABILITY_COVERAGE, label(a.observability_coverage))
        out.append(_suggestion(FocusRule.CRITICAL_OBSERVABILITY, [crit, obs]))

    # 3. Other upgrade work (D-56): below High, the record's own software is past its
    #    support end or EOL, ends within 6 months, or is on a Likely unsupported line. High+
    #    records with the same findings are under rules 1 and 1b.
    due = [f for f in x.findings if f.code in UPGRADE_FINDINGS]
    if not high and (due or x.quiet_lines):
        facts = [crit]
        lines: list[str] = []
        if not due:
            fact, lines = _line_facts(x)
            facts.append(fact)
        out.append(_suggestion(FocusRule.UPGRADE_WORK, facts, due, lines))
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
    """A record's place by its first suggestion: rule order, then High+ criticality,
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
            documentation_coverage=x.assessment.documentation_coverage,
            suggestions=s,
        )
        for x, s in scored
    ]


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
    """D-46 wording: "Prometheus 3.9.1: Support ended (2026-02-17) on PROM1 IAD"; inside an
    image (M52) it names the image: "Debian 11 in postgres:14.3-bullseye: Support ended …"."""
    version = f" {_shown_version(f.recorded_version)}" if f.recorded_version else ""
    image = f" in {f.image_reference}" if f.image_reference else ""
    text = f"{f.product_display_name}{version}{image}: {label(f.code)}"
    if f.support_end_date:
        text += f" ({f.support_end_date.isoformat()})"
    names = f.instance_names or f.instance_ids
    if names:
        text += f" on {', '.join(names)}"
    elif f.installation_count > 1:
        text += f" in {f.installation_count} installations"
    return text


def upgrade_target(f: Finding) -> str:
    """D-54: what to upgrade to, for Where to focus's Support hover ("upgrade to 15.20").
    Inside an image (M52, D-72) the target is the image: "postgres 14.18-bullseye brings
    14.18", never the product on its own."""
    if f.image_reference is not None:
        return f.image_target or "tags not checked"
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


def likely(lines: Sequence[str]) -> FocusLikely | None:
    """Support's last count (D-60): "1 likely unsupported version", each named in the hover."""
    if not lines:
        return None
    n = len(lines)
    return FocusLikely(
        count=n,
        text=f"{n} likely unsupported version{'' if n == 1 else 's'}",
        versions=list(lines),
    )


# The narrow Assessment cell's words (D-60, D-63): "Basic obs., Basic docs".
OBSERVABILITY_WORDS: dict[str, str] = {
    label(ObservabilityCoverage.NONE): "No obs.",
    label(ObservabilityCoverage.BASIC): "Basic obs.",
}
DOCUMENTATION_WORDS: dict[DocumentationCoverage, str] = {
    DocumentationCoverage.NOT_ASSESSED: "Docs not assessed",
    DocumentationCoverage.NONE: "No docs",
    DocumentationCoverage.BASIC: "Basic docs",
    DocumentationCoverage.OPERATIONAL: "Operational docs",
    DocumentationCoverage.COMPLETE_AND_CURRENT: "Complete docs",
}


def _cited(item: FocusItem, code: FocusFactCode) -> str | None:
    """A fact's value only when a rule cites it (D-60, D-18)."""
    return next((f.value for s in item.suggestions for f in s.facts if f.code == code), None)


def _oldest(oldest: date | None, on: date) -> tuple[date | None, int | None, bool]:
    """The oldest support end, its full months past or until, and whether it is past."""
    if oldest is None:
        return (None, None, False)
    return (oldest, months_between(min(oldest, on), max(oldest, on)), oldest < on)


def row(item: FocusItem, on: date) -> FocusRow:
    """One record on view, read across (D-60, D-63): Support (the rules' findings counted by
    kind, then the Likely unsupported versions cited), Documentation (always), Observability
    when a rule cites it, and the oldest support end."""
    findings = [f for s in item.suggestions for f in s.findings]
    lines = list(dict.fromkeys(v for s in item.suggestions for v in s.lines))
    found = chips(findings)
    ends = [c.support_end_date for c in found if c.support_end_date]
    oldest, months, past = _oldest(min(ends) if ends else None, on)
    obs = _cited(item, FocusFactCode.OBSERVABILITY_COVERAGE)
    docs = item.documentation_coverage
    short = [w for w in (OBSERVABILITY_WORDS.get(obs or ""), DOCUMENTATION_WORDS[docs]) if w]
    return FocusRow(
        item_type=item.item_type,
        item_id=item.item_id,
        display_name=item.display_name,
        business_criticality=item.business_criticality,
        rule=item.suggestions[0].rule,
        chips=found,
        oldest_end_date=oldest,
        oldest_months=months,
        oldest_past=past,
        why=why(findings),
        likely_unsupported=likely(lines),
        documentation=label(docs),
        documentation_thin=docs in THIN_DOCUMENTATION,
        observability=obs,
        assessment_short=", ".join(short),
    )


# --- Search (D-61) ---


def _line_subject(sentence: str) -> str:
    """A Likely unsupported sentence's version ("IRRd 4.2.1"), without its reason."""
    return sentence.split(": ", 1)[0]


def search_text(item: FocusItem) -> list[str]:
    """What the search reads (D-61): the record's name and the software behind its row: the
    findings' product names and versions (as the chips name them) and the Likely
    unsupported versions."""
    findings = [f for s in item.suggestions for f in s.findings]
    return [
        item.display_name,
        *(f.product_display_name for f in findings),
        *(chip_label(f) for f in findings),
        *(_line_subject(v) for s in item.suggestions for v in s.lines),
    ]


def matches(item: FocusItem, q: str) -> bool:
    """Case-insensitive; a blank search matches every record."""
    needle = q.strip().casefold()
    return not needle or any(needle in t.casefold() for t in search_text(item))


# --- Folding identical platform rows (D-57) ---

FoldKey = tuple[
    FocusRule,
    BusinessCriticality,
    tuple[tuple[str, str], ...],
    tuple[str, ...],
    DocumentationCoverage,
    str | None,
]


def fold_key(item: FocusItem) -> FoldKey:
    """What must match for platforms to share a row (D-57, D-60): the first rule on view,
    criticality and every column's values: the versions behind the Support counts (as the
    chips name them, each with its finding kind), the Likely unsupported versions,
    Documentation and Observability (D-63)."""
    findings = [f for s in item.suggestions for f in s.findings]
    return (
        item.suggestions[0].rule,
        item.business_criticality,
        tuple(sorted((f.code.value, chip_label(f)) for f in findings)),
        tuple(sorted({v for s in item.suggestions for v in s.lines})),
        item.documentation_coverage,
        _cited(item, FocusFactCode.OBSERVABILITY_COVERAGE),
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


def rows(
    items: Iterable[FocusItem], on: date, also: Mapping[str, Hashable] | None = None
) -> list[FocusRow]:
    """Every record on view as a row, in order; platforms with the same fold key share one
    row at the first one's place (D-57). Services never fold. `also` adds a platform's
    other column values to its key (D-91 §4: its CVE counts), so only alike ones fold."""
    folds: list[list[FocusRow]] = []
    at: dict[tuple[str, FoldKey, Hashable], int] = {}
    for item in items:
        r = row(item, on)
        if item.item_type != "service":
            key = (item.item_type, fold_key(item), (also or {}).get(item.item_id))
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
    platforms: Iterable[EvaluatedPlatform], attention: Iterable[AttentionItem]
) -> list[FocusInput]:
    """Uses only the platform's own installations (never its services')."""
    findings = _findings(attention)
    return [
        FocusInput(
            item_type="platform",
            item_id=p.platform_id,
            display_name=p.display_name,
            assessment=p.assessment,
            sort_key=p.sort_key,
            findings=findings.get(p.platform_id, []),
            quiet_lines=likely_unsupported(p.installations),
            chart_names=chart_names(p.installations),
        )
        for p in platforms
    ]


def service_inputs(
    services: Iterable[EvaluatedService], attention: Iterable[AttentionItem]
) -> list[FocusInput]:
    """Findings are the report's (shared-profile findings once)."""
    findings = _findings(attention)
    return [
        FocusInput(
            item_type="service",
            item_id=s.service_id,
            display_name=s.display_name,
            assessment=s.assessment,
            sort_key=s.sort_key,
            findings=findings.get(s.service_id, []),
            quiet_lines=likely_unsupported(i for inst in s.instances for i in inst.installations),
            chart_names=chart_names(i for inst in s.instances for i in inst.installations),
        )
        for s in services
    ]


def platform_focus(
    platforms: Iterable[EvaluatedPlatform], attention: Iterable[AttentionItem]
) -> list[FocusItem]:
    return focus(platform_inputs(platforms, attention))


def service_focus(
    services: Iterable[EvaluatedService], attention: Iterable[AttentionItem]
) -> list[FocusItem]:
    return focus(service_inputs(services, attention))
