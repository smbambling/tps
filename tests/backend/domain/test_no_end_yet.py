"""D-79: No end yet, an active line with no support end (endoflife.date `eol: false`)."""

from datetime import date

from report_fixtures import TODAY, inst, lifecycle, platform, service, snap

from tps.domain import home, policy, report, support_roadmap
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.common import SupportEndsBand as B

OPEN_130 = lifecycle("nginx", "1.30", is_supported=True)


def _platform(*lcs, **kw):
    s = snap(
        [
            platform(
                "web",
                [inst("n", "nginx", "1.30.9", **kw)],
                assessment={"business_criticality": "high"},
            )
        ],
        evidence=EvidenceIndex(lifecycle={"nginx": list(lcs)}),
    )
    return s, s.platforms[0].installations[0]


def test_nginx_1_30_eol_false_is_no_end_yet():
    s, i = _platform(OPEN_130)
    assert (i.lifecycle_status, i.support_ends_band, i.support_end_date) == (
        "supported",
        "open",
        None,
    )
    assert i.support_note == "endoflife.date lists no end date for 1.30."
    assert report.finding_code(i) is None
    p = s.platforms[0]
    assert p.support_ends_band == "open" and p.unknown_evidence_count == 0
    # Out of the Unknown card; its own Risk by criticality column after Unknown.
    cards = {
        c.status: c.count
        for c in report.platforms_view(s, team_id=None, page=1, page_size=50).summary
    }
    assert cards["gray"] == 0
    (high,) = [r for r in home.risk_by_criticality(s.platforms, s.services) if r.count]
    assert [(c.band, c.count) for c in high.cells][:3] == [("open", 1), ("green", 0), ("gray", 0)]
    assert report.installation_rollup(p.installations).open_count == 1
    # Risk by criticality's link filters the list to it.
    shown = report.platforms_view(s, team_id=None, page=1, page_size=50, status="open")
    assert [r.platform_id for r in shown.rows] == ["web"]


def test_a_date_from_any_rule_wins():
    _, i = _platform(lifecycle("nginx", "1.30", date(2027, 6, 1), is_supported=True))
    assert (i.support_ends_band, i.support_note) == ("green", None)


def test_no_evidence_or_a_stale_chart_context_stays_gray():
    assert _platform()[1].support_ends_band == "gray"
    _, stale = _platform(OPEN_130, evidence_validity="stale-chart-context")
    assert stale.support_ends_band == "gray" and stale.support_note is None


def test_severity_and_rollups():
    assert policy.worst_support_ends_band([B.OPEN, B.GREEN]) == B.OPEN
    assert policy.worst_support_ends_band([B.OPEN, B.GRAY]) == B.GRAY
    assert policy.worst_support_ends_band([B.AMBER, B.OPEN]) == B.AMBER
    assert (
        policy.support_ends_band(
            assessment_date=TODAY,
            support_end_date=None,
            evidence_validity="valid",
            open_ended=True,
        )
        == B.OPEN
    )


def test_the_support_roadmap_and_glance_leave_it_out():
    s, _ = _platform(OPEN_130)
    rows = support_roadmap.platform_rows(
        s.platforms, set(), TODAY, support_roadmap.quarters(TODAY)[0]
    )
    assert all(r.no_date_count == 0 and not support_roadmap.ahead(r) for r in rows)
    tiles = support_roadmap.glance(s, team_id=None)
    assert all(t.record_count == 0 for t in tiles)


def test_exposure_panels_read_no_end_yet_as_supported():
    """D-100: an active line is no risk to the service; its own band keeps No end yet."""
    s = snap(
        [platform("vm", [inst("os", "rhel", "9.4", is_os_layer=True)])],
        [
            service(
                "rrdp",
                {"p": [inst("n", "nginx", "1.30.9"), inst("os", "rhel", "9.4")]},
                [("rrdp-a", "vm", "p")],
                customer_facing="yes",
            )
        ],
        evidence=EvidenceIndex(
            lifecycle={
                "nginx": [OPEN_130],
                "rhel": [lifecycle("rhel", "9", date(2032, 5, 31), is_supported=True)],
            }
        ),
    )
    (row,) = home.home_view(s, team_id=None).customer_facing.rows
    assert row.support_ends_band == "open"
    assert (row.support_shown_band, row.support_shown_count) == ("green", 2)
    assert sorted(v.support_ends_band for v in row.versions) == ["green", "open"]
