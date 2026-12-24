from datetime import date

import pytest
from report_fixtures import inst, lifecycle, platform, service, snap, ticket

from tps.domain import focus, report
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
        (fx([FINDING], business_criticality="moderate", **FULL), set()),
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
        # 4. assessment_gap
        (fx([FINDING], **FULL), {R.ASSESSMENT_GAP}),
        (fx(w=work(5), **FULL), {R.ASSESSMENT_GAP}),
        (fx(w=work(4), **FULL), set()),
        (fx(), set()),
        (fx(business_criticality="critical"), {R.ASSESSMENT_GAP}),
        (fx(business_criticality="moderate"), set()),
    ],
)
def test_rule_triggers(case, expected):
    assert set(fired(case)) == expected


def test_not_assessed_never_counts_as_thin_or_yes():
    x = fx(w=work(5), business_criticality="critical")  # every other dimension Not assessed
    assert set(fired(x)) == {R.ASSESSMENT_GAP}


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
        R.ASSESSMENT_GAP,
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
    assert got[R.ASSESSMENT_GAP] == {
        F.BUSINESS_CRITICALITY: "Critical",
        F.NOT_ASSESSED: "Staff proficiency",
    }
    s = focus.suggestions(x)
    assert s[0].findings == [FINDING]
    assert [x.default_visible for x in s] == [True, False, False, False]


def test_gap_lists_every_missing_dimension_and_trigger():
    got = fired(fx([FINDING], w=work(6)))
    assert got[R.ASSESSMENT_GAP] == {
        F.NEEDS_ATTENTION: "1",
        F.TICKETS: "6",
        F.NOT_ASSESSED: (
            "Business criticality, Observability, Documentation, "
            "Staff proficiency, Single point of failure"
        ),
    }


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
        item("gap", [FINDING]),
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
        "gap",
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


def test_services_view_counts_shared_profile_finding_once_and_uses_service_jira():
    v = report.services_view(views(), team_id=None, page=1, page_size=50)
    [item] = v.where_to_focus
    assert item.item_id == "irrd"
    rules = {s.rule: s for s in item.suggestions}
    assert set(rules) == {R.CRITICAL_LIFECYCLE, R.JIRA_STRAIN}
    [f] = rules[R.CRITICAL_LIFECYCLE].findings
    assert f.instance_ids == ["irrd-sea", "irrd-ams"]
    facts = {x.code: x.value for x in rules[R.JIRA_STRAIN].facts}
    assert facts == {F.TICKETS: "5", F.UNPLANNED: "5 of 5 (100%)", F.PARTICIPANTS: "1"}


def test_platforms_view_uses_own_facts_and_team_filter():
    s = views()
    v = report.platforms_view(s, team_id=None, page=1, page_size=50)
    assert [(i.item_id, [x.rule for x in i.suggestions]) for i in v.where_to_focus] == [
        ("old-vm", [R.CRITICAL_LIFECYCLE]),  # never inherits the service's Jira or findings
        ("net-vm", [R.CRITICAL_RESILIENCE]),
    ]
    v = report.platforms_view(s, team_id="net", page=1, page_size=50)
    assert [i.item_id for i in v.where_to_focus] == ["net-vm"]
