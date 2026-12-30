"""Missing data (D-48): what the report lacks, computed in domain/gaps.py."""

from report_fixtures import inst, platform, service, snap
from test_report_views import EV, fixture

from tps.domain import gaps, home

CRIT = {"business_criticality": "critical"}
FULL = {
    "business_criticality": "high",
    "observability_coverage": "operational",
    "documentation_coverage": "operational",
    "staff_proficiency": "proficient",
    "single_point_of_failure": "no",
}


def test_installations_with_no_support_date_match_the_overview_summary_line():
    s = fixture()
    view = gaps.missing_data_view(s)
    summary = home.home_view(s, team_id=None).summary
    d = view.support_dates
    assert d.installation_total == summary.installation_count == 7
    assert (
        d.installation_count
        == summary.installation_count - summary.dated_installation_count
    )
    [v] = d.versions
    assert (v.product_display_name, v.version, v.installation_count, v.has_source) == (
        "nginx",
        "1.20",
        1,
        True,
    )
    assert [(r.kind, r.record_id) for r in v.records] == [("service", "irrd")]
    assert (d.count, d.total) == (1, 1)


def test_a_shared_software_set_counts_once_and_versions_group_across_records():
    s = snap(
        [
            platform("a-vm", [inst("os", "k3s", "1.30.2", is_os_layer=True)]),
            platform("b-vm", [inst("os", "k3s", "v1.30.5", is_os_layer=True)]),
        ],
        [
            service(
                "irrd",
                {"shared": [inst("db", "postgresql", "16.1")]},
                [("irrd-a", "a-vm", "shared"), ("irrd-b", "b-vm", "shared")],
            )
        ],
        evidence=EV,
    )
    d = gaps.missing_data_view(s).support_dates
    assert [
        (v.product_display_name, v.version, v.installation_count) for v in d.versions
    ] == [
        ("K3s", "1.30", 2),
        ("PostgreSQL", "16.1", 1),  # two instances, one shared set
    ]
    assert [r.record_id for r in d.versions[0].records] == ["a-vm", "b-vm"]
    assert d.versions[0].has_source is False
    assert (d.installation_count, d.installation_total) == (3, 3)


def test_assessment_and_jira_gaps():
    s = snap(
        [
            platform("crit-vm", jira="crit-vm", assessment=CRIT),
            platform("full-vm", jira="full-vm", assessment=FULL),
            platform("none-vm", jira="  "),
        ],
        [service("irrd", {"p": []}, [("irrd-a", "full-vm", "p")], assessment=FULL)],
    )
    view = gaps.missing_data_view(s)
    [unknown] = view.criticality.records
    assert (unknown.record_id, unknown.business_criticality) == (
        "none-vm",
        "not_assessed",
    )
    # The heading names criticality; the row lists what else is Not assessed.
    assert unknown.not_assessed == [
        "Observability",
        "Documentation",
        "Staff proficiency",
        "Single point of failure",
    ]
    [other] = view.other_dimensions.records
    assert (other.record_id, other.business_criticality) == ("crit-vm", "critical")
    assert "Business criticality" not in other.not_assessed
    assert [(r.kind, r.record_id) for r in view.jira_component.records] == [
        ("platform", "none-vm"),
        ("service", "irrd"),
    ]
    assert (view.jira_component.count, view.jira_component.total) == (2, 2)


def test_search_narrows_every_group_and_keeps_the_totals():
    s = snap(
        [platform("old-vm", [inst("os", "rhel", "6.1", is_os_layer=True)])],
        [
            service(
                "irrd",
                {"p": [inst("db", "postgresql", "16.1")]},
                [("irrd-a", "old-vm", "p")],
            )
        ],
    )
    view = gaps.missing_data_view(s, q=" irrd ")
    assert view.q == "irrd"
    assert [v.product_id for v in view.support_dates.versions] == ["postgresql"]
    assert (view.support_dates.count, view.support_dates.total) == (1, 2)
    assert view.support_dates.installation_count == 1
    assert view.support_dates.installation_total == 2
    assert [r.record_id for r in view.criticality.records] == ["irrd"]
    assert (view.criticality.count, view.criticality.total) == (1, 2)
    # Where it runs matches too: PostgreSQL runs on IRRD.
    assert gaps.missing_data_view(s, q="IRRD").support_dates.count == 1
    assert gaps.missing_data_view(s, q="zzz").jira_component.records == []


def test_services_with_customer_facing_not_assessed():
    """D-53: services only (platforms have no such field); No counts as answered."""
    s = snap(
        [platform("vm")],
        [
            service("irrd", {"p": []}, [("irrd-a", "vm", "p")]),
            service("dns", {"q": []}, [("dns-a", "vm", "q")], customer_facing="no"),
            service("www", {"r": []}, [("www-a", "vm", "r")], customer_facing="yes"),
        ],
    )
    view = gaps.missing_data_view(s)
    assert [r.record_id for r in view.customer_facing.records] == ["irrd"]
    assert view.customer_facing.records[0].kind == "service"
    assert (view.customer_facing.count, view.customer_facing.total) == (1, 1)
    found = gaps.missing_data_view(s, q="zzz").customer_facing
    assert (found.count, found.total) == (0, 1)
    # Priorities' data gaps line leaves it out: no Priorities panel uses the field.
    assert "customer_facing" not in gaps.gap_counts(s, team_id=None).model_dump()


def test_nothing_missing():
    view = gaps.missing_data_view(snap())
    assert view.support_dates.versions == view.criticality.records == []
    assert view.other_dimensions.total == view.jira_component.total == 0
    assert view.customer_facing.total == 0


def test_gap_counts_match_the_page_and_narrow_by_team():
    """Priorities' data gaps line (D-53): Missing data's group totals for one team."""
    s = snap(
        [
            platform(
                "ops-vm", [inst("os", "rhel", "6.1", is_os_layer=True)], jira="ops-vm"
            ),
            platform(
                "net-vm", [inst("os", "k3s", "1.30.2", is_os_layer=True)], team_id="net"
            ),
        ],
        [
            service(
                "irrd",
                {"p": [inst("db", "postgresql", "16.1")]},
                [("irrd-a", "ops-vm", "p")],
                assessment=CRIT,
            )
        ],
    )
    view = gaps.missing_data_view(s)
    every = gaps.gap_counts(s, team_id=None)
    assert (
        (every.support_dates, every.criticality, every.other_dimensions)
        == (
            view.support_dates.total,
            view.criticality.total,
            view.other_dimensions.total,
        )
        == (3, 2, 1)
    )
    assert every.jira_component == view.jira_component.total == 2
    assert every.total == 8
    net = gaps.gap_counts(s, team_id="net")
    assert (
        net.support_dates,
        net.criticality,
        net.other_dimensions,
        net.jira_component,
    ) == (
        1,
        1,
        0,
        1,
    )
    assert net.total == 3
    assert gaps.gap_counts(s, team_id="nobody").total == 0
