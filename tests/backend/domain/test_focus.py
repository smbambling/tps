from datetime import date

import pytest
from report_fixtures import inst, lifecycle, platform, service, snap, ticket

from tps.domain import focus, priorities, report
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.common import FocusFactCode as F
from tps.schemas.common import FocusRule as R
from tps.schemas.evidence import JiraWorkSummary
from tps.schemas.inventory import OperationalAssessment
from tps.schemas.report import Finding

KEY = (0, 0, date(9999, 12, 31), 1, "x")

FINDING = Finding(
    code="support_ended",
    installation_id="os",
    product_id="rhel",
    product_display_name="RHEL",
    recorded_version="7.9",
    lifecycle_status="eol",
    support_ends_band="red",
    support_end_date=date(2024, 6, 30),
    support_end_rule="vendor",
)

FULL = {
    "observability_coverage": "operational",
    "documentation_coverage": "operational",
    "staff_proficiency": "proficient",
    "single_point_of_failure": "no",
}


def work(tickets=0, unplanned=0, people=("a", "b")) -> JiraWorkSummary:
    return JiraWorkSummary(
        boundary_type="service",
        boundary_id="s",
        ticket_count=tickets,
        feature_count=tickets - unplanned,
        maintenance_count=0,
        unplanned_count=unplanned,
        unspecified_count=0,
        participants=list(people),
    )


def fx(findings=(), w=None, **assessment) -> focus.FocusInput:
    return focus.FocusInput(
        item_type="service",
        item_id="s",
        display_name="S",
        assessment=OperationalAssessment(**assessment),
        sort_key=KEY,
        findings=list(findings),
        work=w,
    )


def fired(x: focus.FocusInput) -> dict[R, dict[F, str]]:
    return {s.rule: {f.code: f.value for f in s.facts} for s in focus.suggestions(x)}


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        # 1. critical_lifecycle
        (fx([FINDING], business_criticality="critical", **FULL), {R.CRITICAL_LIFECYCLE}),
        (fx([FINDING], business_criticality="high", **FULL), {R.CRITICAL_LIFECYCLE}),
        # Below High the same finding is Other upgrade work (D-56).
        (fx([FINDING], business_criticality="moderate", **FULL), {R.UPGRADE_WORK}),
        (fx([], business_criticality="critical", **FULL), set()),
        # 2. critical_resilience
        (
            fx(business_criticality="high", **{**FULL, "single_point_of_failure": "yes"}),
            {R.CRITICAL_RESILIENCE},
        ),
        (
            fx(business_criticality="high", **{**FULL, "observability_coverage": "basic"}),
            {R.CRITICAL_RESILIENCE},
        ),
        (
            fx(business_criticality="high", **{**FULL, "observability_coverage": "none"}),
            {R.CRITICAL_RESILIENCE},
        ),
        (
            fx(business_criticality="low", **{**FULL, "single_point_of_failure": "yes"}),
            set(),
        ),
        # 3. jira_strain: boundaries at 4 vs 5 tickets and 49% vs 50% unplanned
        (fx(w=work(5, 3), business_criticality="low", **FULL), {R.JIRA_STRAIN}),
        (fx(w=work(4, 4), business_criticality="low", **FULL), set()),
        (fx(w=work(10, 5), business_criticality="low", **FULL), {R.JIRA_STRAIN}),
        (fx(w=work(100, 49), business_criticality="low", **FULL), set()),
        (fx(w=work(5, 0, ["a"]), business_criticality="low", **FULL), {R.JIRA_STRAIN}),
        (fx(w=work(5, 0, []), business_criticality="low", **FULL), set()),
        (
            fx(
                w=work(5), business_criticality="low", **{**FULL, "documentation_coverage": "basic"}
            ),
            {R.JIRA_STRAIN},
        ),
        # Assessment incomplete is retired (D-58): Missing data owns assessment gaps.
        (fx([FINDING], **FULL), {R.UPGRADE_WORK}),
        (fx(w=work(5), **FULL), set()),
        (fx(), set()),
        (fx(business_criticality="critical"), set()),
        (fx(business_criticality="moderate"), set()),
    ],
)
def test_rule_triggers(case, expected):
    assert set(fired(case)) == expected


def test_other_upgrade_work_below_high_only_and_not_for_extended():
    """D-56: its findings are past end, EOL or ends soon (not Extended);
    a Likely unsupported line alone cites the line."""
    [s] = focus.suggestions(fx([FINDING], business_criticality="low", **FULL))
    assert (s.rule, s.findings) == (R.UPGRADE_WORK, [FINDING])
    assert {f.code for f in s.facts} == {F.BUSINESS_CRITICALITY}
    extended = FINDING.model_copy(update={"code": "extended", "support_ends_band": "green"})
    assert fired(fx([extended], business_criticality="low", **FULL)) == {}
    assert R.UPGRADE_WORK not in fired(fx([FINDING], business_criticality="high", **FULL))
    assert focus.RULE_ORDER[-1] == R.UPGRADE_WORK


def test_rule_order_without_assessment_incomplete():
    """D-58: five rules, every one on view."""
    assert focus.RULE_ORDER == [
        R.CRITICAL_LIFECYCLE,
        R.LIKELY_UNSUPPORTED,
        R.CRITICAL_RESILIENCE,
        R.JIRA_STRAIN,
        R.UPGRADE_WORK,
    ]


def test_not_assessed_never_counts_as_thin_or_yes():
    x = fx(w=work(5), business_criticality="critical")  # every other dimension Not assessed
    assert set(fired(x)) == set()


def test_facts_cite_only_what_triggered():
    x = fx(
        [FINDING],
        w=work(8, 4, ["a"]),
        business_criticality="critical",
        observability_coverage="basic",
        documentation_coverage="none",
        single_point_of_failure="no",
    )
    got = fired(x)
    assert list(got) == [
        R.CRITICAL_LIFECYCLE,
        R.CRITICAL_RESILIENCE,
        R.JIRA_STRAIN,
    ]
    assert got[R.CRITICAL_LIFECYCLE] == {F.BUSINESS_CRITICALITY: "Critical"}
    assert got[R.CRITICAL_RESILIENCE] == {
        F.BUSINESS_CRITICALITY: "Critical",
        F.OBSERVABILITY_COVERAGE: "Basic (up/down)",
    }
    assert got[R.JIRA_STRAIN] == {
        F.TICKETS: "8",
        F.UNPLANNED: "4 of 8 (50%)",
        F.PARTICIPANTS: "1",
        F.DOCUMENTATION_COVERAGE: "None",
    }
    s = focus.suggestions(x)
    assert s[0].findings == [FINDING]


def test_criticality_not_assessed_with_findings_and_tickets_is_upgrade_work_only():
    """D-58: no assessment rule; the record's findings are Other upgrade work."""
    assert list(fired(fx([FINDING], w=work(6)))) == [R.UPGRADE_WORK]


def test_order_by_rule_then_criticality_then_sort_key():
    def item(iid, findings=(), key=KEY, **a):
        return focus.FocusInput(
            item_type="service",
            item_id=iid,
            display_name=iid,
            assessment=OperationalAssessment(**{**FULL, **a}),
            sort_key=key,
            findings=list(findings),
        )

    later = (4, 0, date(9999, 12, 31), 1, "x")
    items = [
        item("upgrade", [FINDING]),
        item("resilience", business_criticality="critical", single_point_of_failure="yes"),
        item("high-life", [FINDING], business_criticality="high"),
        item("crit-life-late", [FINDING], key=later, business_criticality="critical"),
        item("crit-life", [FINDING], business_criticality="critical"),
        item("quiet", business_criticality="low"),
    ]
    assert [i.item_id for i in focus.focus(items)] == [
        "crit-life",
        "crit-life-late",
        "high-life",
        "resilience",
        "upgrade",
    ]


EV = EvidenceIndex(
    lifecycle={
        "rhel": [lifecycle("rhel", "7", date(2024, 6, 30))],
        "postgresql": [lifecycle("postgresql", "10", date(2022, 11, 10))],
    }
)
CRIT = {"business_criticality": "critical", **FULL}


def views():
    s = snap(
        [
            platform(
                "old-vm",
                [inst("os", "rhel", "7.9", is_os_layer=True)],
                jira="old-vm",
                assessment=CRIT,
            ),
            platform(
                "net-vm", team_id="net", assessment={**CRIT, "single_point_of_failure": "yes"}
            ),
        ],
        [
            service(
                "irrd",
                {"shared": [inst("db", "postgresql", "10.4")]},
                [("irrd-sea", "old-vm", "shared"), ("irrd-ams", "old-vm", "shared")],
                jira="irrd",
                assessment=CRIT,
            )
        ],
        evidence=EV,
        tickets=[ticket(f"OPS-{n}", ["irrd"], "unplanned", "ann") for n in range(5)],
    )
    return s


def _items(s, *, team_id=None, kind=None):
    return [
        i for i in report.focus_items(s, team_id=team_id) if kind is None or i.item_type == kind
    ]


def test_services_view_counts_shared_profile_finding_once_and_uses_service_jira():
    [item] = _items(views(), kind="service")
    assert item.item_id == "irrd"
    rules = {s.rule: s for s in item.suggestions}
    assert set(rules) == {R.CRITICAL_LIFECYCLE, R.JIRA_STRAIN}
    [f] = rules[R.CRITICAL_LIFECYCLE].findings
    assert f.instance_ids == ["irrd-sea", "irrd-ams"]
    facts = {x.code: x.value for x in rules[R.JIRA_STRAIN].facts}
    assert facts == {F.TICKETS: "5", F.UNPLANNED: "5 of 5 (100%)", F.PARTICIPANTS: "1"}


def test_platforms_view_uses_own_facts_and_team_filter():
    s = views()
    assert [(i.item_id, [x.rule for x in i.suggestions]) for i in _items(s, kind="platform")] == [
        ("old-vm", [R.CRITICAL_LIFECYCLE]),  # never inherits the service's Jira or findings
        ("net-vm", [R.CRITICAL_RESILIENCE]),
    ]
    assert [i.item_id for i in _items(s, team_id="net", kind="platform")] == ["net-vm"]


def test_every_rule_on_view_resilience_and_jira_included():
    """D-58: no "Show other rules"; resilience and Jira rows and tags are on view."""
    [d] = _items(views(), kind="service")
    assert [x.rule for x in d.suggestions] == [R.CRITICAL_LIFECYCLE, R.JIRA_STRAIN]
    h = expanded(views(), team_id=None)
    assert h.focus_count == 3  # old-vm, irrd and net-vm (resilience)
    assert report.home_focus_count(views(), team_id=None) == 3
    rows = [r for g in h.focus_groups for r in g.rows]
    assert [(r.item_id, r.rule, [t.rule for t in r.tags]) for r in rows] == [
        ("old-vm", R.CRITICAL_LIFECYCLE, []),
        ("irrd", R.CRITICAL_LIFECYCLE, [R.JIRA_STRAIN]),
        ("net-vm", R.CRITICAL_RESILIENCE, []),
    ]


def _many(n: int, team_id: str, start: int = 0):
    return [
        platform(
            f"{team_id}-vm{k:02}",
            # A version each, so no two fold into one row (D-57).
            [inst("os", "rhel", f"7.{start + k}", is_os_layer=True)],
            team_id=team_id,
            assessment=CRIT,
        )
        for k in range(n)
    ]


@pytest.mark.parametrize(("team_id", "total"), [(None, 15), ("net", 2), ("ops", 13)])
def test_home_shows_the_first_ten_focus_records_and_pages_the_rest(team_id, total):
    """D-51: the first 10 records, with the total; focus_page reaches the rest."""
    s = snap(
        [*_many(12, "ops"), *_many(2, "net", start=20)],
        [
            service(
                "irrd",
                {"shared": [inst("db", "postgresql", "10.4")]},
                [("irrd-sea", "ops-vm00", "shared")],
                assessment=CRIT,
            )
        ],
        evidence=EV,
    )
    first = expanded(s, team_id=team_id)
    assert first.focus_page.page_size == priorities.FOCUS_PAGE_SIZE == 10
    assert first.focus_page.total == total
    assert sum(len(g.rows) for g in first.focus_groups) == min(10, total)
    pages = -(-total // 10)
    seen = [
        r.item_id
        for n in range(1, pages + 1)
        for g in expanded(s, team_id=team_id, focus_page=n).focus_groups
        for r in g.rows
    ]
    assert len(seen) == len(set(seen)) == total
    assert expanded(s, team_id=team_id, focus_page=99).focus_page.page == pages


def expanded(s, **kw):
    """Priorities' Where to focus with "Show all" on: every record, paged at 10 (D-53)."""
    return priorities.priorities_view(s, focus_expanded=True, **kw)
