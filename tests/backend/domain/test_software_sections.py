"""D-81 (M67): the Software page groups by kind and links images to what's inside them."""

from datetime import date

import test_chart_versions as cv
from report_fixtures import lifecycle, platform, service, snap
from test_service_builds import EV, HOST, IRRD, POSTGRES, PRODUCTS_D73, irrd_service

from tps.domain import report
from tps.domain.evaluate import EvidenceIndex

PY = {"name": "py", "image": {"product_id": "python-image", "tag": "3.12.16-slim"}}


def _rrdp_snap():
    return snap(
        [platform("ocp")],
        [service("rrdp", {"p": []}, [("rrdp-0", "ocp", "p", [cv.RRDP])])],
        evidence=EvidenceIndex(),
        products=cv.PRODUCTS,
    )


def _snap(containers, evidence=EV):
    return snap(
        [HOST], [irrd_service(containers=containers)], evidence=evidence, products=PRODUCTS_D73
    )


def _rows(s) -> dict[str, report.SoftwareRow]:
    return {r.product_id: r for r in report.software_rows(s, team_id=None)}


def _contents(row, version: str | None = None):
    u = next(
        u
        for u in row.installations
        if version is None or u.installation.recorded_version == version
    )
    return [(c.name, c.version, c.is_os_layer) for c in u.contents]


# --- Sections ---


def test_rows_sit_in_section_order_risk_order_within():
    s = _rrdp_snap()
    rows = report.software_rows(s, team_id=None)
    groups = [r.kind_group for r in rows]
    order = list(report.SECTIONS)
    assert groups == sorted(groups, key=order.index)
    assert set(groups) == {"software", "helm-chart", "image"}
    for g in set(groups):
        mine = [r for r in rows if r.kind_group == g]
        keys = [(*r.most_at_risk.sort_key[:4], r.display_name.casefold()) for r in mine]
        assert keys == sorted(keys)
    assert {r.product_id: r.kind_group for r in rows}["rrdp"] == "helm-chart"


def test_counts_are_the_filtered_lists_and_repeat_on_every_page():
    s = _rrdp_snap()
    full = report.software_view(s, team_id=None, page=1, page_size=50)
    want = {g: sum(1 for r in full.rows if r.kind_group == g) for g in report.SECTIONS}
    assert full.kind_counts == {g: n for g, n in want.items() if n}
    assert list(full.kind_counts) == [g for g in report.SECTIONS if want[g]]
    pages = [report.software_view(s, team_id=None, page=p, page_size=2) for p in (1, 2, 3)]
    assert all(v.kind_counts == full.kind_counts for v in pages)
    assert [r.product_id for v in pages for r in v.rows][:6] == [r.product_id for r in full.rows][
        :6
    ]
    # Kind narrows to one section; search narrows the counts too.
    only = report.software_view(s, team_id=None, page=1, page_size=50, kind="image")
    # The counts ignore Kind, so each Kind chip keeps its number.
    assert only.kind_counts == full.kind_counts
    assert {r.kind_group for r in only.rows} == {"image"}
    q = report.software_view(s, team_id=None, page=1, page_size=50, q="nginx")
    assert q.kind_counts == {
        g: n for g in report.SECTIONS if (n := sum(1 for r in q.rows if r.kind_group == g))
    }
    none = report.software_view(s, team_id=None, page=1, page_size=50, q="no such thing")
    assert none.kind_counts == {} and none.rows == []


def test_nothing_counted_changes():
    s = _rrdp_snap()
    v = report.software_view(s, team_id=None, page=1, page_size=50)
    rows = report.software_rows(s, team_id=None)
    assert v.summary == report.summary_cards([report.software_record(r) for r in rows])
    assert v.installation_rollup == report.installation_rollup(
        (u.installation for r in rows if not report.is_base_image_row(r) for u in r.installations),
        (u.installation for r in rows if report.is_base_image_row(r) for u in r.installations),
    )


# --- Contents of an image's usage ---


def test_an_external_images_contents():
    rows = _rows(_snap((PY,)))
    assert _contents(rows["python-image"]) == [
        ("Python", "3.12.16", False),
        ("Debian", "12", True),
    ]
    # Any other usage has none; a product inside an image names it.
    py = rows["python"].installations[0]
    assert py.contents == [] and py.installation.image_reference == "python:3.12.16-slim"


def test_a_custom_builds_base_and_added_contents_as_one_list():
    rows = _rows(_snap((IRRD,)))
    assert _contents(rows["arin-irrd4-image"], "2026.12.1") == [
        ("Python", "3.12.16", False),
        ("Debian", "12", True),
        ("IRRd", "4.2.9", False),
    ]
    # The base's own row (python under arin-irrd4) lists only the contents from the base.
    assert _contents(rows["python-image"], "3.12.16-slim") == [
        ("Python", "3.12.16", False),
        ("Debian", "12", True),
    ]


def test_a_charts_images_contents():
    rows = _rows(_rrdp_snap())
    assert _contents(rows["nginx-image"]) == [("nginx", "1.29.0", False)]
    assert rows["rrdp"].installations[0].contents == []


# --- The content that sets an image's support band ---


def test_support_from_eol():
    s = _snap((POSTGRES,))
    (b,) = s.services[0].instances[0].base_images
    assert (b.support_ends_band, b.support_from) == ("red", "Debian 11")
    row = _rows(s)["postgres-image"]
    assert row.most_at_risk.support_from == "Debian 11"
    assert {u.installation.support_from for u in row.installations} == {"Debian 11"}


def test_support_from_no_end_yet_and_unknown():
    ev = EvidenceIndex(
        lifecycle={
            **EV.lifecycle,
            "python": [lifecycle("python", "3.12", is_supported=True)],
            "debian": [lifecycle("debian", "12", date(2028, 6, 10), is_supported=True)],
        }
    )
    (b,) = _snap((PY,), ev).services[0].instances[0].base_images
    assert (b.support_ends_band, b.support_from) == ("open", "Python 3.12.16")
    # Unknown: the first content with no date (Python has no lifecycle evidence).
    (b,) = _snap((PY,)).services[0].instances[0].base_images
    assert (b.support_ends_band, b.support_from) == ("gray", "Python 3.12.16")


def test_a_custom_builds_base_names_its_own_content():
    s = _snap((IRRD,))
    b = next(b for b in s.services[0].instances[0].base_images if b.tag == "2026.12.1")
    # IRRd 4.2 is past its end: the build's band is red, from the added software.
    assert (b.support_ends_band, b.support_from) == ("red", "IRRd 4.2.9")
    assert b.base is not None
    assert (b.base.support_ends_band, b.base.support_from) == ("gray", "Python 3.12.16")
    row = _rows(s)["python-image"]
    got = {
        (u.installation.recorded_version, u.installation.support_from) for u in row.installations
    }
    assert got == {("3.12.16-slim", "Python 3.12.16"), ("3.12.15-slim", "Python 3.12.15")}
