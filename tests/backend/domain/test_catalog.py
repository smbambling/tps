from datetime import UTC, datetime

from report_fixtures import inst, platform, product, snap

from tps.domain import catalog
from tps.schemas.evidence import RefreshRun, SourceResult

NOW = datetime(2026, 6, 1, tzinfo=UTC)


def run(*results):
    return RefreshRun(
        run_id="r",
        started_at=NOW,
        finished_at=NOW,
        created_by="u",
        results=list(results),
    )


def res(source, pids, ok=True, message=None, advisory=None, kind="lifecycle"):
    return SourceResult(
        source=source,
        kind=kind,
        product_ids=pids,
        ok=ok,
        message=message,
        advisory=advisory,
    )


PRODUCTS = [
    product("rhel", "RHEL", lifecycle_source="endoflife:rhel"),
    product("nginx", "nginx", release_source="github:nginx/nginx"),
    product("k3s", "K3s", release_source="k3s-channels"),
    product("postgresql", "PostgreSQL"),
]


def test_summary_usage_sources_and_refresh_status():
    s = snap(
        [
            platform("a", [inst("os", "rhel", "9.4")]),
            platform("b", [inst("os", "rhel", "8")]),
        ]
    )
    r = run(
        res("endoflife:rhel", ["rhel"]),
        res(
            "github:nginx/nginx",
            ["nginx"],
            ok=False,
            message="rate limit",
            kind="release",
        ),
    )
    rows = {e.product_id: e for e in catalog.summary(PRODUCTS, s, r)}
    assert [e.display_name for e in catalog.summary(PRODUCTS, s, r)] == [
        "K3s",
        "nginx",
        "PostgreSQL",
        "RHEL",
    ]
    assert rows["rhel"].usage_count == 2 and rows["rhel"].refresh == "ok"
    assert rows["rhel"].lifecycle_source == "endoflife.date (rhel)"
    assert (rows["nginx"].refresh, rows["nginx"].refresh_message) == (
        "failed",
        "rate limit",
    )
    assert rows["k3s"].refresh == "not_refreshed"  # configured after the last run
    assert (
        rows["postgresql"].refresh == "no_sources"
        and rows["postgresql"].usage_count == 0
    )


def test_advisory_and_never_refreshed():
    s = snap()
    r = run(res("github:nginx/nginx", ["nginx"], advisory="prefer endoflife:nginx"))
    rows = {e.product_id: e for e in catalog.summary(PRODUCTS, s, r)}
    assert rows["nginx"].refresh == "advisory"
    assert {e.refresh for e in catalog.summary(PRODUCTS, s, None)} == {
        "not_refreshed",
        "no_sources",
    }


def test_a_container_image_reads_from_its_contents_never_no_sources():
    image = product(
        "python-image", "python", "image", image_repository="docker.io/library/python"
    )
    (row,) = catalog.summary([image], snap(), None)
    assert (row.refresh, row.package_type) == ("from_contents", "image")
