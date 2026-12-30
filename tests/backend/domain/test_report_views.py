from datetime import date

import pytest
from report_fixtures import inst, lifecycle, platform, service, snap, ticket

from tps.domain import priorities, report
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.common import BusinessCriticality, SummaryStatus, WorkFilter

EV = EvidenceIndex(
    lifecycle={
        "rhel": [
            lifecycle("rhel", "7", date(2024, 6, 30)),
            lifecycle("rhel", "8", date(2026, 9, 30)),
            lifecycle("rhel", "9", date(2032, 5, 31), phase="maintenance"),
        ],
        "postgresql": [
            lifecycle("postgresql", "10", date(2022, 11, 10)),
            lifecycle("postgresql", "15", date(2027, 11, 11)),
        ],
        "nginx": [lifecycle("nginx", "1.20", phase="eol")],
        "openjdk": [lifecycle("openjdk", "11", date(2032, 1, 1), phase="extended")],
    }
)


def fixture():
    return snap(
        [
            platform(
                "old-vm", [inst("os", "rhel", "7.9", is_os_layer=True)], jira="old-vm"
            ),
            platform(
                "soon-vm", [inst("os", "rhel", "8.10", is_os_layer=True)], team_id="net"
            ),
            platform("ok-vm", [inst("os", "rhel", "9.4", is_os_layer=True)]),
        ],
        [
            service(
                "irrd",
                {
                    "shared": [
                        inst(
                            "db",
                            "postgresql",
                            "10.4",
                            runtime_dependencies=[
                                {
                                    "dependency_id": "jre",
                                    "product_id": "openjdk",
                                    "recorded_version": "11",
                                }
                            ],
                        )
                    ],
                    "iad": [
                        inst("db", "postgresql", "15.2"),
                        inst("web", "nginx", "1.20.1"),
                    ],
                },
                [
                    ("irrd-sea", "old-vm", "shared"),
                    ("irrd-ams", "ok-vm", "shared"),
                    ("irrd-iad", "ok-vm", "iad"),
                ],
                jira="irrd",
            )
        ],
        evidence=EV,
    )


def test_finding_severity_and_currency_not_a_finding():
    s = fixture()
    items = report.platform_attention(s.platforms)
    assert [(a.item_id, [f.code for f in a.findings]) for a in items] == [
        ("old-vm", ["support_ended"]),
        ("soon-vm", ["support_ends_soon"]),
    ]


def test_service_shared_profile_finding_listed_once_with_instances():
    (item,) = report.service_attention(fixture().services)
    got = [
        (f.code, f.product_id, f.recorded_version, f.instance_ids)
        for f in item.findings
    ]
    assert got == [
        ("support_ended", "postgresql", "10.4", ["irrd-sea", "irrd-ams"]),
        ("eol", "nginx", "1.20.1", ["irrd-iad"]),
        ("extended", "openjdk", "11", ["irrd-sea", "irrd-ams"]),
    ]


def test_software_rows_most_at_risk_and_per_version_findings():
    s = fixture()
    rows = {r.product_id: r for r in report.software_rows(s, team_id=None)}
    pg = rows["postgresql"]
    assert pg.installation_count == 3 and pg.most_at_risk.recorded_version == "10.4"
    assert pg.has_source is False and rows["nginx"].has_source is True
    rhel = rows["rhel"]
    assert rhel.most_at_risk.recorded_version == "7.9"
    (pg_item,) = [a for a in report.software_attention([pg])]
    assert [(f.recorded_version, f.installation_count) for f in pg_item.findings] == [
        ("10.4", 2)
    ]


def test_team_filter_recomputes_most_at_risk_and_rollups():
    s = fixture()
    rows = {r.product_id: r for r in report.software_rows(s, team_id="net")}
    assert (
        set(rows) == {"rhel"} and rows["rhel"].most_at_risk.recorded_version == "8.10"
    )
    view = report.platforms_view(s, team_id="ops", page=1, page_size=50)
    assert [p.platform_id for p in view.rows] == ["old-vm", "ok-vm"]
    assert (view.platform_rollup.red_count, view.platform_rollup.green_count) == (1, 1)
    assert report.services_view(s, team_id="net", page=1, page_size=50).rows == []


def test_pagination_pages_rows():
    view = report.platforms_view(fixture(), team_id=None, page=2, page_size=1)
    # D-20: Maintenance (ok-vm) ranks above Supported-but-amber (soon-vm).
    assert view.page.total == 3 and [p.platform_id for p in view.rows] == ["ok-vm"]


def test_summary_cards_one_per_status_with_names_and_share():
    view = report.platforms_view(fixture(), team_id=None, page=1, page_size=50)
    cards = {c.status: c for c in view.summary}
    assert [c.status for c in view.summary] == ["red", "amber", "update", "gray"]
    assert (cards["red"].count, cards["red"].total, cards["red"].names) == (
        1,
        3,
        ["OLD-VM"],
    )
    assert cards["amber"].names == ["SOON-VM"] and cards["gray"].count == 0
    assert [(p.kind, p.count) for p in cards["red"].parts] == [("platform", 1)]


def test_summary_names_capped_with_more():
    recs = [report.StatusRecord("service", f"s{i}", "red", False) for i in range(5)]
    (red, *_rest) = report.summary_cards(recs)
    assert red.names == ["s0", "s1", "s2"] and red.more == 2


def test_status_filter_narrows_rows_not_cards():
    s = fixture()
    view = report.platforms_view(
        s, team_id=None, page=1, page_size=50, status=SummaryStatus.AMBER
    )
    assert [p.platform_id for p in view.rows] == ["soon-vm"] and view.page.total == 1
    assert view.status == "amber" and view.summary[0].count == 1
    sw = report.software_view(
        s, team_id=None, page=1, page_size=50, status=SummaryStatus.RED
    )
    assert {r.product_id for r in sw.rows} == {"rhel", "postgresql"}


def test_supported_and_criticality_filters_open_risk_by_criticality_cells():
    """D-53: Summary's Risk by criticality links to a list at a criticality and band;
    Supported is a filter with no card."""
    s = fixture().model_copy(deep=True)
    s.platforms[0].assessment.business_criticality = BusinessCriticality.HIGH  # old-vm
    view = report.platforms_view(
        s,
        team_id=None,
        page=1,
        page_size=50,
        status=SummaryStatus.GREEN,
        criticality=BusinessCriticality.NOT_ASSESSED,
    )
    assert [p.platform_id for p in view.rows] == ["ok-vm"]
    assert view.criticality == "not_assessed" and len(view.summary) == 4
    high = report.platforms_view(
        s, team_id=None, page=1, page_size=50, criticality=BusinessCriticality.HIGH
    )
    assert [p.platform_id for p in high.rows] == ["old-vm"]
    svc = report.services_view(
        s, team_id=None, page=1, page_size=50, criticality=BusinessCriticality.HIGH
    )
    assert svc.rows == []


@pytest.mark.parametrize("team_id", [None, "ops", "net"])
def test_overview_focus_count_matches_home(team_id):
    """D-46: each tab's way-back line counts Home's default suggestions for the team."""
    s = fixture()
    h = priorities.priorities_view(s, team_id=team_id)
    for view in (
        report.platforms_view(s, team_id=team_id, page=1, page_size=1),
        report.services_view(s, team_id=team_id, page=1, page_size=1),
        report.software_view(s, team_id=team_id, page=1, page_size=1),
    ):
        assert view.focus_count == h.focus_count
        assert "needs_attention_count" not in type(view).model_fields


def test_services_view_software_counts_each_product_once_at_its_worst():
    """D-45: the Software column moved from the Service matrix to Overview Services."""
    v = report.services_view(fixture(), team_id=None, page=1, page_size=50)
    counts = v.software_counts["irrd"]
    (svc,) = v.rows
    sea = next(i for i in svc.instances if i.instance_id == "irrd-sea")
    r = counts.instances["irrd-sea"]
    products = {i.product_id for i in sea.installations}
    assert r.red_count + r.amber_count + r.green_count + r.gray_count == len(products)
    # The service counts each product once across its instances (postgresql 10.4 is the worst).
    every = {i.product_id for inst in svc.instances for i in inst.installations}
    c = counts.service
    assert c.red_count + c.amber_count + c.green_count + c.gray_count == len(every)
    assert set(counts.instances) == {i.instance_id for i in svc.instances}


def test_record_statuses_are_the_records_own_risk():
    snap_ = fixture()
    st = report.record_statuses(snap_)
    for p in snap_.platforms:
        assert st.platforms[p.platform_id].support_ends_band == p.support_ends_band
    for s in snap_.services:
        assert st.services[s.service_id].lifecycle_status == s.lifecycle_status


def _work_snap():
    return snap(
        [platform("sea", jira="sea-vm"), platform("iad", jira="iad-vm")],
        [
            service("irrd", {"p": []}, [("irrd-sea", "sea", "p")], jira="irrd"),
            service(
                "dns", {"p": []}, [("dns-iad", "iad", "p")], jira="dns", team_id="net"
            ),
        ],
        tickets=[
            ticket("OPS-1", ["irrd", "sea-vm"], "maintenance", "ann"),
            ticket("OPS-2", ["irrd"], "maintenance", "bob", ["ann"]),
            ticket("OPS-3", ["irrd"], "unplanned", "bob"),
            ticket("OPS-4", ["irrd"], "feature", "cy"),
            ticket("OPS-5", ["dns"], "feature", "dee"),
        ],
    )


def test_completed_work_mix_sort_and_participants():
    v = report.completed_work(_work_snap())
    assert [r.record_id for r in v.rows] == ["irrd", "dns", "sea", "iad"]
    irrd = v.rows[0]
    assert irrd.ticket_count == 4 and irrd.shared_ticket_count == 3
    assert {m.work_type: m.percent for m in irrd.work_mix} == {
        "feature": 25,
        "maintenance": 50,
        "unplanned": 25,
        "unspecified": 0,
    }
    assert irrd.participant_count == 3
    assert (
        irrd.instances[0].record_id == "irrd-sea"
        and irrd.instances[0].ticket_count == 1
    )
    fewest = report.completed_work(_work_snap(), sort="fewest_tickets")
    assert fewest.rows[0].record_id == "iad"
    by_name = report.completed_work(_work_snap(), sort="name")
    assert [r.display_name for r in by_name.rows] == ["DNS", "IAD", "IRRD", "SEA"]


def test_completed_work_search_by_staff_name_and_filters():
    v = report.completed_work(_work_snap(), q="DEE")
    assert [r.record_id for r in v.rows] == ["dns"]
    mu = report.completed_work(_work_snap(), work_type=WorkFilter.MAINTENANCE_UNPLANNED)
    irrd = next(r for r in mu.rows if r.record_id == "irrd")
    assert irrd.ticket_count == 3 and irrd.participants == ["ann", "bob"]
    assert not report.completed_work(
        _work_snap(), q="cy", work_type=WorkFilter.MAINTENANCE
    ).rows
    net = report.completed_work(_work_snap(), team_id="net")
    assert [r.record_id for r in net.rows] == ["dns"]


def test_search_narrows_rows_not_cards():
    s = fixture()
    pv = report.platforms_view(s, team_id=None, page=1, page_size=50, q="SOON")
    assert [p.platform_id for p in pv.rows] == ["soon-vm"] and pv.page.total == 1
    assert pv.summary[0].total == 3
    # By installed software, team, instance and host.
    assert (
        len(report.platforms_view(s, team_id=None, page=1, page_size=50, q="rhel").rows)
        == 3
    )
    for q in ("nginx", "irrd-ams", "ok-vm"):
        sv = report.services_view(s, team_id=None, page=1, page_size=50, q=q)
        assert [r.service_id for r in sv.rows] == ["irrd"], q
    assert (
        report.services_view(s, team_id=None, page=1, page_size=50, q="nope").rows == []
    )
    sw = report.software_view(s, team_id=None, page=1, page_size=50, q="irrd-iad")
    assert {r.product_id for r in sw.rows} == {"postgresql", "nginx"}
    blank = report.software_view(s, team_id=None, page=1, page_size=50, q="  ")
    assert (
        blank.page.total
        == report.software_view(s, team_id=None, page=1, page_size=50).page.total
    )
