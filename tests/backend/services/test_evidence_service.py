import httpx
import pytest
from sqlalchemy import func, select, text

from evidence_recorded import ROUTES, recorded
from tps.auth import get_current_user
from tps.db.models import EvidenceRecordRow
from tps.reporting import snapshot_builder
from tps.services import evidence
from tps.services.evidence import RefreshInProgress


@pytest.fixture
def upstream(monkeypatch):
    """Point the refresh at recorded responses; returns the mutable route table."""
    routes = dict(ROUTES)
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=recorded(routes))
    )
    return routes


@pytest.fixture
def catalog(save):
    save("team", "ops", {"team_id": "ops", "display_name": "Ops"})
    save(
        "software_product",
        "rhel",
        {
            "product_id": "rhel",
            "display_name": "RHEL",
            "purpose": "os",
            "lifecycle_source": "endoflife:rhel",
            "release_source": "endoflife:rhel",
        },
    )
    save(
        "software_product",
        "k3s",
        {
            "product_id": "k3s",
            "display_name": "K3s",
            "purpose": "k8s",
            "lifecycle_source": "rgs:rke2-k3s",
            "release_source": "k3s-channels",
        },
    )
    save(
        "platform",
        "edge-vm",
        {
            "platform_id": "edge-vm",
            "display_name": "Edge",
            "category": "vm",
            "platform_model": "layered",
            "team_id": "ops",
            "installations": [
                {
                    "installation_id": "os",
                    "product_id": "rhel",
                    "recorded_version": "8.4",
                    "is_os_layer": True,
                },
                {"installation_id": "k3s", "product_id": "k3s", "recorded_version": "v1.30.4+k3s1"},
            ],
        },
    )
    return save


def _count(db, **where) -> int:
    stmt = select(func.count()).select_from(EvidenceRecordRow)
    for k, v in where.items():
        stmt = stmt.where(getattr(EvidenceRecordRow, k) == v)
    return db.scalar(stmt)


def test_refresh_stores_evidence_and_rebuilds_snapshot(db, catalog, upstream):
    run = evidence.refresh(db, get_current_user())
    assert run.failed_count == 0
    assert {(r.kind, r.source) for r in run.results} == {
        ("lifecycle", "endoflife:rhel"),
        ("release", "endoflife:rhel"),
        ("lifecycle", "rgs:rke2-k3s"),
        ("lifecycle", "kubernetes-fallback"),
        ("release", "k3s-channels"),
    }
    snap = snapshot_builder.load(db)
    assert snap.evidence_refreshed_at == run.finished_at
    by_id = {i.installation_id: i for i in snap.platforms[0].installations}
    assert by_id["os"].lifecycle_provider == "endoflife.date"
    assert (by_id["os"].update_to, by_id["os"].release_provider) == ("8.10", "endoflife.date")
    assert by_id["k3s"].lifecycle_provider == "Rancher Government"
    assert by_id["k3s"].update_to == "v1.30.14+k3s2"


def test_failed_source_keeps_previous_evidence(db, catalog, upstream):
    evidence.refresh(db, get_current_user())
    before = _count(db, source="rgs:rke2-k3s")
    assert before > 0
    del upstream["https://ranchergovernment.com/product-lifecycle-dates"]
    run = evidence.refresh(db, get_current_user())
    failed = [r for r in run.results if not r.ok]
    assert [(r.source, r.product_ids) for r in failed] == [("rgs:rke2-k3s", ["k3s"])]
    assert "HTTP 404" in failed[0].message
    assert _count(db, source="rgs:rke2-k3s") == before
    assert evidence.last_run(db).failed_count == 1


def test_changed_source_drops_old_evidence(db, catalog, upstream):
    evidence.refresh(db, get_current_user())
    rhel = {
        "product_id": "rhel",
        "display_name": "RHEL",
        "purpose": "os",
        "lifecycle_source": "manual",
        "manual_lifecycle": [{"version_line": "8", "support_end_date": "2020-01-01"}],
    }
    catalog("software_product", "rhel", rhel, base=1)
    evidence.refresh(db, get_current_user())
    assert _count(db, product_id="rhel") == 0
    os = snapshot_builder.load(db).platforms[0].installations
    os = next(i for i in os if i.installation_id == "os")
    assert (os.lifecycle_provider, os.lifecycle_status) == ("Manual", "eol")


def test_concurrent_refresh_is_409(db, db_engine, catalog, upstream):
    with db_engine.connect() as other:
        other.execute(text("SELECT pg_advisory_lock(:k)"), {"k": evidence._LOCK_KEY})
        try:
            with pytest.raises(RefreshInProgress):
                evidence.refresh(db, get_current_user())
        finally:
            other.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": evidence._LOCK_KEY})


def test_repository_source_listed_on_endoflife_gets_an_advisory(db, catalog, upstream):
    catalog(
        "software_product",
        "prometheus",
        {
            "product_id": "prometheus",
            "display_name": "Prometheus",
            "purpose": "metrics",
            "release_source": "github:prometheus/prometheus",
        },
    )
    upstream["https://api.github.com/repos/prometheus/prometheus/releases?per_page=100&page=1"] = (
        "github_k3s_releases.json"
    )
    run = evidence.refresh(db, get_current_user())
    advised = [(r.source, r.advisory) for r in run.results if r.advisory]
    assert len(advised) == 1 and advised[0][0] == "github:prometheus/prometheus"
    assert "prefer endoflife:prometheus" in advised[0][1]
    assert run.advisory_count == 1 and evidence.last_run(db).advisory_count == 1


def test_no_product_list_fetch_without_repository_sources(db, catalog, upstream):
    del upstream["https://endoflife.date/api/v1/products"]  # would 404 if fetched
    run = evidence.refresh(db, get_current_user())
    assert run.advisory_count == 0 and run.failed_count == 0


def test_github_quota_out_reads_the_feed_and_notes_it(db, catalog, monkeypatch):
    catalog(
        "software_product",
        "exporter",
        {
            "product_id": "exporter",
            "display_name": "Exporter",
            "purpose": "metrics",
            "release_source": "github:prometheus/prometheus",
        },
    )
    inner = recorded()
    limited = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1798120800"}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/repos/prometheus/"):
            return httpx.Response(403, headers=limited)
        return inner.handle_request(request)

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(evidence, "make_client", lambda: httpx.AsyncClient(transport=transport))
    run = evidence.refresh(db, get_current_user())
    [res] = [r for r in run.results if r.source == "github:prometheus/prometheus"]
    assert res.ok and res.item_count > 0
    assert res.note and "releases feed" in res.note and "GITHUB_TOKEN" in res.note
    assert all(r.note is None for r in run.results if r is not res)


def test_deprecated_artifacthub_chart_is_a_catalog_fact(db, catalog, monkeypatch):
    from tps.domain import catalog as catalog_domain

    catalog(
        "software_product",
        "kps",
        {
            "product_id": "kps",
            "display_name": "kube-prometheus-stack",
            "purpose": "monitoring",
            "package_type": "helm-chart",
            "release_source": "artifacthub:prometheus-community/kube-prometheus-stack",
        },
    )
    inner = recorded()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "artifacthub.io":
            body = {"deprecated": True, "available_versions": [{"version": "1.0.0", "ts": 1}]}
            return httpx.Response(200, json=body)
        return inner.handle_request(request)

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(evidence, "make_client", lambda: httpx.AsyncClient(transport=transport))
    run = evidence.refresh(db, get_current_user())
    products = evidence.inventory.list_records(db, "software_product")
    rows = catalog_domain.summary(products, snapshot_builder.load(db), run)
    kps = next(r for r in rows if r.product_id == "kps")
    assert kps.chart_deprecated
    assert kps.chart_page_url == (
        "https://artifacthub.io/packages/helm/prometheus-community/kube-prometheus-stack"
    )
    assert not next(r for r in rows if r.product_id == "rhel").chart_deprecated
