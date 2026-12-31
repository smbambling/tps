import httpx
import pytest
from sqlalchemy import func, select, text

from evidence_recorded import ROUTES, recorded
from tps.auth import get_current_user
from tps.db.models import EvidenceRecordRow
from tps.reporting import snapshot_builder
from tps.services import evidence
from tps.services.evidence import RefreshInProgress, UnknownProducts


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
                {
                    "installation_id": "k3s",
                    "product_id": "k3s",
                    "recorded_version": "v1.30.4+k3s1",
                },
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
    assert (by_id["os"].update_to, by_id["os"].release_provider) == (
        "8.10",
        "endoflife.date",
    )
    assert by_id["k3s"].lifecycle_provider == "Rancher Government"
    # D-40: 1.30 support has ended (RGS / N−2), so the oldest supported line's newest counts.
    k3s = by_id["k3s"]
    assert (k3s.lifecycle_status, k3s.line_maintained) == ("eol", False)
    assert (k3s.update_to, k3s.latest_in_line) == ("v1.37.4+k3s1", "v1.30.14+k3s2")
    assert k3s.update_reason == (
        "Lifecycle: 1.30 support has ended; 1.37 is the oldest supported line, "
        "so 1.37.4+k3s1 is the update"
    )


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


def test_refresh_of_selected_products_fetches_only_theirs_and_keeps_the_rest(db, catalog, upstream):
    """M71: K3s keeps its evidence and its last outcome while only RHEL is refreshed."""
    first = evidence.refresh(db, get_current_user())
    k3s_rows = _count(db, product_id="k3s")
    assert k3s_rows > 0
    # K3s's sources would fail now: a scoped refresh of RHEL never asks them.
    del upstream["https://ranchergovernment.com/product-lifecycle-dates"]
    run = evidence.refresh(db, get_current_user(), ["rhel"])
    assert run.product_ids == ["rhel"]
    assert run.failed_count == 0
    fresh = {(r.kind, r.source) for r in run.results if r.refreshed_at is None}
    assert fresh == {("lifecycle", "endoflife:rhel"), ("release", "endoflife:rhel")}
    kept = [r for r in run.results if r.refreshed_at is not None]
    assert {r.source for r in kept} == {"rgs:rke2-k3s", "kubernetes-fallback", "k3s-channels"}
    assert all(r.product_ids == ["k3s"] and r.refreshed_at == first.finished_at for r in kept)
    assert _count(db, product_id="k3s") == k3s_rows
    stored = evidence.last_run(db)
    assert stored.product_ids == ["rhel"] and len(stored.results) == len(run.results)


def test_refresh_of_selected_products_leaves_other_products_unused_sources(db, catalog, upstream):
    """M71: only a refreshed product's evidence of sources it no longer uses is dropped."""
    evidence.refresh(db, get_current_user())
    rhel_rows = _count(db, product_id="rhel")
    catalog(
        "software_product",
        "rhel",
        {
            "product_id": "rhel",
            "display_name": "RHEL",
            "purpose": "os",
            "lifecycle_source": "manual",
            "manual_lifecycle": [{"version_line": "8", "support_end_date": "2020-01-01"}],
        },
        base=1,
    )
    evidence.refresh(db, get_current_user(), ["k3s"])
    assert _count(db, product_id="rhel") == rhel_rows  # dropped at RHEL's own next refresh
    evidence.refresh(db, get_current_user(), ["rhel"])
    assert _count(db, product_id="rhel") == 0


def test_refresh_of_a_product_not_in_the_catalog_is_refused(db, catalog, upstream):
    with pytest.raises(UnknownProducts, match="Not in the catalog: nope"):
        evidence.refresh(db, get_current_user(), ["rhel", "nope"])
    assert evidence.last_run(db) is None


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
            body = {
                "deprecated": True,
                "available_versions": [{"version": "1.0.0", "ts": 1}],
            }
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


KPS_KEY = "prometheus-community/kube-prometheus-stack"


def _monitoring(save, release_source: str, **chart_fields):
    save(
        "software_product",
        "prometheus",
        {
            "product_id": "prometheus",
            "display_name": "Prometheus",
            "purpose": "metrics",
            "release_source": "github:prometheus/prometheus",
        },
    )
    save(
        "software_product",
        "prometheus-image",
        {
            "product_id": "prometheus-image",
            "display_name": "prometheus",
            "purpose": "metrics",
            "package_type": "image",
            "image_repository": "quay.io/prometheus/prometheus",
            "builds": [
                {
                    "tag": "v3.17.0-distroless",
                    "contents": [{"product_id": "prometheus", "version": "3.17.0"}],
                }
            ],
        },
    )
    save(
        "software_product",
        "kps",
        {
            "product_id": "kps",
            "display_name": "kube-prometheus-stack",
            "purpose": "monitoring",
            "package_type": "helm-chart",
            "release_source": release_source,
            # D-76: the version's images are recorded once, in the catalog.
            "chart_versions": [
                {
                    "version": "96.9.5",
                    "images": [
                        {
                            "name": "prometheus",
                            "build": {
                                "product_id": "prometheus-image",
                                "tag": "v3.17.0-distroless",
                            },
                        }
                    ],
                }
            ],
            **chart_fields,
        },
    )
    save(
        "service",
        "mon",
        {
            "service_id": "mon",
            "display_name": "Monitoring",
            "team_id": "ops",
            "component_profiles": [
                {
                    "profile_id": "p",
                    "display_name": "p",
                    "installations": [],
                    "chart_installations": [
                        {
                            "chart_installation_id": "mon",
                            "product_id": "kps",
                            "chart_version": "96.9.5",
                            "release_name": "mon",
                            "namespace": "mon",
                        }
                    ],
                }
            ],
            "instances": [
                {
                    "instance_id": "sea",
                    "display_name": "SEA",
                    "hosting_platform_id": "edge-vm",
                    "component_profile_id": "p",
                }
            ],
        },
    )


def _prom(db):
    """The prometheus image the chart deploys (its version's default build, D-76)."""
    snap = snapshot_builder.load(db)
    return next(
        b for b in snap.services[0].instances[0].base_images if b.chart_image == "prometheus"
    )


def test_refresh_reads_the_newest_chart_and_components_follow_it(db, catalog, upstream):
    _monitoring(catalog, f"artifacthub:{KPS_KEY}")
    run = evidence.refresh(db, get_current_user())
    chart = next(r for r in run.results if r.kind == "chart")
    assert chart.ok and chart.item_count == 1 and chart.source == f"artifacthub:{KPS_KEY}"
    prom = _prom(db)
    assert prom.update_basis == "chart" and prom.update_to == "v3.18.0-distroless"
    assert prom.chart_version == "96.10.0" and prom.currency_band == "amber"
    assert prom.installation_id == "chart:mon:prometheus:prometheus-image:v3.17.0-distroless"
    repo = next(r for r in run.results if r.source == "github:prometheus/prometheus")
    assert "release-monitoring.org also tracks this (prometheus, anitya:6527)" in (
        repo.advisory or ""
    )


def test_helm_source_listed_on_artifacthub_gets_an_advisory(db, catalog, upstream):
    repo = "https://prometheus-community.github.io/helm-charts"
    _monitoring(catalog, "helm", chart_repo_url=repo, chart_name="kube-prometheus-stack")
    upstream[f"{repo}/index.yaml"] = "helm_index.yaml"
    run = evidence.refresh(db, get_current_user())
    chart = next(r for r in run.results if r.kind == "chart")
    assert f"prefer artifacthub:{KPS_KEY} over helm" in (chart.advisory or "")
    assert _prom(db).chart_version == "96.10.0"


def test_unlisted_chart_is_noted_and_its_images_keep_their_own_tags(db, catalog, upstream):
    _monitoring(
        catalog,
        "helm",
        chart_repo_url="https://charts.internal",
        chart_name="kube-prometheus-stack",
    )
    upstream["https://charts.internal/index.yaml"] = "helm_index.yaml"
    run = evidence.refresh(db, get_current_user())
    chart = next(r for r in run.results if r.kind == "chart")
    assert chart.ok and chart.item_count == 0 and "doesn't list" in (chart.note or "")
    prom = _prom(db)
    assert prom.currency_band == "gray" and prom.update_to is None


def test_find_sources_ranks_and_names_unreachable_providers(monkeypatch):
    from tps.schemas.inventory import SoftwareProductDraft

    routes = dict(ROUTES)
    monkeypatch.setattr(
        evidence, "make_client", lambda: httpx.AsyncClient(transport=recorded(routes))
    )
    evidence.clear_product_list_cache()
    draft = SoftwareProductDraft(product_id="prometheus", display_name="Prometheus", purpose="")
    got = evidence.find_source_candidates(draft)
    assert got.unavailable == []
    assert [c.provider for c in got.candidates][:3] == ["endoflife", "anitya", "anitya"]
    chart = draft.model_copy(
        update={"package_type": "helm-chart", "display_name": "kube-prometheus-stack"}
    )
    got = evidence.find_source_candidates(chart)
    assert got.candidates[0].release_source == f"artifacthub:{KPS_KEY}"
    evidence.clear_product_list_cache()


# --- D-72: registry tags for image products ---

_HUB_P1 = (
    "https://hub.docker.com/v2/namespaces/library/repositories/postgres/tags"
    "?name=trixie&page_size=100&page=1"
)


@pytest.fixture
def image_service(catalog):
    """D-73: a service running two external builds, one set each."""
    catalog(
        "software_product",
        "debian",
        {"product_id": "debian", "display_name": "Debian", "purpose": "os"},
    )
    for pid, name, repo, build in (
        (
            "postgres-image",
            "postgres",
            "docker.io/library/postgres",
            {
                "tag": "15.20-trixie",
                "digest": "sha256:old",
                "contents": [{"product_id": "debian", "version": "13", "distro": True}],
            },
        ),
        ("app-image", "app", "ghcr.io/owner/app", {"tag": "1.0-trixie"}),
    ):
        catalog(
            "software_product",
            pid,
            {
                "product_id": pid,
                "display_name": name,
                "purpose": "image",
                "package_type": "image",
                "image_repository": repo,
                "builds": [build],
            },
        )
    catalog(
        "service",
        "pg",
        {
            "service_id": "pg",
            "display_name": "PG",
            "team_id": "ops",
            "component_profiles": [
                {
                    "profile_id": "db",
                    "display_name": "db",
                    "containers": [
                        {
                            "name": "app",
                            "image": {
                                "product_id": "postgres-image",
                                "tag": "15.20-trixie",
                            },
                        }
                    ],
                },
                {
                    "profile_id": "app",
                    "display_name": "app",
                    "containers": [
                        {
                            "name": "app",
                            "image": {"product_id": "app-image", "tag": "1.0-trixie"},
                        }
                    ],
                },
            ],
            "instances": [
                {
                    "instance_id": "pg-db",
                    "display_name": "db",
                    "hosting_platform_id": "edge-vm",
                    "component_profile_id": "db",
                },
                {
                    "instance_id": "pg-app",
                    "display_name": "app",
                    "hosting_platform_id": "edge-vm",
                    "component_profile_id": "app",
                },
            ],
        },
    )
    return catalog


def _rows(db):
    (svc,) = [s for s in snapshot_builder.load(db).services if s.service_id == "pg"]
    return {i.instance_id: i.base_images[0] for i in svc.instances}


def test_refresh_fetches_image_tags_and_the_snapshot_compares_them(db, image_service, upstream):
    run = evidence.refresh(db, get_current_user())
    tags = [r for r in run.results if r.kind == "tags"]
    # M51b: ghcr.io is asked through the registry API; it wants a login, which is stored
    # as Tags not checked (the source answered, so it is no failure).
    assert [(r.source, r.product_ids, r.ok) for r in tags] == [
        ("dockerhub:library/postgres", ["postgres-image"], True),
        ("registry:ghcr.io/owner/app", ["app-image"], True),
    ]
    assert tags[1].note and tags[1].note.startswith("ghcr.io needs a login")
    assert _count(db, kind="tags", product_id="postgres-image") == 1
    rows = _rows(db)
    pg, app = rows["pg-db"], rows["pg-app"]
    # 15.20 is the newest -trixie tag in the 15 line; 19.0-trixie is the newest line.
    assert (pg.currency_band, pg.update_to, pg.newer_line_tag) == (
        "green",
        None,
        "19.0-trixie",
    )
    assert (
        pg.tag_provider == "Docker Hub" and pg.tags_url == "https://hub.docker.com/_/postgres/tags"
    )
    assert pg.rebuilt  # the recorded digest is not the tag's current one
    assert not pg.no_longer_rebuilt  # the official-images list still builds 15.20-trixie
    assert app.tags_not_checked == "ghcr.io needs a login to list owner/app's tags"


def test_a_changed_tag_line_is_not_checked_until_the_next_refresh(db, image_service, upstream):
    evidence.refresh(db, get_current_user())
    assert _rows(db)["pg-db"].tags_not_checked is None
    from tps.services import inventory

    prod = inventory.get_record(db, "software_product", "postgres-image")
    body = prod.model_dump(mode="json", exclude={"meta"})
    body["builds"].append(
        {
            "tag": "14.3-bullseye",
            "contents": [{"product_id": "debian", "version": "11"}],
        }
    )
    image_service("software_product", "postgres-image", body, base=prod.meta.revision)
    svc = inventory.get_record(db, "service", "pg")
    body = svc.model_dump(mode="json", exclude={"meta"})
    body["component_profiles"][0]["containers"][0]["image"]["tag"] = "14.3-bullseye"
    image_service("service", "pg", body, base=svc.meta.revision)
    assert _rows(db)["pg-db"].tags_not_checked == (
        "Docker Hub: the -bullseye tags weren't fetched yet; run Refresh evidence"
    )


def test_a_registry_429_is_a_failure_and_keeps_the_last_tags(db, image_service, upstream):
    evidence.refresh(db, get_current_user())
    before = _count(db, kind="tags")
    del upstream[_HUB_P1]  # unrecorded → 404; a 429 is checked below
    run = evidence.refresh(db, get_current_user())
    (failed,) = [r for r in run.results if r.kind == "tags" and not r.ok]
    assert failed.message == "Docker Hub lists no repository library/postgres"
    assert _count(db, kind="tags") == before
    assert _rows(db)["pg-db"].newer_line_tag == "19.0-trixie"


def test_a_429_names_docker_hub(db, image_service, monkeypatch):
    def limited(request: httpx.Request) -> httpx.Response:
        if request.url.host == "hub.docker.com":
            return httpx.Response(429, headers={"x-ratelimit-reset": "1798553353"})
        return httpx.Response(404)

    monkeypatch.setattr(
        evidence,
        "make_client",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(limited)),
    )
    run = evidence.refresh(db, get_current_user())
    (failed,) = [r for r in run.results if r.source == "dockerhub:library/postgres"]
    assert failed.message.startswith("Docker Hub library/postgres: rate limit reached")


def test_image_products_without_tags_in_use_are_not_fetched(db, catalog, upstream):
    catalog(
        "software_product",
        "postgres-image",
        {
            "product_id": "postgres-image",
            "display_name": "postgres",
            "purpose": "image",
            "package_type": "image",
            "image_repository": "docker.io/library/postgres",
        },
    )
    run = evidence.refresh(db, get_current_user())
    assert not [r for r in run.results if r.kind == "tags"]


def test_tags_are_fetched_for_external_images_a_custom_chart_deploys():
    """D-78: a custom chart's version names catalog builds, so the image's tags in use
    include them and Refresh evidence fetches them (D-72's fetch, no new provider)."""
    from datetime import UTC, datetime

    from tps.domain import image_tags
    from tps.schemas.common import AuditMeta
    from tps.schemas.inventory import SoftwareProduct

    at = datetime(2026, 6, 1, tzinfo=UTC)
    meta = AuditMeta(revision=1, created_by="u", created_at=at, updated_by="u", updated_at=at)

    def product(pid, name, package_type, **kw):
        return SoftwareProduct(
            product_id=pid,
            display_name=name,
            purpose="x",
            package_type=package_type,
            meta=meta,
            **kw,
        )

    products = [
        product(
            "nginx-image",
            "Nginx Official",
            "image",
            image_repository="docker.io/library/nginx",
            builds=[{"tag": "1.30.9", "contents": []}],
        ),
        product(
            "rrdp",
            "RRDP",
            "helm-chart",
            image_source="custom",
            chart_versions=[
                {
                    "version": "1.0.4",
                    "images": [
                        {"name": "nginx", "build": {"product_id": "nginx-image", "tag": "1.30.9"}}
                    ],
                }
            ],
        ),
    ]
    jobs = evidence.plan(products, image_tags.tags_in_use(products))
    (tags,) = [j for j in jobs if j.kind == "tags"]
    assert (str(tags.ref), tags.product.product_id, tags.tags) == (
        "dockerhub:library/nginx",
        "nginx-image",
        ("1.30.9",),
    )
