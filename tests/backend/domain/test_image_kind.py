"""D-66: image platforms are their own kind on Priorities, Summary and Completed work."""

from datetime import date

from report_fixtures import inst, lifecycle, platform, snap
from test_images import EV, IMAGE_PRODUCTS, age_image, content, ref

from tps.domain import home, priorities, report, support_roadmap
from tps.domain.evaluate import EvidenceIndex

EVD = EvidenceIndex(lifecycle={**EV.lifecycle, "age": [lifecycle("age", "1.2", date(2027, 2, 1))]})


def _snap():
    """Two identical age images, one VM with the same software outside any image, and an
    image built on a final alpine only (no build stage)."""
    return snap(
        [
            platform("a-image", age_image(), category="image"),
            platform("b-image", age_image(), category="image"),
            platform(
                "vm",
                [inst("os", "alpine", "3.20.3", is_os_layer=True), inst("go", "go", "1.23.4")],
            ),
            platform(
                "c-image",
                [
                    ref("alpine-image", "alpine-image", "3.20"),
                    content("alpine", "alpine", "3.20.3", "alpine-image", is_os_layer=True),
                ],
                category="image",
                team_id="net",
            ),
        ],
        evidence=EVD,
        products=IMAGE_PRODUCTS,
    )


def test_summary_counts_images_apart_from_platforms():
    s = _snap()
    v = home.home_view(s, team_id=None)
    assert (v.summary.platform_count, v.summary.image_count, v.summary.record_count) == (1, 3, 4)
    red = next(c for c in v.summary.statuses if c.status == "red")
    assert (red.platform_count, red.image_count) == (1, 3)
    cell = next(c for r in v.risk_by_criticality for c in r.cells if c.count)
    assert (cell.platform_count, cell.image_count, cell.service_count) == (1, 3, 0)
    ops = next(t for t in v.by_team if t.team_id == "ops")
    assert (ops.platform_count, ops.image_count, ops.record_count) == (1, 2, 3)
    past = v.glance[0]
    assert (past.record_count, past.platform_count, past.image_count) == (4, 1, 3)


def test_focus_kind_image_and_folds_never_mix_kinds():
    s = _snap()
    items = report.focus_items(s, team_id=None)
    assert {i.item_id: i.item_type for i in items} == {
        "a-image": "image",
        "b-image": "image",
        "c-image": "image",
        "vm": "platform",
    }
    view = priorities.priorities_view(s, team_id=None, focus_kind="image", focus_expanded=True)
    rows = [r for g in view.focus_groups for r in g.rows]
    assert all(r.item_type == "image" for r in rows) and view.focus_count == 3
    # a and b fold together; the VM has the same versions and never joins them.
    folded = next(r for r in rows if r.members)
    assert [m.item_id for m in folded.members] == ["a-image", "b-image"]
    every = priorities.priorities_view(s, team_id=None, focus_expanded=True)
    vm = [r for g in every.focus_groups for r in g.rows if r.item_type == "platform"]
    assert [(r.item_id, r.members) for r in vm] == [("vm", [])]
    plats = priorities.priorities_view(s, team_id=None, focus_kind="platform")
    assert plats.focus_count == 1
    assert (every.upgrade_platform_count, every.upgrade_image_count) == (1, 3)


def test_roadmap_groups_images_by_base_image_with_build_stages():
    r = support_roadmap.support_roadmap(_snap(), team_id=None)
    # No image sits in a platform row; the VM groups by its OS as before.
    assert [x.record_id for row in r.platforms for x in row.records] == ["vm"]
    assert r.platform_count == 1
    # golang (build stage): Go 1.23 ends 2026-08-01, named as a build stage; alpine's content
    # is past end (nothing ahead), so it has no row; age is a tool outside the base images.
    assert [(row.kind, row.key, [x.record_id for x in row.records]) for row in r.images] == [
        ("image", "golang-image", ["a-image", "b-image"]),
        ("image", "tools", ["a-image", "b-image"]),
    ]
    golang, tools = r.images
    (go,) = [v for c in golang.quarters for v in c]
    assert (go.product_display_name, go.version, go.record_count, go.image_role) == (
        "Go",
        "1.23",
        2,
        "build",
    )
    (age,) = [v for c in tools.quarters for v in c]
    assert (age.version, age.image_role) == ("1.2", None)
    assert r.image_count == 2


def test_completed_work_kind_narrows_the_rows_only():
    s = _snap()
    v = report.completed_work(s, kind="image")
    assert {r.record_type for r in v.rows} == {"image"} and len(v.rows) == 3
    assert v.kind == "image"
    every = report.completed_work(s)
    assert {r.record_id: r.record_type for r in every.rows}["vm"] == "platform"
    assert v.by_month == every.by_month
