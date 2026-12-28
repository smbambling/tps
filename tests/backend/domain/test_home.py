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


def test_support_ends_lists_versions_oldest_first_with_months_past_end():
    se = home.home_view(fixture(), team_id=None).support_ends
    assert [
        (v.product_display_name, v.version, v.support_end_date, v.months_past_end) for v in se.ended
    ] == [
        ("PostgreSQL", "10.4", date(2022, 11, 10), 42),
        ("RHEL", "7.9", date(2024, 6, 30), 23),
    ]
    [pg, _] = se.ended
    # Two instances on one shared set: one service, named once.
    assert [(r.kind, r.display_name) for r in pg.records] == [("service", "IRRD")]
    assert [(v.product_display_name, v.support_end_date) for v in se.upcoming] == [
        ("RHEL", date(2026, 9, 30))
    ]
    assert se.upcoming[0].months_past_end is None  # 15.2 ends in 2027-11, past 12 months
    assert [(v.product_display_name, v.version) for v in se.no_date] == [("nginx", "1.20")]
    assert (se.upcoming_months, se.scale_months) == (12, 36)


def test_support_ends_groups_a_version_across_records_by_major_minor():
    s = snap(
        [
            platform("a-vm", [inst("os", "rhel", "7.9.2", is_os_layer=True)]),
            platform("b-vm", [inst("os", "rhel", "v7.9", is_os_layer=True)]),
        ],
        evidence=EV,
    )
    [v] = home.home_view(s, team_id=None).support_ends.ended
    assert (v.version, v.platform_count, v.service_count) == ("7.9", 2, 0)
    assert [r.record_id for r in v.records] == ["a-vm", "b-vm"]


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


def test_records_carry_software_counts_eol_versions_and_last_12_months_tickets():
    h = home.home_view(_work_snap(), team_id=None)
    [irrd] = h.services
    assert (irrd.eol_versions, irrd.oldest_end_date) == (
        ["PostgreSQL 10.4"],
        date(2022, 11, 10),
    )
    assert (irrd.software.red_count, irrd.product_count, irrd.instance_count) == (
        1,
        1,
        1,
    )
    assert (irrd.ticket_count, irrd.unplanned_count) == (2, 1)  # A-1, A-2
    old = next(p for p in h.platforms if p.record_id == "old-vm")
    assert (old.ticket_count, old.unplanned_count) == (3, 0)  # A-2, A-3, A-4
    assert (old.support_ends_band, old.earliest_support_end_date) == (
        "red",
        date(2024, 6, 30),
    )
    assert old.eol_versions == ["RHEL 7.9"] and old.instance_count == 0


def test_team_filter_narrows_every_panel():
    h = home.home_view(_work_snap(), team_id="net")
    assert [p.record_id for p in h.platforms] == ["net-vm"] and h.services == []
    assert (h.platform_total, h.service_total, h.summary.record_count) == (1, 0, 1)
    assert h.support_ends.ended == []
    assert report.completed_work(_work_snap(), team_id="net").by_month.ticket_count == 0
    assert report.completed_work(_work_snap(), team_id=None).by_month.ticket_count == 4


def test_completed_work_by_month_ignores_search_and_work_type():
    """The chart is the team's whole window; search and work type narrow the table only."""
    v = report.completed_work(_work_snap(), q="zzz", work_type="feature")
    assert v.rows == [] and v.by_month.ticket_count == 4


def test_risk_by_criticality_counts_records_by_criticality_and_band():
    s = snap(
        [
            platform("crit-old", [inst("os", "rhel", "7.9", is_os_layer=True)], assessment=CRIT),
            platform("crit-new", [inst("os", "rhel", "9.4", is_os_layer=True)], assessment=CRIT),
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
    assert [c.band for c in crit.cells] == ["red", "amber", "green", "gray"]
    red = crit.cells[0]
    # The service's own software only: its host (crit-new) is green and never inherited.
    assert (red.count, red.platform_count, red.service_count) == (2, 1, 1)
    assert crit.cells[2].count == 1 and crit.count == 3
    assert high.count == 0 and none.cells[0].count == 1
    assert sum(r.count for r in rows) == home.home_view(s, team_id=None).summary.record_count


def test_top_five_in_report_order_with_totals():
    platforms = [
        platform(f"vm{k}", [inst("os", "rhel", v, is_os_layer=True)])
        for k, v in enumerate(["9.4", "7.9", "8.10", "9.4", "7.9", "9.4", "8.10"])
    ]
    s = snap(platforms, evidence=EV)
    h = home.home_view(s, team_id=None)
    assert h.platform_total == 7 and len(h.platforms) == home.TOP_RECORDS == 5
    assert [p.record_id for p in h.platforms] == [p.platform_id for p in s.platforms[:5]]
    assert [p.support_ends_band for p in h.platforms][:2] == ["red", "red"]


def test_a_snapshot_stored_before_m25_is_rebuilt():
    """No `tickets`: `snapshot_builder.load` treats it as an older format and rebuilds."""
    payload = fixture().model_dump(mode="json")
    del payload["tickets"]
    with pytest.raises(ValidationError):
        ReportSnapshot.model_validate(payload)
