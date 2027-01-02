"""Summary, the leadership view (D-46, D-53): counts and dates computed in domain/home.py;
Completed work by month in domain/work_months.py."""

from datetime import date

import pytest
from pydantic import ValidationError
from report_fixtures import inst, platform, service, snap, ticket
from test_report_views import EV, fixture

from tps.domain import home, report
from tps.schemas.snapshot import ReportSnapshot

CRIT = {"business_criticality": "critical"}


def _summary_of(view):
    return {s.status: (s.count, s.platform_count, s.service_count) for s in view.summary.statuses}


def test_summary_line_counts_records_by_status_and_installations_with_dates():
    h = home.home_view(fixture(), team_id=None)
    assert [s.status for s in h.summary.statuses] == ["red", "amber", "update", "gray"]
    assert _summary_of(h)["red"] == (2, 1, 1)  # old-vm and IRRD
    assert _summary_of(h)["amber"] == (1, 1, 0)  # soon-vm
    assert (
        h.summary.record_count,
        h.summary.platform_count,
        h.summary.service_count,
    ) == (4, 3, 1)
    # 3 OS layers; IRRD: the shared set (db + its runtime) once for two instances, iad (db, web).
    assert h.summary.installation_count == 7
    assert h.summary.dated_installation_count == 6  # nginx 1.20 is EOL with no date


def _work_snap():
    return snap(
        [
            platform("old-vm", [inst("os", "rhel", "7.9", is_os_layer=True)], jira="old-vm"),
            platform("net-vm", [inst("os", "rhel", "9.4", is_os_layer=True)], team_id="net"),
        ],
        [
            service(
                "irrd",
                {"p": [inst("db", "postgresql", "10.4")]},
                [("irrd-sea", "old-vm", "p")],
                jira="irrd",
            )
        ],
        evidence=EV,
        tickets=[
            ticket("A-1", ["irrd"], "unplanned", resolved=date(2025, 7, 1)),  # first month
            ticket("A-2", ["irrd", "old-vm"], "maintenance", resolved=date(2026, 5, 31)),
            ticket("A-3", ["old-vm"], "feature", resolved=date(2026, 6, 1)),  # the assessment day
            ticket("A-4", ["old-vm"], None, resolved=date(2026, 1, 15)),
            ticket("A-5", ["irrd"], "unplanned", resolved=date(2025, 6, 30)),  # before the window
            ticket("A-6", ["irrd"], "unplanned"),  # no resolved date
            ticket("A-7", ["dns"], "unplanned", resolved=date(2026, 2, 1)),  # unattributed
            ticket("a-2", ["irrd", "old-vm"], "maintenance", resolved=date(2026, 5, 31)),  # dupe
        ],
    )


def test_completed_work_by_month_counts_each_ticket_once_in_the_last_12_months():
    cw = report.completed_work(_work_snap()).by_month
    assert (cw.first_month, cw.last_month) == (date(2025, 7, 1), date(2026, 6, 1))
    assert [m.month for m in cw.months][:2] == [date(2025, 7, 1), date(2025, 8, 1)]
    assert len(cw.months) == 12 and cw.ticket_count == 4
    assert [m.ticket_count for m in cw.months] == [1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 1]
    may = {e.work_type: e.count for e in cw.months[10].work_mix}
    assert may == {"feature": 0, "maintenance": 1, "unplanned": 0, "unspecified": 0}
    assert {e.work_type: e.count for e in cw.months[6].work_mix}["unspecified"] == 1
    assert [
        (
            q.first_month,
            q.last_month,
            q.unplanned_count,
            q.ticket_count,
            q.unplanned_percent,
        )
        for q in cw.quarters
    ] == [
        (date(2025, 7, 1), date(2025, 9, 1), 1, 1, 100),
        (date(2025, 10, 1), date(2025, 12, 1), 0, 0, 0),
        (date(2026, 1, 1), date(2026, 3, 1), 0, 1, 0),
        (date(2026, 4, 1), date(2026, 6, 1), 0, 2, 0),
    ]


def test_team_filter_narrows_every_panel():
    h = home.home_view(_work_snap(), team_id="net")
    assert h.customer_facing.service_count == 0
    assert h.summary.record_count == 1
    assert h.glance[0].record_count == 0  # net-vm runs RHEL 9.4
    assert report.completed_work(_work_snap(), team_id="net").by_month.ticket_count == 0
    assert report.completed_work(_work_snap(), team_id=None).by_month.ticket_count == 4


def test_completed_work_by_month_ignores_search_and_work_type():
    """The chart is the team's whole window; search and work type narrow the table only."""
    v = report.completed_work(_work_snap(), q="zzz", work_type="feature")
    assert v.rows == [] and v.by_month.ticket_count == 4


def test_risk_matrix_shades_each_cell_by_criticality_and_band():
    """D-98: the logo's matrix, risk rising to the right and up; Not assessed unshaded."""
    shades = {
        r.business_criticality: [c.matrix_band for c in r.cells]
        for r in home.risk_by_criticality([], [])
    }
    assert shades == {
        "critical": ["low", "low", "high", "high", "extreme"],
        "high": ["low", "low", "moderate", "high", "extreme"],
        "moderate": ["low", "low", "moderate", "moderate", "high"],
        "low": ["low", "low", "low", "low", "moderate"],
        "not_assessed": [None] * 5,
    }


def test_risk_by_criticality_counts_records_by_criticality_and_band():
    s = snap(
        [
            platform(
                "crit-old",
                [inst("os", "rhel", "7.9", is_os_layer=True)],
                assessment=CRIT,
            ),
            platform(
                "crit-new",
                [inst("os", "rhel", "9.4", is_os_layer=True)],
                assessment=CRIT,
            ),
            platform("none-old", [inst("os", "rhel", "7.9", is_os_layer=True)]),
        ],
        [
            service(
                "irrd",
                {"p": [inst("db", "postgresql", "10.4")]},
                [("irrd-a", "crit-new", "p")],
                assessment=CRIT,
            )
        ],
        evidence=EV,
    )
    rows = home.home_view(s, team_id=None).risk_by_criticality
    assert [r.business_criticality for r in rows] == [
        "critical",
        "high",
        "moderate",
        "low",
        "not_assessed",
    ]
    crit, high, *_, none = rows
    assert [c.band for c in crit.cells] == ["open", "green", "gray", "amber", "red"]
    red = crit.cells[-1]
    # The service's own software only: its host (crit-new) is green and never inherited.
    assert (red.count, red.platform_count, red.service_count) == (2, 1, 1)
    assert crit.cells[1].count == 1 and crit.count == 3
    assert high.count == 0 and none.cells[-1].count == 1
    assert sum(r.count for r in rows) == home.home_view(s, team_id=None).summary.record_count


def _exposure_snap(**irrd):
    """IRRD (own PostgreSQL 15.2, Supported) on two EOL hosts; NTP (own PostgreSQL 10.4,
    EOL) on one Supported host."""
    return snap(
        [
            platform("old-vm", [inst("os", "rhel", "7.9", is_os_layer=True)]),
            platform("old-2", [inst("os", "rhel", "7.9", is_os_layer=True)], team_id="net"),
            platform("new-vm", [inst("os", "rhel", "9.4", is_os_layer=True)]),
        ],
        [
            service(
                "irrd",
                {"p": [inst("db", "postgresql", "15.2")]},
                [
                    ("irrd-a", "old-vm", "p"),
                    ("irrd-b", "old-2", "p"),
                    ("irrd-c", "old-vm", "p"),
                ],
                **irrd,
            ),
            service(
                "ntp",
                {"q": [inst("db", "postgresql", "10.4")]},
                [("ntp-a", "new-vm", "q")],
                customer_facing="yes",
                assessment={"business_criticality": "high"},
            ),
            service("dns", {"r": []}, [("dns-a", "old-vm", "r")], customer_facing="no"),
            service("mail", {"m": []}, [("mail-a", "old-vm", "m")]),
        ],
        evidence=EV,
    )


def test_customer_facing_keeps_own_software_and_hosts_apart():
    cf = home.home_view(_exposure_snap(customer_facing="yes", assessment=CRIT), team_id=None)
    cf = cf.customer_facing
    assert (cf.service_count, cf.not_assessed_count) == (4, 1)  # mail
    irrd, ntp = cf.rows  # dns (No) and mail (Not assessed) are left out
    # Host software never counts against the service: IRRD's own software is Supported...
    assert irrd.service_id == "irrd" and irrd.support_ends_band == "green"
    assert (irrd.software.red_count, irrd.software.green_count) == (0, 1)
    assert [v.name for v in irrd.versions] == ["PostgreSQL 15.2"]
    # ...and its hosts, each once, are both past end: "2 of 2 EOL".
    assert [h.platform_id for h in irrd.hosts] == ["old-2", "old-vm"]
    assert irrd.host_past_end_count == 2
    assert [v.name for v in irrd.hosts[0].past_end] == ["RHEL 7.9"]
    # The other way: an EOL service never makes its Supported host EOL.
    assert ntp.support_ends_band == "red" and ntp.software.red_count == 1
    assert (ntp.host_past_end_count, ntp.hosts[0].support_ends_band) == (0, "green")
    assert ntp.hosts[0].past_end == []


def test_customer_facing_orders_by_criticality_then_own_status():
    rows = home.home_view(_exposure_snap(customer_facing="yes"), team_id=None).customer_facing.rows
    # NTP (High) before IRRD (Not assessed), though IRRD's hosts are EOL.
    assert [r.service_id for r in rows] == ["ntp", "irrd"]
    same = home.home_view(
        _exposure_snap(customer_facing="yes", assessment={"business_criticality": "high"}),
        team_id=None,
    ).customer_facing.rows
    # Both High: NTP's own EOL software comes first; IRRD's EOL hosts never move it up.
    assert [r.service_id for r in same] == ["ntp", "irrd"]


def test_customer_facing_is_empty_when_no_service_is_marked():
    s = snap(
        [platform("vm")],
        [service("dns", {"r": []}, [("dns-a", "vm", "r")], customer_facing="no")],
        evidence=EV,
    )
    cf = home.home_view(s, team_id=None).customer_facing
    assert (cf.rows, cf.service_count, cf.not_assessed_count) == ([], 1, 0)
    # The team filter narrows the services; a host of another team still shows.
    cf = home.home_view(_exposure_snap(customer_facing="yes"), team_id="ops").customer_facing
    assert "OLD-2" in [h.display_name for h in cf.rows[1].hosts]


def test_a_snapshot_stored_before_m25_is_rebuilt():
    """No `tickets`: `snapshot_builder.load` treats it as an older format and rebuilds."""
    payload = fixture().model_dump(mode="json")
    del payload["tickets"]
    with pytest.raises(ValidationError):
        ReportSnapshot.model_validate(payload)


# --- Unplanned work and By team (D-53, M34) ---


def _team_snap():
    return snap(
        [
            platform("old-vm", [inst("os", "rhel", "7.9", is_os_layer=True)], jira="old-vm"),
            platform(
                "net-vm",
                [inst("os", "rhel", "9.4", is_os_layer=True)],
                team_id="net",
                jira="net-vm",
            ),
            platform(
                "lost-vm",
                [inst("os", "rhel", "7.9", is_os_layer=True)],
                team_id="unassigned",
            ),
        ],
        [
            service(
                "irrd",
                {"p": [inst("db", "postgresql", "10.4")]},
                [("irrd-sea", "old-vm", "p")],
                jira="irrd",
            )
        ],
        evidence=EV,
        tickets=[
            # The latest group is Apr–Jun 2026 (assessment 2026-06-01); the one before Jan–Mar.
            ticket("A-1", ["irrd", "net-vm"], "unplanned", resolved=date(2026, 4, 2)),  # 2 teams
            ticket("A-2", ["old-vm"], "maintenance", resolved=date(2026, 5, 3)),
            ticket("A-3", ["net-vm"], "feature", resolved=date(2026, 6, 1)),
            ticket("A-4", ["irrd"], "unplanned", resolved=date(2026, 2, 1)),
            ticket("A-5", ["old-vm"], "feature", resolved=date(2026, 3, 1)),
        ],
    )


def test_unplanned_work_gives_the_latest_group_and_the_one_before_each_ticket_once():
    u = home.home_view(_team_snap(), team_id=None).unplanned
    assert (u.latest.first_month, u.latest.last_month) == (
        date(2026, 4, 1),
        date(2026, 6, 1),
    )
    assert (
        u.latest.unplanned_count,
        u.latest.ticket_count,
        u.latest.unplanned_percent,
    ) == (
        1,
        3,
        33,
    )
    assert (
        u.previous.first_month,
        u.previous.unplanned_count,
        u.previous.ticket_count,
    ) == (
        date(2026, 1, 1),
        1,
        2,
    )


def test_unplanned_work_follows_the_team_filter():
    u = home.home_view(_team_snap(), team_id="net").unplanned
    assert (u.latest.unplanned_count, u.latest.ticket_count) == (1, 2)
    assert u.previous.ticket_count == 0


def test_by_team_counts_records_by_band_and_a_ticket_once_per_team():
    rows = home.home_view(_team_snap(), team_id=None).by_team
    assert [r.team_id for r in rows] == [
        "ops",
        "net",
        "unassigned",
    ]  # most EOL first, then Unassigned
    ops, net, lost = rows
    assert (ops.record_count, ops.platform_count, ops.service_count) == (2, 1, 1)
    assert (ops.eol_count, ops.ends_soon_count) == (2, 0)
    # A-1 is on irrd (ops) and net-vm (net): it counts for both teams.
    assert (
        ops.work.unplanned_count,
        ops.work.ticket_count,
        ops.work.unplanned_percent,
    ) == (
        1,
        2,
        50,
    )
    assert (net.work.unplanned_count, net.work.ticket_count) == (1, 2)
    assert (net.eol_count, net.ends_soon_count) == (0, 0)
    assert ops.records == [] and net.records == []
    assert (lost.display_name, lost.eol_count, lost.work.ticket_count) == (
        "Unassigned",
        1,
        0,
    )
    assert [(r.kind, r.record_id) for r in lost.records] == [("platform", "lost-vm")]


def test_by_team_follows_the_team_filter_and_leaves_out_teams_without_records():
    assert [r.team_id for r in home.home_view(_team_snap(), team_id="net").by_team] == ["net"]
    no_unassigned = snap([platform("old-vm", [inst("os", "rhel", "7.9", is_os_layer=True)])])
    assert [r.team_id for r in home.home_view(no_unassigned, team_id=None).by_team] == ["ops"]
