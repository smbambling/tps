"""Priorities (D-53): the data gaps line and Where to focus, first 5 then paged at 10."""

import pytest
from report_fixtures import inst, platform, service, snap
from test_report_views import EV

from tps.domain import gaps, priorities, report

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
    assert _ids(priorities.priorities_view(s, team_id=None, focus_page=3)) == _ids(first)
    every = priorities.priorities_view(s, team_id=None, focus_expanded=True)
    assert every.focus_page.page_size == priorities.FOCUS_PAGE_SIZE == 10
    assert _ids(every)[:5] == _ids(first) and len(_ids(every)) == 10
    second = priorities.priorities_view(s, team_id=None, focus_expanded=True, focus_page=2)
    assert len(_ids(second)) == 4 and set(_ids(second)).isdisjoint(_ids(every))
    clamped = priorities.priorities_view(s, team_id=None, focus_expanded=True, focus_page=99)
    assert clamped.focus_page.page == 2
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
