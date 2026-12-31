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
    assert rows["postgresql"].refresh == "no_sources" and rows["postgresql"].usage_count == 0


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
    image = product("python-image", "python", "image", image_repository="docker.io/library/python")
    (row,) = catalog.summary([image], snap(), None)
    assert (row.refresh, row.package_type) == ("from_contents", "image")


def test_d87_section_columns_per_kind():
    from tps.schemas.inventory import ChartVersion, ImageBuild

    bind9 = product(
        "bind9-image",
        "bind9",
        "image",
        image_repository="docker.io/internetsystemsconsortium/bind9",
        builds=[
            ImageBuild(tag="9.18", digest="sha256:" + "a" * 64),
            ImageBuild(tag="9.18", digest="sha256:" + "b" * 64),
        ],
    )
    rrdp = product(
        "rrdp-chart",
        "RRDP",
        "helm-chart",
        image_source="custom",
        chart_versions=[ChartVersion(version="1.0.3"), ChartVersion(version="1.0.4")],
    )
    kps = product(
        "kps",
        "kube-prometheus-stack",
        "helm-chart",
        release_source="artifacthub:prometheus-community/kube-prometheus-stack",
    )
    repo = product(
        "grafana",
        "Grafana",
        "helm-chart",
        chart_repo_url="https://grafana.github.io/helm-charts",
        chart_name="grafana",
    )
    sw = product("nginx", "nginx", release_source="github:nginx/nginx")
    rows = {e.product_id: e for e in catalog.summary([bind9, rrdp, kps, repo, sw], snap(), None)}
    img = rows["bind9-image"]
    assert (img.image_source, img.image_repository, img.build_count) == (
        "external",
        "docker.io/internetsystemsconsortium/bind9",
        2,  # D-86: two copies of 9.18 count two builds
    )
    assert (img.chart_source, img.chart_reference, img.version_count) == (None, None, 0)
    chart = rows["rrdp-chart"]
    assert (chart.chart_source, chart.chart_reference, chart.version_count) == ("custom", None, 2)
    assert chart.image_source is None and chart.build_count == 0
    assert rows["kps"].chart_reference == "Artifact Hub prometheus-community/kube-prometheus-stack"
    assert rows["grafana"].chart_reference == "grafana in https://grafana.github.io/helm-charts"
    s = rows["nginx"]
    assert (s.image_source, s.image_repository, s.build_count) == (None, None, 0)
    assert (s.chart_source, s.chart_reference, s.version_count) == (None, None, 0)
