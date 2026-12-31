"""Category chips on Platforms (after M67): counts for every filter but Category."""

from report_fixtures import platform, snap

from tps.domain import report


def _snap():
    return snap(
        [
            platform("a-vm"),
            platform("b-vm", team_id="net"),
            platform("c-cluster", category="cluster"),
            platform("d-metal", category="physical"),
        ],
        [],
    )


def test_counts_in_category_order_with_unused_left_out():
    v = report.platforms_view(_snap(), team_id=None, page=1, page_size=50)
    assert v.category_counts == {"physical": 1, "vm": 2, "cluster": 1}
    assert list(v.category_counts) == ["physical", "vm", "cluster"]


def test_the_category_narrows_rows_and_cards_but_not_its_counts():
    s = _snap()
    full = report.platforms_view(s, team_id=None, page=1, page_size=50)
    v = report.platforms_view(s, team_id=None, page=1, page_size=50, category="vm")
    assert v.category_counts == full.category_counts
    assert {r.platform_id for r in v.rows} == {"a-vm", "b-vm"}
    assert v.platform_rollup == report.owner_rollup(r for r in s.platforms if r.category == "vm")


def test_other_filters_narrow_the_counts():
    s = _snap()
    assert report.platforms_view(s, team_id="net", page=1, page_size=50).category_counts == {
        "vm": 1
    }
    q = report.platforms_view(s, team_id=None, page=1, page_size=50, q="cluster")
    assert q.category_counts == {"cluster": 1}
    none = report.platforms_view(s, team_id=None, page=1, page_size=50, q="nothing")
    assert none.category_counts == {}
