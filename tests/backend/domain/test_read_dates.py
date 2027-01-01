"""D-92 (M81): read dates, evidence kept from before the last refresh, a failed rebuild."""

from datetime import UTC, datetime

from report_fixtures import inst, platform, product, snap
from test_report_views import fixture
from test_vulnerability_counts import IRRD, STORED

from tps.domain import catalog, gaps, home, read_dates
from tps.domain import vulnerabilities as v
from tps.domain.read_dates import ProductName, StoredItem
from tps.schemas.evidence import RefreshRun, SourceResult
from tps.schemas.snapshot import BuildWarning
from tps.schemas.vulnerabilities import ProductReadResult, VulnerabilityRun

DEC_10 = datetime(2026, 12, 10, 8, tzinfo=UTC)
DEC_20 = datetime(2026, 12, 20, 8, tzinfo=UTC)
JAN_1 = datetime(2027, 1, 1, 9, tzinfo=UTC)
NAMES = {
    "rhel": ProductName("RHEL", "software"),
    "nginx": ProductName("nginx", "software"),
    "bind9": ProductName("bind9", "image"),
}


def _res(source, *pids, ok=True, kind="lifecycle", message=None, refreshed_at=None):
    return SourceResult(
        source=source,
        kind=kind,
        product_ids=list(pids),
        ok=ok,
        message=message,
        refreshed_at=refreshed_at,
    )


def _run(*results, at=JAN_1):
    return RefreshRun(
        run_id="r", started_at=at, finished_at=at, created_by="u", results=list(results)
    )


def test_a_failed_source_keeps_its_older_items_kept_from_their_read():
    run = _run(
        _res("endoflife:rhel", "rhel", ok=False, message="HTTP 503 from endoflife.date"),
        _res("github:nginx/nginx", "nginx", kind="release"),
    )
    stored = [
        StoredItem("rhel", "lifecycle", "endoflife:rhel", DEC_10),
        StoredItem("rhel", "lifecycle", "endoflife:rhel", DEC_20),
        StoredItem("nginx", "release", "github:nginx/nginx", JAN_1),
    ]
    kept = read_dates.kept_evidence(NAMES, run, stored)
    assert [(k.product_id, k.source, k.kept_from, k.failed_at, k.message) for k in kept] == [
        ("rhel", "endoflife:rhel", DEC_10, JAN_1, "HTTP 503 from endoflife.date")
    ]


def test_a_failed_source_never_read_keeps_nothing_and_an_ok_one_is_not_listed():
    run = _run(_res("endoflife:rhel", "rhel", ok=False), _res("github:nginx/nginx", "nginx"))
    stored = [StoredItem("nginx", "release", "github:nginx/nginx", DEC_10)]
    assert read_dates.kept_evidence(NAMES, run, stored) == []
    assert read_dates.kept_evidence(NAMES, None, stored) == []


def test_a_result_kept_from_an_earlier_run_compares_with_its_own_read():
    # M71: a refresh of other products carried rhel's failed result forward from Dec 20.
    run = _run(_res("endoflife:rhel", "rhel", ok=False, refreshed_at=DEC_20))
    stored = [StoredItem("rhel", "lifecycle", "endoflife:rhel", DEC_10)]
    kept = read_dates.kept_evidence(NAMES, run, stored)
    assert [(k.kept_from, k.failed_at) for k in kept] == [(DEC_10, DEC_20)]


def test_a_config_reading_is_stored_per_tag_and_reported_per_reference():
    run = _run(_res("dockerhub:isc/bind9", "bind9", ok=False, kind="config"))
    stored = [
        StoredItem("bind9", "config", "dockerhub:isc/bind9@9.18", DEC_10),
        StoredItem("bind9", "tags", "dockerhub:isc/bind9", DEC_10),
    ]
    kept = read_dates.kept_evidence(NAMES, run, stored)
    assert [(k.kind, k.source, k.package_type) for k in kept] == [
        ("config", "dockerhub:isc/bind9", "image")
    ]


def test_a_product_removed_from_the_catalog_is_left_out_and_order_is_oldest_first():
    run = _run(
        _res("kubernetes-fallback", "nginx", "gone", "rhel", ok=False),
    )
    stored = [
        StoredItem("nginx", "lifecycle", "kubernetes-fallback", DEC_20),
        StoredItem("rhel", "lifecycle", "kubernetes-fallback", DEC_10),
        StoredItem("gone", "lifecycle", "kubernetes-fallback", DEC_10),
    ]
    kept = read_dates.kept_evidence(NAMES, run, stored)
    assert [k.product_id for k in kept] == ["rhel", "nginx"]
    assert read_dates.kept_from(kept) == {"rhel": DEC_10, "nginx": DEC_20}


def test_the_catalog_shows_kept_from_on_a_failed_product_only():
    products = [
        product("rhel", "RHEL", lifecycle_source="endoflife:rhel"),
        product("nginx", "nginx", release_source="github:nginx/nginx"),
    ]
    run = _run(
        _res("endoflife:rhel", "rhel", ok=False, message="HTTP 503"),
        _res("github:nginx/nginx", "nginx", kind="release"),
    )
    kept = read_dates.kept_evidence(
        NAMES, run, [StoredItem("rhel", "lifecycle", "endoflife:rhel", DEC_10)]
    )
    s = snap([platform("a", [inst("os", "rhel", "9.4")])])
    rows = {e.product_id: e for e in catalog.summary(products, s, run, kept)}
    assert (rows["rhel"].refresh, rows["rhel"].kept_from) == ("failed", DEC_10)
    assert rows["nginx"].kept_from is None


def test_missing_data_lists_kept_evidence_and_the_search_narrows_it():
    run = _run(
        _res("endoflife:rhel", "rhel", ok=False),
        _res("github:nginx/nginx", "nginx", ok=False, kind="release"),
    )
    kept = read_dates.kept_evidence(
        NAMES,
        run,
        [
            StoredItem("rhel", "lifecycle", "endoflife:rhel", DEC_10),
            StoredItem("nginx", "release", "github:nginx/nginx", DEC_20),
        ],
    )
    s = fixture()
    view = gaps.missing_data_view(s, kept=kept).evidence_kept
    assert (view.count, view.total) == (2, 2)
    found = gaps.missing_data_view(s, q="github", kept=kept).evidence_kept
    assert (found.count, found.total, [k.product_id for k in found.items]) == (1, 2, ["nginx"])
    assert gaps.missing_data_view(s).evidence_kept.total == 0


def test_read_dates_name_each_source_and_a_failed_rebuild():
    vrun = VulnerabilityRun(
        run_id="v", started_at=DEC_20, finished_at=DEC_20, created_by="u", status="done", total=1
    )
    stored = v.Stored(STORED.scope, STORED.cpes, STORED.records, STORED.reads, vrun)
    d = read_dates.read_dates(
        evidence_run=_run(at=DEC_10), vulns=stored, jira_imported_at=JAN_1, build_warnings=()
    )
    assert (d.evidence, d.vulnerabilities, d.jira, d.rebuild_failed) == (
        DEC_10,
        DEC_20,
        JAN_1,
        False,
    )
    warned = read_dates.read_dates(
        evidence_run=None,
        vulns=None,
        jira_imported_at=None,
        build_warnings=[
            BuildWarning(at=DEC_10, message="first"),
            BuildWarning(at=DEC_20, message="Rebuild failed; showing the previous snapshot (x)"),
        ],
    )
    assert (warned.evidence, warned.vulnerabilities, warned.jira) == (None, None, None)
    assert warned.rebuild_failed
    assert warned.rebuild_warning == "Rebuild failed; showing the previous snapshot (x)"


def test_vulnerabilities_read_falls_back_to_the_latest_product_read_without_a_run():
    assert read_dates.vulnerabilities_read(STORED) == JAN_1
    assert read_dates.vulnerabilities_read(None) is None


def test_summary_carries_the_read_dates():
    d = read_dates.read_dates(
        evidence_run=_run(at=DEC_10), vulns=None, jira_imported_at=JAN_1, build_warnings=()
    )
    view = home.home_view(fixture(), team_id=None, read=d)
    assert (view.read_dates.evidence, view.read_dates.jira) == (DEC_10, JAN_1)


def test_cve_counts_note_a_product_whose_last_read_failed():
    vrun = VulnerabilityRun(
        run_id="v",
        started_at=JAN_1,
        finished_at=JAN_1,
        created_by="u",
        status="done",
        total=1,
        results=[
            ProductReadResult(
                product_id="python",
                display_name="Python",
                status="failed",
                message="NVD returned 503",
            )
        ],
    )
    stored = v.Stored(STORED.scope, STORED.cpes, STORED.records, STORED.reads, vrun)
    c = v.counts(stored, IRRD)
    assert [(f.display_name, f.message, f.kept_from) for f in c.failed] == [
        ("Python", "NVD returned 503", datetime(2027, 1, 1, 9, tzinfo=UTC))
    ]
    # The kept CVEs still count, as the page shows them.
    assert c.in_range == v.counts(STORED, IRRD).in_range
    assert v.counts(STORED, IRRD).failed == []
