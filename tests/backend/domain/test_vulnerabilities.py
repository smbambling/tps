"""D-89 (M77): the Vulnerabilities page's scope, CPE mapping, kept set, CVSS pick and order."""

from datetime import UTC, date, datetime

import pytest
from report_fixtures import platform, snap
from test_service_builds import EV, HOST, PRODUCTS_D73, irrd_service
from test_software_sections import PY

from tps.domain import report
from tps.domain import vulnerabilities as v
from tps.schemas.vulnerabilities import (
    CpeEntry,
    CpeRange,
    CvssScore,
    KevEntry,
    NvdCve,
    ProductReadResult,
    Severity,
    VulnerabilityRecord,
    VulnerabilityRun,
)

ON = date(2026, 12, 31)
READ_AT = datetime(2026, 12, 31, 12, tzinfo=UTC)


BIND_RANGE = CpeRange(criteria="cpe:2.3:a:isc:bind:*:*:*:*:*:*:*:*", end_excluding="9.18.28")


def _cve(cve_id, published, *scores, status="Analyzed", ranges=(BIND_RANGE,)):
    return NvdCve(
        cve_id=cve_id,
        published=published,
        status=status,
        scores=[CvssScore(version=ver, score=s, primary=p) for ver, s, p in scores],
        ranges=list(ranges),
    )


def _kev(cve_id, added=date(2016, 1, 5)):
    return KevEntry(cve_id=cve_id, date_added=added)


# --- 1. Scope ---


def test_scope_is_software_that_runs_contents_of_images_included():
    s = snap(
        [HOST, platform("spare")],
        [irrd_service(containers=(PY,))],
        evidence=EV,
        products=PRODUCTS_D73,
    )
    rows = report.software_rows(s, team_id=None)
    scope = {p.product_id: p for p in v.in_scope(rows)}
    # Python only runs inside the python image; Debian is the host's OS and inside the image.
    assert "python" in scope
    assert scope["debian"].platforms == ("VM-HOST",)
    assert scope["debian"].services == ("IRRD",)
    assert scope["debian"].operating_system
    # The image product itself is not looked up; a catalog product nothing runs is out.
    assert "python-image" not in scope
    assert {r.product_id for r in rows} >= set(scope)
    in_catalog = {p.product_id for p in PRODUCTS_D73}
    unused = in_catalog - {r.product_id for r in rows}
    assert unused and not unused & set(scope)
    assert v.outside_scope(["python", "nope", "python-image", "nope"], set(scope)) == [
        "nope",
        "python-image",
    ]


# --- 2. Mapping ---


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("isc:bind", "isc:bind"),
        (" ISC:BIND ", "isc:bind"),
        ("cpe:2.3:a:isc:bind:9.18.0:*:*:*:*:*:*:*", "isc:bind"),
        ("cpe:2.3:o:centos:centos", "centos:centos"),
        ("redhat:openshift_container_platform", "redhat:openshift_container_platform"),
        ("f5:nginx_open_source", "f5:nginx_open_source"),
    ],
)
def test_parse_cpe_keeps_vendor_and_product(text, want):
    assert v.parse_cpe(text) == want


@pytest.mark.parametrize(
    "text",
    [
        "bind",
        "isc:bind:9.18",
        "isc:*",
        ":bind",
        "cpe:/a:isc:bind",
        "cpe:2.3:x:isc:bind",
        "is c:bind",
    ],
)
def test_parse_cpe_rejects_bad_formats(text):
    with pytest.raises(v.InvalidCpe):
        v.parse_cpe(text)


def test_an_operating_system_queries_o():
    assert v.match_string("centos:centos", True) == "cpe:2.3:o:centos:centos:*"
    assert v.match_string("isc:bind", False) == "cpe:2.3:a:isc:bind:*"


def test_cpe_candidates_group_and_rank():
    entries = [
        CpeEntry(cpe_name="cpe:2.3:a:isc:bind:9.18.0:*:*:*:*:*:*:*", title="ISC BIND 9.18.0"),
        CpeEntry(cpe_name="cpe:2.3:a:isc:bind:9.20.1:*:*:*:*:*:*:*", title="ISC BIND 9.20.1"),
        CpeEntry(
            cpe_name="cpe:2.3:a:martin_nagy:bind-dyndb-ldap:1.0:*:*:*:*:*:*:*",
            title="bind-dyndb-ldap 1.0",
        ),
    ]
    got = v.cpe_candidates(entries, "BIND")
    assert [(c.cpe, c.entries, c.exact) for c in got] == [
        ("isc:bind", 2, True),
        ("martin_nagy:bind-dyndb-ldap", 1, False),
    ]
    assert got[0].title == "ISC BIND"


def test_cpe_candidates_exact_by_vendor_and_product_from_either_name():
    # "RHEL" names nothing exactly; its purpose "Red Hat Enterprise Linux" does.
    entries = [
        CpeEntry(cpe_name="cpe:2.3:a:redhat:rhel_extras:6:*:*:*:*:*:*:*", title="Red Hat Extras 6"),
        CpeEntry(cpe_name="cpe:2.3:a:redhat:rhel_extras:7:*:*:*:*:*:*:*", title="Red Hat Extras 7"),
        CpeEntry(
            cpe_name="cpe:2.3:o:redhat:enterprise_linux:9.0:*:*:*:*:*:*:*",
            title="Red Hat Enterprise Linux 9.0",
        ),
        # The same entry from the second search counts once.
        CpeEntry(
            cpe_name="cpe:2.3:o:redhat:enterprise_linux:9.0:*:*:*:*:*:*:*",
            title="Red Hat Enterprise Linux 9.0",
        ),
    ]
    got = v.cpe_candidates(entries, ["RHEL", "Red Hat Enterprise Linux"])
    assert [(c.cpe, c.entries, c.exact) for c in got] == [
        ("redhat:enterprise_linux", 1, True),
        ("redhat:rhel_extras", 2, False),
    ]


# --- 3, 4. The kept set ---


def test_window_is_twelve_calendar_months():
    assert v.window_start(date(2026, 12, 31)) == date(2025, 12, 31)
    assert v.window_start(date(2028, 2, 29)) == date(2027, 2, 28)


def test_best_score_is_the_highest_v4_or_v3_from_nvd_or_the_cna():
    # CVE-2026-3593 (BIND): the CNA scored 7.4, NVD 9.8.
    best = v.best_score(
        [
            CvssScore(version="3.1", score=7.4, source="security-officer@isc.org"),
            CvssScore(version="3.1", score=9.8, source="nvd@nist.gov", primary=True),
        ]
    )
    assert best is not None and best.score == 9.8
    assert v.severity(9.8) is Severity.CRITICAL and v.severity(7.0) is Severity.HIGH
    assert v.severity(6.9) is Severity.MEDIUM and v.severity(0) is None
    # CVSS v2 alone is no score.
    assert v.best_score([CvssScore(version="2.0", score=10.0)]) is None


def test_keep_window_floor_kev_and_not_yet_scored():
    cves = [
        _cve("CVE-2015-5477", date(2015, 7, 29), ("3.1", 7.5, False)),  # old, in KEV: kept
        _cve("CVE-2016-1", date(2016, 1, 1), ("3.1", 9.8, True)),  # old High: dropped
        _cve("CVE-2026-1", date(2026, 7, 22), ("3.1", 8.6, False)),  # kept
        _cve("CVE-2026-2", date(2026, 7, 22), ("3.1", 6.5, False)),  # Medium: dropped
        _cve("CVE-2026-3", date(2026, 11, 2)),  # unscored, not in KEV: counted
        _cve("CVE-2026-4", date(2026, 11, 2)),  # unscored, in KEV: kept
        _cve("CVE-2010-1", date(2010, 1, 1)),  # unscored and old: neither
        _cve("CVE-2026-5", date(2026, 3, 1), ("4.0", 9.3, True), status="Rejected"),
    ]
    kept = v.keep(
        cves, {"CVE-2015-5477": _kev("CVE-2015-5477"), "CVE-2026-4": _kev("CVE-2026-4")}, ON
    )
    assert [c.cve_id for c in kept.cves] == ["CVE-2015-5477", "CVE-2026-1", "CVE-2026-4"]
    assert kept.not_yet_scored == 1


def test_a_cve_where_the_product_is_only_the_platform_is_dropped():
    # CVE-2026-18169: IBM FTM "for Red Hat OpenShift"; OpenShift is a non-vulnerable match.
    cves = [
        _cve("CVE-2026-18169", date(2026, 9, 22), ("3.1", 9.9, False), ranges=()),
        _cve("CVE-2026-1", date(2026, 9, 22), ("3.1", 9.9, False)),
        _cve("CVE-2023-2", date(2023, 10, 10), ranges=()),  # in KEV, still not the product's
        _cve("CVE-2026-3", date(2026, 11, 2), ranges=()),  # unscored: not counted either
    ]
    kept = v.keep(cves, {"CVE-2023-2": _kev("CVE-2023-2")}, ON)
    assert [c.cve_id for c in kept.cves] == ["CVE-2026-1"] and kept.not_yet_scored == 0


def test_affected_ranges_as_text():
    ranges = [
        CpeRange(
            criteria="cpe:2.3:a:isc:bind:*:*:*:*:-:*:*:*",
            start_including="9.11.0",
            end_including="9.18.50",
        ),
        CpeRange(
            criteria="cpe:2.3:a:isc:bind:*:*:*:*:supported_preview:*:*:*",
            start_including="9.11.3",
            end_excluding="9.18.51",
        ),
        CpeRange(criteria="cpe:2.3:a:isc:bind:9.16.1:s1:*:*:*:*:*:*"),
        CpeRange(criteria="cpe:2.3:a:isc:bind:*:*:*:*:*:*:*:*"),
        CpeRange(criteria="cpe:2.3:a:isc:bind:*:*:*:*:*:*:*:*"),
    ]
    assert v.affected(ranges) == [
        "from 9.11.0 through 9.18.50",
        "from 9.11.3 before 9.18.51 (supported preview)",
        "9.16.1 s1",
        "all versions",
    ]


# --- 6. Rows and order ---


def _rec(cve_id, published, score=None, kev=False):
    return VulnerabilityRecord(
        cve_id=cve_id,
        url=f"{v.NVD_CVE_PAGE}{cve_id}",
        published=published,
        score=CvssScore(version="3.1", score=score) if score else None,
        severity=v.severity(score) if score else None,
        kev=_kev(cve_id) if kev else None,
    )


def _scoped(pid, name):
    return v.ScopedProduct(pid, name, False, ("IRRD",), ())


def test_rows_order_kev_first_then_score_then_newest_and_not_checked():
    scope = [_scoped(p, p.upper()) for p in ("bind", "nginx", "grafana", "irrd", "never")]
    cpes = {"bind": "isc:bind", "nginx": "f5:nginx", "grafana": "grafana:grafana", "never": "x:y"}
    records = {
        "bind": [
            _rec("CVE-2026-1", date(2026, 7, 22), 7.5),
            _rec("CVE-2026-2", date(2026, 5, 20), 9.8),
            _rec("CVE-2015-5477", date(2015, 7, 29), 7.5, kev=True),
        ],
        "nginx": [_rec("CVE-2026-9", date(2026, 10, 14), 9.8)],
        "grafana": [_rec("CVE-2026-8", date(2026, 3, 1), 9.8)],
    }
    reads = {
        pid: v.ProductRead(cpe=cpes[pid], read_at=READ_AT, not_yet_scored=0)
        for pid in ("bind", "nginx", "grafana")
    }
    rows, not_checked = v.rows(scope, cpes, records, reads, None)
    assert [r.product_id for r in rows] == ["bind", "nginx", "grafana", "never"]
    bind = rows[0]
    assert [c.cve_id for c in bind.cves] == ["CVE-2015-5477", "CVE-2026-2", "CVE-2026-1"]
    assert (bind.advisory_count, bind.exploited_count, bind.critical_count) == (3, 1, 1)
    assert (bind.highest_score, bind.highest_severity) == (9.8, Severity.CRITICAL)
    assert bind.newest == date(2026, 7, 22)
    assert rows[-1].read_at is None and rows[-1].advisory_count == 0
    assert [n.product_id for n in not_checked] == ["irrd"]


def test_a_read_for_another_cpe_no_longer_applies_and_failures_show():
    scope = [_scoped("bind", "BIND")]
    records = {"bind": [_rec("CVE-2026-1", date(2026, 7, 22), 7.5)]}
    reads = {"bind": v.ProductRead(cpe="isc:bind", read_at=READ_AT, not_yet_scored=2)}
    run = VulnerabilityRun(
        run_id="r",
        started_at=READ_AT,
        created_by="u",
        status="done",
        total=1,
        results=[
            ProductReadResult(
                product_id="bind", display_name="BIND", status="failed", message="HTTP 503"
            )
        ],
    )
    rows, _ = v.rows(scope, {"bind": "isc:bind"}, records, reads, run)
    assert rows[0].not_yet_scored == 2 and rows[0].failed == "HTTP 503"
    rows, _ = v.rows(scope, {"bind": "isc:bind9"}, records, reads, None)
    assert rows[0].read_at is None and rows[0].cves == []


def test_view_search_and_chips():
    scope = [_scoped("bind", "BIND"), _scoped("nginx", "nginx"), _scoped("irrd", "IRRd")]
    cpes = {"bind": "isc:bind", "nginx": "f5:nginx"}
    records = {
        "bind": [_rec("CVE-2015-5477", date(2015, 7, 29), 7.5, kev=True)],
        "nginx": [_rec("CVE-2026-9", date(2026, 10, 14), 9.8)],
    }
    reads = {p: v.ProductRead(cpe=c, read_at=READ_AT, not_yet_scored=0) for p, c in cpes.items()}
    full = v.view(scope, cpes, records, reads, None)
    assert (full.mapped_count, full.in_scope, full.exploited_rows, full.critical_rows) == (
        2,
        3,
        1,
        1,
    )
    assert full.window_months == 12 and full.floor is Severity.HIGH
    assert [
        r.product_id for r in v.view(scope, cpes, records, reads, None, exploited=True).rows
    ] == ["bind"]
    assert [
        r.product_id for r in v.view(scope, cpes, records, reads, None, critical=True).rows
    ] == ["nginx"]
    found = v.view(scope, cpes, records, reads, None, q="cve-2015")
    assert [r.product_id for r in found.rows] == ["bind"] and found.not_checked == []
    assert [
        n.product_id for n in v.view(scope, cpes, records, reads, None, q="irrd").not_checked
    ] == ["irrd"]
