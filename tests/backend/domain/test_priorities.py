"""Priorities (D-53): the data gaps line and Where to focus, first 5 then paged at 10."""

import pytest
from report_fixtures import inst, platform, service, snap
from test_report_views import EV

from tps.domain import focus, gaps, priorities, report
from tps.schemas.common import FocusRule
from tps.schemas.report import FocusItem, FocusSuggestion

CRIT = {"business_criticality": "critical"}


def _many(n: int, team_id: str = "ops", start: int = 0):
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


def _ids(view):
    return [r.item_id for g in view.focus_groups for r in g.rows]


def test_first_five_records_then_show_all_pages_at_ten():
    s = snap([*_many(12), *_many(2, "net", start=20)], evidence=EV)
    first = priorities.priorities_view(s, team_id=None)
    assert not first.focus_expanded
    assert first.focus_page.page_size == priorities.FOCUS_FIRST == 5
    assert first.focus_count == first.focus_page.total == 14
    assert len(_ids(first)) == 5
    # focus_page is ignored until Show all: the first five, always.
    assert _ids(priorities.priorities_view(s, team_id=None, focus_page=3)) == _ids(
        first
    )
    every = priorities.priorities_view(s, team_id=None, focus_expanded=True)
    assert every.focus_page.page_size == priorities.FOCUS_PAGE_SIZE == 10
    assert _ids(every)[:5] == _ids(first) and len(_ids(every)) == 10
    second = priorities.priorities_view(
        s, team_id=None, focus_expanded=True, focus_page=2
    )
    assert len(_ids(second)) == 4 and set(_ids(second)).isdisjoint(_ids(every))
    clamped = priorities.priorities_view(
        s, team_id=None, focus_expanded=True, focus_page=99
    )
    assert clamped.focus_page.page == 2
    # D-99: Rows per page once expanded (10, 25 or 50); any other size pages at 10; the first
    # five never change.
    assert every.focus_page_sizes == [10, 25, 50]
    wide = priorities.priorities_view(s, team_id=None, focus_expanded=True, focus_page_size=25)
    assert wide.focus_page.page_size == 25 and len(_ids(wide)) == 14
    odd = priorities.priorities_view(s, team_id=None, focus_expanded=True, focus_page_size=7)
    assert odd.focus_page.page_size == 10
    short = priorities.priorities_view(s, team_id=None, focus_page_size=50)
    assert short.focus_page.page_size == 5
    # Group totals count every page.
    assert first.focus_groups[0].record_count == 14


@pytest.mark.parametrize("team_id", [None, "ops", "net"])
def test_team_filter_narrows_focus_and_gaps(team_id):
    s = snap([*_many(3), *_many(2, "net", start=20)], evidence=EV)
    v = priorities.priorities_view(s, team_id=team_id)
    assert v.record_count == {None: 5, "ops": 3, "net": 2}[team_id]
    assert v.focus_count == report.home_focus_count(s, team_id=team_id)
    assert v.gaps == gaps.gap_counts(s, team_id=team_id)
    if team_id:
        assert all(i.startswith(team_id) for i in _ids(v))


def test_nothing_to_focus_on():
    v = priorities.priorities_view(snap(), team_id=None)
    assert v.focus_groups == [] and v.focus_count == 0 and v.gaps.total == 0


def test_kind_narrows_focus_before_counts_and_paging():
    """D-54: Kind keeps the order and narrows the count, Show all and the pages; the data
    gaps, roadmap and Upgrades due counts stay whole."""
    svcs = [
        service(
            f"s{k}",
            {"p": [inst("db", "postgresql", "10.4")]},
            [(f"s{k}-1", "ops-vm00", "p")],
            assessment=CRIT,
        )
        for k in range(3)
    ]
    s = snap([*_many(12)], svcs, evidence=EV)
    every = priorities.priorities_view(s, team_id=None, focus_expanded=True)
    assert every.focus_kind == "all" and every.focus_count == 15
    svc = priorities.priorities_view(s, team_id=None, focus_kind="service")
    assert svc.focus_kind == "service" and svc.focus_count == svc.focus_page.total == 3
    p2 = priorities.priorities_view(s, team_id=None, focus_expanded=True, focus_page=2)
    assert _ids(svc) == [i for i in _ids(every) + _ids(p2) if i.startswith("s")]
    assert sum(g.record_count for g in svc.focus_groups) == 3
    plat = priorities.priorities_view(
        s, team_id=None, focus_kind="platform", focus_expanded=True, focus_page=2
    )
    assert plat.focus_count == 12 and plat.focus_page.page == 2 and len(_ids(plat)) == 2
    assert plat.gaps == every.gaps and plat.roadmap == every.roadmap
    assert (plat.upgrade_platform_count, plat.upgrade_service_count) == (12, 3)
    assert (every.upgrade_platform_count, every.upgrade_service_count) == (12, 3)


# --- Search and rule chips (D-61) ---


def _fold_snap():
    """Three critical RHEL 7.9 platforms fold into one row (D-57); one critical RHEL 8.10;
    a moderate PostgreSQL 10.4 platform (Other upgrade work); team net holds a 7.9 too."""
    rhel79 = [inst("os", "rhel", "7.9", is_os_layer=True)]
    return snap(
        [
            platform("web-a", rhel79, assessment=CRIT),
            platform("web-b", rhel79, assessment=CRIT),
            platform("web-c", rhel79, assessment=CRIT),
            platform(
                "soon", [inst("os", "rhel", "8.10", is_os_layer=True)], assessment=CRIT
            ),
            platform(
                "db",
                [inst("db", "postgresql", "10.4")],
                assessment={"business_criticality": "moderate"},
            ),
            platform("net-a", rhel79, team_id="net", assessment=CRIT),
        ],
        evidence=EV,
    )


def _members(view):
    return [
        [m.item_id for m in r.members] or [r.item_id]
        for g in view.focus_groups
        for r in g.rows
    ]


def test_a_version_search_keeps_a_whole_fold():
    v = priorities.priorities_view(_fold_snap(), team_id="ops", focus_q="rhel 7.9")
    assert v.focus_q == "rhel 7.9"
    assert _members(v) == [["web-a", "web-b", "web-c"]]
    assert (v.focus_count, v.focus_row_count, v.focus_page.total) == (3, 1, 1)
    assert v.focus_groups[0].record_count == 3
    # The product name alone matches every RHEL row, case-insensitive.
    assert (
        priorities.priorities_view(
            _fold_snap(), team_id="ops", focus_q="  RHEL "
        ).focus_count
        == 4
    )


def test_a_name_search_keeps_one_member_of_a_fold():
    v = priorities.priorities_view(_fold_snap(), team_id="ops", focus_q="web-b")
    assert _members(v) == [["web-b"]] and v.focus_count == 1
    assert v.focus_groups[0].rows[0].members == []


def test_a_rule_narrows_to_its_group_with_its_counts():
    s = _fold_snap()
    every = priorities.priorities_view(s, team_id="ops")
    up = priorities.priorities_view(s, team_id="ops", focus_rule=FocusRule.UPGRADE_WORK)
    assert up.focus_rule == FocusRule.UPGRADE_WORK
    assert [g.rule for g in up.focus_groups] == [FocusRule.UPGRADE_WORK]
    assert _ids(up) == ["db"] and up.focus_count == 1
    assert every.focus_count == 5
    life = priorities.priorities_view(
        s, team_id="ops", focus_rule=FocusRule.CRITICAL_LIFECYCLE
    )
    assert life.focus_count == 4 and life.focus_groups[0].record_count == 4


def test_search_and_rule_combine_with_kind_and_team_and_leave_the_rest():
    s = _fold_snap()
    every = priorities.priorities_view(s, team_id=None)
    both = priorities.priorities_view(
        s, team_id="net", focus_q="7.9", focus_rule=FocusRule.CRITICAL_LIFECYCLE
    )
    assert _ids(both) == ["net-a"]
    none = priorities.priorities_view(
        s, team_id=None, focus_q="7.9", focus_kind="service"
    )
    assert (
        none.focus_groups == [] and none.focus_count == 0 and none.focus_row_count == 0
    )
    v = priorities.priorities_view(
        s, team_id=None, focus_q="nothing", focus_rule=FocusRule.UPGRADE_WORK
    )
    assert v.focus_groups == [] and v.focus_page.page == 1
    # The data gaps, roadmap and upgrade counts stay team-wide.
    assert (v.gaps, v.roadmap) == (every.gaps, every.roadmap)
    assert (v.upgrade_platform_count, v.upgrade_service_count) == (
        every.upgrade_platform_count,
        every.upgrade_service_count,
    )
    assert v.record_count == every.record_count


def test_search_reads_likely_unsupported_versions():
    item = FocusItem(
        item_type="service",
        item_id="irrd",
        display_name="IRRd",
        business_criticality="high",
        suggestions=[
            FocusSuggestion(
                rule=FocusRule.LIKELY_UNSUPPORTED,
                facts=[],
                lines=["IRRd 4.2.1: no 4.2 release in 14 months, newest 4.4"],
            )
        ],
    )
    assert focus.matches(item, "irrd 4.2") and focus.matches(item, "")
    # Only the version, never the reason's words.
    assert not focus.matches(item, "newest") and not focus.matches(item, "months")
