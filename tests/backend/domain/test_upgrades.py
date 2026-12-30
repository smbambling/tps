"""Upgrades due (D-53, D-54, D-56): domain/upgrades.py, the list filters, and upgrade work
in Where to focus."""

from report_fixtures import PRODUCTS, inst, platform, product, release, service, snap
from test_release_line import IRRD
from test_report_views import EV

from tps.domain import priorities, report, upgrades
from tps.domain.evaluate import EvidenceIndex

CRIT = {"business_criticality": "critical"}
HIGH = {"business_criticality": "high"}
LOW = {"business_criticality": "low"}

EVD = EvidenceIndex(
    lifecycle=EV.lifecycle,
    releases={
        "postgresql": [
            release("postgresql", "15.20", source_url="https://gh/pg/15.20"),
            release("postgresql", "16.4"),
        ],
        "irrd": IRRD,
    },
)


def _snap():
    """On 2026-06-01. RHEL 7 ended 2024-06-30, RHEL 8 ends 2026-09-30, PostgreSQL 10
    ended 2022-11-10, nginx 1.20 is EOL with no date, PostgreSQL 15.2 has 15.20, IRRd's
    4.2 line is Likely unsupported; RHEL 9.4 needs nothing."""
    return snap(
        [
            platform(
                "old", [inst("os", "rhel", "7.9", is_os_layer=True)], assessment=CRIT
            ),
            platform(
                "old2", [inst("os", "rhel", "7.6", is_os_layer=True)], assessment=LOW
            ),
            platform(
                "old3",
                [inst("os", "rhel", "v7.9", is_os_layer=True)],
                team_id="net",
                assessment=LOW,
            ),
            platform("pg10", [inst("db", "postgresql", "10.4")]),
            platform("soon", [inst("os", "rhel", "8.10", is_os_layer=True)]),
            platform("web", [inst("w", "nginx", "1.20.1")]),
            platform("ok", [inst("os", "rhel", "9.4", is_os_layer=True)]),
        ],
        [
            service(
                "billing",
                {"p": [inst("db", "postgresql", "15.2")]},
                [("billing-1", "old", "p"), ("billing-2", "soon", "p")],
                assessment=HIGH,
            ),
            service(
                "irrd", {"q": [inst("irrd", "irrd", "4.2.7")]}, [("irrd-1", "ok", "q")]
            ),
        ],
        evidence=EVD,
        products=[*PRODUCTS, product("irrd", "IRRd", release_source="anitya:22896")],
    )


def _focus(v):
    return [(r.item_id, r.rule) for g in v.focus_groups for r in g.rows]


def test_where_to_focus_holds_upgrade_work_below_high_as_its_last_group():
    """D-56: High+ records with lifecycle risk first; below High, past end, ends soon and
    Likely unsupported are Other upgrade work; a newer release alone (billing) is not.
    No inheritance: billing's hosts and irrd's host count for themselves only."""
    v = priorities.priorities_view(_snap(), team_id=None, focus_expanded=True)
    # Past end by earliest end, then ends soon, then Likely unsupported (D-56).
    assert _focus(v) == [
        ("old", "critical_lifecycle"),
        ("pg10", "upgrade_work"),
        ("old2", "upgrade_work"),
        ("old3", "upgrade_work"),
        ("web", "upgrade_work"),  # EOL, no date: last of past end
        ("soon", "upgrade_work"),
        ("irrd", "upgrade_work"),  # a Likely unsupported line only
    ]
    irrd = next(r for g in v.focus_groups for r in g.rows if r.item_id == "irrd")
    assert irrd.chips == [] and irrd.likely_unsupported is not None
    assert irrd.likely_unsupported.text == "1 likely unsupported version"
    assert "4.2" in irrd.likely_unsupported.versions[0]
    # The list filter counts every record with upgrade work, whatever its rule.
    assert (v.upgrade_platform_count, v.upgrade_service_count) == (6, 1)


def test_where_to_focus_why_names_the_upgrade_targets():
    s = snap(
        [platform("db", [inst("db", "postgresql", "10.4")], assessment=CRIT)],
        [service("b", {"p": [inst("db", "postgresql", "15.2")]}, [("b-1", "db", "p")])],
        evidence=EVD,
    )
    [why] = priorities.priorities_view(s, team_id=None).focus_groups[0].rows[0].why
    assert why.versions == [
        "PostgreSQL 10.4: Support ended (2022-11-10), upgrade to 15.20"
    ]


def test_list_filter_on_platforms_and_services():
    s = _snap()
    due = upgrades.is_record_due
    v = report.platforms_view(s, team_id=None, page=1, page_size=50, due=due)
    assert v.upgrades and {p.platform_id for p in v.rows} == {
        "old",
        "old2",
        "old3",
        "pg10",
        "soon",
        "web",
    }
    v = report.services_view(s, team_id=None, page=1, page_size=50, due=due)
    # billing only has a newer release; its hosts' software never counts (D-54).
    assert v.upgrades and [x.service_id for x in v.rows] == ["irrd"]
    full = report.services_view(s, team_id=None, page=1, page_size=50)
    assert not full.upgrades and len(full.rows) == 2 and full.summary == v.summary
    team = report.platforms_view(s, team_id="net", page=1, page_size=50, due=due)
    assert [p.platform_id for p in team.rows] == ["old3"]


def test_software_page_filter_lists_the_same_installations():
    s = _snap()
    v = report.software_view(s, team_id=None, page=1, page_size=50, due=upgrades.is_due)
    assert v.upgrades
    by = {r.product_id: r for r in v.rows}
    assert set(by) == {"rhel", "postgresql", "nginx", "irrd"}
    # RHEL 9.4 on ok needs nothing: left out of the row; the row's worst is a due version.
    assert sorted(u.owner_id for u in by["rhel"].installations) == [
        "old",
        "old2",
        "old3",
        "soon",
    ]
    assert (
        by["rhel"].installation_count == 4
        and by["rhel"].most_at_risk.recorded_version != "9.4"
    )

    # Every band per version, the update band too (PostgreSQL 15.2 on billing).
    assert all(upgrades.is_due(u.installation) for r in v.rows for u in r.installations)
    assert [u.owner_id for u in by["postgresql"].installations] == [
        "pg10",
        "billing-1",
        "billing-2",
    ]
    # The summary cards still count every product; without the filter nothing is narrowed.
    full = report.software_view(s, team_id=None, page=1, page_size=50)
    assert not full.upgrades and v.summary == full.summary
    assert next(r for r in full.rows if r.product_id == "rhel").installation_count == 5
