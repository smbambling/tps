import pytest
from helm_archive import sample_chart
from tps.domain import helm
from tps.importers import helm_chart
from tps.schemas.common import VersionProvenance as V
from tps.schemas.helm import AdoptSelection, ChartImage, HelmCandidate
from tps.schemas.inventory import (
    ChartInstallation,
    ServiceDraft,
    SoftwareInstallation,
    SoftwareProductDraft,
)

REPO = "https://charts.example.test"


def product(pid, name=None, **kw):
    return SoftwareProductDraft(
        product_id=pid, display_name=name or pid, purpose="x", **kw
    )


PRODUCTS = [
    product(
        "irrd-chart",
        "IRRD chart",
        package_type="helm-chart",
        chart_repo_url=REPO,
        chart_name="irrd",
    ),
    product("irrd", "IRRD"),
    product("postgresql", "PostgreSQL"),
    product("postgres", "Postgres"),
    product("nginx"),
    product("redis", "Redis"),
]
SOURCES = helm.chart_sources(PRODUCTS)
CHART = ChartInstallation(
    chart_installation_id="irrd-release",
    product_id="irrd-chart",
    chart_version="2.1.0",
    release_name="irrd",
    namespace="irrd",
)
CONTEXT = f"{REPO}|irrd|2.1.0"


def draft(installations=(), chart=CHART):
    return ServiceDraft.model_validate(
        {
            "service_id": "irrd",
            "display_name": "IRRD",
            "component_profiles": [
                {
                    "profile_id": "p",
                    "display_name": "P",
                    "installations": list(installations),
                    "chart_installations": [chart.model_dump()],
                }
            ],
            "instances": [
                {
                    "instance_id": "sea",
                    "display_name": "SEA",
                    "hosting_platform_id": "k8s",
                    "component_profile_id": "p",
                }
            ],
        }
    )


def owned(pid, version, provenance=V.CHART_DEFAULT, context=CONTEXT, **kw):
    return SoftwareInstallation(
        installation_id=pid,
        product_id=pid,
        recorded_version=version,
        provenance=provenance,
        owner_chart_installation_id="irrd-release",
        chart_context=context,
        **kw,
    ).model_dump()


def by_name(cands):
    return {(c.source, c.name): c for c in cands}


def test_chart_context():
    assert helm.chart_context(CHART, SOURCES) == CONTEXT


def test_repo_override_changes_context():
    moved = CHART.model_copy(update={"repo_url_override": "https://mirror.test"})
    assert helm.chart_context(moved, SOURCES) == "https://mirror.test|irrd|2.1.0"


def test_owner_must_be_on_an_instance_using_the_profile():
    d = draft(
        [
            owned("irrd", "4.4.2"),
            {**owned("redis", "7"), "owner_chart_installation_id": "x"},
        ]
    )
    assert helm.owner_problems(d) == ["redis"]


def test_candidates_match_and_flag_ambiguity():
    tree = helm_chart.read_chart(sample_chart())
    cands = by_name(
        helm.candidates(
            chart_tree=tree,
            chart_product=PRODUCTS[0],
            products=PRODUCTS,
            manifest=[
                ChartImage(
                    path="Deployment/x/web",
                    repository="nginx",
                    tag="1.25.4",
                    provenance=V.HELM_MANIFEST,
                )
            ],
        )
    )
    # D-75: a chart deploys builds; a match to a software product is listed apart.
    root = cands[("chart", "irrd")]
    assert (root.status, root.version, root.product_ids) == (
        "not-image",
        "4.4.2",
        ["irrd"],
    )
    assert "not a container image" in (root.note or "")
    assert cands[("image", "irrd")].status == "not-image"
    # nginx: values say 1.25.3, the manifest says 1.25.4 → Unknown until the user decides
    nginx = cands[("image", "nginx")]
    assert (nginx.status, nginx.version, nginx.discovered_version) == (
        "ambiguous",
        None,
        "1.25.3",
    )
    assert cands[("manifest", "nginx")].provenance == V.HELM_MANIFEST
    pg = cands[("subchart", "postgresql")]
    assert (pg.status, pg.version) == ("not-image", "16.2.0")
    redis = cands[("subchart", "redis")]
    assert "Disabled by values" in redis.note
    assert "Disabled by values" in cands[("image", "redis")].note


def test_name_matching_several_products_is_ambiguous_and_preferred_ids_win():
    prods = [*PRODUCTS, product("PostgreSQL-alt", "postgresql")]
    assert helm.match_products("postgresql", prods) == ["PostgreSQL-alt", "postgresql"]
    assert helm.match_products("postgresql", prods, preferred=["postgresql"]) == [
        "postgresql"
    ]
    assert helm.match_products("unknown-thing", prods) == []
    assert helm.match_products("irrd", prods) == [
        "irrd"
    ]  # the chart product is excluded


IMAGES = [
    *PRODUCTS,
    product(
        "nginx-image",
        "Nginx Official",
        package_type="image",
        image_repository="docker.io/library/nginx",
        builds=[{"tag": "1.25.3"}, {"tag": "1.27.3"}, {"tag": "1.29.4"}],
    ),
]
NGINX_CHART = product(
    "irrd-chart",
    "IRRD chart",
    package_type="helm-chart",
    chart_repo_url=REPO,
    chart_name="irrd",
    chart_versions=[
        {
            "version": "2.1.0",
            "images": [
                {
                    "name": "nginx",
                    "build": {"product_id": "nginx-image", "tag": "1.25.3"},
                }
            ],
        }
    ],
)


def _manual_chart():
    return ChartInstallation.model_validate(
        {
            **CHART.model_dump(),
            "image_builds": {"nginx": {"tag": "1.27.3", "provenance": "manual"}},
        }
    )


def test_manual_override_candidate_status():
    tree = helm_chart.read_chart(sample_chart())
    cands = by_name(
        helm.candidates(
            chart_tree=tree,
            chart_product=NGINX_CHART,
            products=IMAGES,
            chart=_manual_chart(),
            catalog_version=NGINX_CHART.chart_versions[0],
        )
    )
    c = cands[("image", "nginx")]
    assert (c.status, c.existing_version) == ("manual-override", "1.27.3")


def test_adopt_rejects_unknown_targets():
    for profile_id, chart_id in (("nope", "irrd-release"), ("p", "missing")):
        with pytest.raises(helm.AdoptError):
            helm.adopt(
                draft(),
                profile_id=profile_id,
                chart_installation_id=chart_id,
                chart_product=NGINX_CHART,
                selections=[],
                products=IMAGES,
            )


def test_use_discovered_version_replaces_a_build_entered_by_hand():
    cand = HelmCandidate(
        candidate_id="image:image",
        source="image",
        path="image",
        name="nginx",
        discovered_version="1.29.4",
        version="1.29.4",
        provenance="helm-values",
        product_ids=["nginx-image"],
        status="manual-override",
    )
    args = {
        "profile_id": "p",
        "chart_installation_id": "irrd-release",
        "chart_product": NGINX_CHART,
        "products": IMAGES,
    }
    kept = helm.adopt(
        draft(chart=_manual_chart()),
        selections=[AdoptSelection(candidate=cand, product_id="nginx-image")],
        **args,
    )
    own = kept.draft.component_profiles[0].chart_installations[0].image_builds
    assert own["nginx"].tag == "1.27.3" and kept.skipped
    used = helm.adopt(
        draft(chart=_manual_chart()),
        selections=[
            AdoptSelection(
                candidate=cand, product_id="nginx-image", use_discovered=True
            )
        ],
        **args,
    )
    own = used.draft.component_profiles[0].chart_installations[0].image_builds
    assert (own["nginx"].tag, own["nginx"].provenance) == ("1.29.4", "helm-values")


def test_version_images_match_builds_and_skip_what_the_archive_named():
    from tps.domain.helm import version_images
    from tps.schemas.helm import ChartImage, DiscoveredChart
    from tps.schemas.inventory import SoftwareProductDraft

    tree = DiscoveredChart(
        name="rrdp",
        path="",
        version="1.0.4",
        images=[
            ChartImage(
                path="image",
                repository="nginx",
                tag="1.30.9",
                provenance="chart-default",
            )
        ],
        subcharts=[
            DiscoveredChart(
                name="cache",
                path="charts/cache",
                enabled=False,
                condition="cache.enabled",
                images=[
                    ChartImage(
                        path="image",
                        repository="docker.io/library/redis",
                        tag="7.4",
                        provenance="chart-default",
                    )
                ],
            )
        ],
    )
    nginx = SoftwareProductDraft(
        product_id="nginx-official-image",
        display_name="Nginx Official",
        purpose="",
        package_type="image",
        image_repository="docker.io/library/nginx",
        builds=[{"tag": "1.30.9"}],
    )
    redis = SoftwareProductDraft(
        product_id="redis-image",
        display_name="Redis",
        purpose="",
        package_type="image",
        image_repository="redis",
        builds=[{"tag": "7.4"}],
    )
    got = version_images(
        chart_tree=tree,
        declared=["docker.io/library/nginx:1.30.9", "ghcr.io/acme/sidecar:2"],
        products=[nginx, redis],
        current=None,
    )
    rows = {s.name: s for s in got}
    assert set(rows) == {"nginx", "redis", "sidecar"}
    assert rows["nginx"].status == "ready" and rows["nginx"].selected
    assert rows["nginx"].product_id == "nginx-official-image" and rows["nginx"].source == "chart"
    # A disabled subchart's image is offered unticked, with its subchart named.
    assert rows["redis"].status == "ready" and not rows["redis"].selected
    assert rows["redis"].subchart == "cache"
    assert rows["sidecar"].source == "artifacthub" and rows["sidecar"].status == "no-image"
