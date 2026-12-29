"""D-73 (M56): Helm charts deploy builds."""

from datetime import date

import pytest
from report_fixtures import NOW, inst, lifecycle, platform, product, release, service, snap

from tps.domain import builds, changes, chart_builds, helm
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.changesets import ChangeRequest
from tps.schemas.common import VersionProvenance as V
from tps.schemas.evidence import ChartImagesEvidence
from tps.schemas.helm import ChartImage, DiscoveredChart
from tps.schemas.inventory import ServiceDraft


def prom_build(tag: str, version: str) -> dict:
    return {
        "tag": tag,
        "contents": [
            {"product_id": "prometheus", "version": version},
            {"product_id": "busybox", "version": "1.36", "distro": True},
        ],
    }


def irrd_build(tag: str, irrd: str, built: date) -> dict:
    return {
        "tag": tag,
        "base_build": {"product_id": "python-image", "tag": "3.12.16-slim"},
        "added_software": [{"product_id": "irrd", "version": irrd}],
        "build_date": built,
    }


PRODUCTS = [
    product("prometheus", "Prometheus", release_source="github:prometheus/prometheus"),
    product("busybox", "BusyBox", operating_system=True),
    product("python", "Python"),
    product("irrd", "IRRd"),
    product(
        "kps",
        "kube-prometheus-stack",
        "helm-chart",
        release_source="artifacthub:prometheus-community/kube-prometheus-stack",
    ),
    product("rrdp", "RRDP", "helm-chart", chart_name="rrdp"),  # custom: no release source
    product(
        "prometheus-image",
        "prometheus",
        "image",
        image_repository="quay.io/prometheus/prometheus",
        builds=[prom_build("v3.17.0", "3.17.0"), prom_build("v3.18.0", "3.18.0")],
    ),
    product(
        "python-image",
        "python",
        "image",
        image_repository="docker.io/library/python",
        builds=[
            {"tag": "3.12.16-slim", "contents": [{"product_id": "python", "version": "3.12.16"}]}
        ],
    ),
    product(
        "arin-irrd4-image",
        "arin-irrd4",
        "image",
        image_repository="harbor.example.com/arin/arin-irrd4",
        image_source="custom",
        builds=[
            irrd_build("2026.12.1", "4.2.9", date(2026, 5, 20)),
            irrd_build("2026.11.3", "4.2.8", date(2026, 4, 2)),
        ],
    ),
]
CHART_EV = ChartImagesEvidence(
    product_id="kps",
    chart_version="96.10.0",
    images=["quay.io/prometheus/prometheus:v3.18.0", "docker.io/grafana/grafana:13.4.1"],
    provider_name="Artifact Hub",
    source_url="https://artifacthub.io/packages/helm/prometheus-community/kube-prometheus-stack",
    retrieved_at=NOW,
)
KPS = {
    "chart_installation_id": "mon",
    "product_id": "kps",
    "chart_version": "96.9.5",
    "release_name": "mon",
    "namespace": "mon",
}
CONTEXT = "|kps|96.9.5"


def _kps_instance(tag="v3.17.0", chart=None, lifecycles=None, **row):
    owned = inst(
        "prom",
        "prometheus-image",
        tag,
        owner_chart_installation_id="mon",
        **({"provenance": "chart-default", "chart_context": CONTEXT} | row),
    )
    s = snap(
        [platform("ocp")],
        [service("mon", {"p": [owned]}, [("ocp-i", "ocp", "p", [chart or KPS])])],
        evidence=EvidenceIndex(
            charts={"kps": CHART_EV},
            lifecycle=lifecycles or {},
            releases={
                "prometheus": [release("prometheus", "3.17.0"), release("prometheus", "3.17.1")]
            },
        ),
        products=PRODUCTS,
    )
    return s.services[0].instances[0]


def test_kube_prometheus_stacks_image_is_a_build_compared_with_the_chart():
    i = _kps_instance()
    (b,) = i.base_images
    assert (b.installation_id, b.build, b.owner_chart_installation_id) == ("prom", True, "mon")
    assert b.update_basis == "chart" and b.currency_band == "amber"
    assert (b.tag, b.update_to, b.chart_version) == ("v3.17.0", "v3.18.0", "96.10.0")
    assert b.currency_note == "kube-prometheus-stack chart 96.10.0 brings prometheus:v3.18.0."
    # The build's contents sit in the chart, under the build; their newer versions come with
    # the chart upgrade and count once, through the image.
    inside = {e.product_id: e for e in i.installations if e.image_installation_id == "prom"}
    assert set(inside) == {"prometheus", "busybox"}
    assert inside["prometheus"].image_update == "upgrade_image"
    assert [(u.product_display_name, u.update_basis, u.chart_version) for u in i.updates] == [
        ("prometheus", "chart", "96.10.0")
    ]
    kinds = [(e.installation_id, e.kind) for e in i.installations]
    assert kinds[0] == ("mon", "chart")


def test_a_finding_inside_a_charts_build_upgrades_through_the_chart():
    i = _kps_instance(lifecycles={"busybox": [lifecycle("busybox", "1.36", date(2026, 1, 1))]})
    (bb,) = [e for e in i.installations if e.product_id == "busybox"]
    assert bb.support_ends_band == "red"
    assert bb.image_reference == "prometheus:v3.17.0"
    assert bb.image_target == "chart 96.10.0 brings prometheus v3.18.0"


def test_chart_default_of_the_same_tag_is_current():
    (b,) = _kps_instance(tag="v3.18.0").base_images
    assert b.currency_band == "green" and b.update_to is None
    assert b.currency_note == "kube-prometheus-stack chart 96.10.0 defaults to prometheus:v3.18.0."


@pytest.mark.parametrize(
    ("provenance", "text"),
    [("helm-values", "your values pin v3.17.0"), ("manual", "v3.17.0 entered by hand")],
)
def test_a_pinned_build_still_compares_with_the_chart(provenance, text):
    (b,) = _kps_instance(provenance=provenance).base_images
    assert b.chart_pin == ("values" if provenance == "helm-values" else "manual")
    assert b.currency_note == (
        f"kube-prometheus-stack chart 96.10.0 defaults to prometheus:v3.18.0; {text}."
    )


def test_a_chart_version_change_makes_a_discovered_build_stale():
    moved = {**KPS, "chart_version": "96.10.0"}
    i = _kps_instance(chart=moved)
    (b,) = i.base_images
    assert b.stale and b.currency_band == "gray" and b.currency_note == chart_builds.STALE_NOTE
    inside = [e for e in i.installations if e.image_installation_id == "prom"]
    assert inside and all(e.support_ends_band == "gray" for e in inside)
    assert all(e.evidence_validity == "stale-chart-context" for e in inside)


def test_a_custom_chart_running_arin_irrd4_follows_the_teams_builds():
    chart = {**KPS, "chart_installation_id": "rrdp-rel", "product_id": "rrdp"}
    owned = inst(
        "irrd-build", "arin-irrd4-image", "2026.11.3", owner_chart_installation_id="rrdp-rel"
    )
    s = snap(
        [platform("ocp")],
        [service("irrd", {"p": [owned]}, [("ocp-i", "ocp", "p", [chart])])],
        evidence=EvidenceIndex(releases={"irrd": [release("irrd", "4.2.9")]}),
        products=PRODUCTS,
    )
    (b,) = s.services[0].instances[0].base_images
    assert b.update_basis == "upstream" and b.image_source == "custom"
    assert (b.tag, b.update_to, b.currency_band) == ("2026.11.3", "2026.12.1", "amber")
    assert b.base is not None and b.base.image_name == "python"
    inside = {
        e.product_id: e.build_origin
        for e in s.services[0].instances[0].installations
        if e.image_installation_id == "irrd-build"
    }
    assert inside == {"python": "base", "irrd": "added"}


def test_declared_tag_by_repository_then_by_name():
    assert chart_builds.declared_tag("quay.io/prometheus/prometheus", "x", CHART_EV) == "v3.18.0"
    assert chart_builds.declared_tag(None, "grafana", CHART_EV) == "13.4.1"
    # docker.io and library/ normalized
    ev = CHART_EV.model_copy(update={"images": ["nginx:1.27.5", "docker.io/library/nginx:1.27.5"]})
    assert chart_builds.declared_tag("docker.io/library/nginx", "nginx", ev) == "1.27.5"
    two = CHART_EV.model_copy(
        update={"images": [*CHART_EV.images, "quay.io/prometheus/prometheus:v3"]}
    )
    assert chart_builds.declared_tag("quay.io/prometheus/prometheus", "prometheus", two) is None


# --- Preview ---


def _ctx():
    return changes.ChangeContext(
        team_ids=frozenset({"ops"}),
        product_ids=frozenset(p.product_id for p in PRODUCTS),
        platform_ids=frozenset({"ocp"}),
        image_products=frozenset(p.product_id for p in PRODUCTS if p.package_type == "image"),
        product_names={p.product_id: p.display_name for p in PRODUCTS},
        builds_catalog=builds.catalog(PRODUCTS),
    )


def _draft(rows, chart=None) -> ServiceDraft:
    s = service("mon", {"p": rows}, [("ocp-i", "ocp", "p", [chart or KPS])])
    return ServiceDraft.model_validate(s.model_dump(exclude={"meta"}))


def _impacts(draft, current=None):
    req = ChangeRequest(
        target_type="service",
        target_id="mon",
        operation="upsert",
        base_revision=1 if current else 0,
        payload=draft.model_dump(mode="json"),
    )
    return changes.evaluate(req, current, _ctx()).preview.impacts


def test_a_charts_build_must_be_in_the_catalog():
    ok = _draft([inst("prom", "prometheus-image", "v3.17.0", owner_chart_installation_id="mon")])
    assert not [i for i in _impacts(ok) if i.severity == "blocking"]
    bad = _draft([inst("prom", "prometheus-image", "v9", owner_chart_installation_id="mon")])
    (hit,) = [i for i in _impacts(bad) if i.code == "chart_build_not_in_catalog"]
    assert hit.severity == "blocking" and hit.affected_ids == ["prom"]
    assert "prometheus:v9 is not a build in the catalog" in hit.message


def test_a_plain_component_inside_the_charts_build_warns():
    d = _draft(
        [
            inst("prom", "prometheus-image", "v3.17.0", owner_chart_installation_id="mon"),
            inst("p2", "prometheus", "3.17.0", owner_chart_installation_id="mon"),
        ]
    )
    (hit,) = [i for i in _impacts(d) if i.code == "chart_build_content_beside"]
    assert hit.severity == "warning" and hit.affected_ids == ["p2"]


def test_a_build_entered_by_hand_prompts_a_check_when_the_chart_version_changes():
    row = inst(
        "prom",
        "prometheus-image",
        "v3.17.0",
        owner_chart_installation_id="mon",
        provenance="manual",
    )
    current = _draft([row])
    proposed = _draft([row], chart={**KPS, "chart_version": "96.10.0"})
    (hit,) = [i for i in _impacts(proposed, current) if i.code == "chart_manual_components"]
    assert hit.message == (
        "kube-prometheus-stack 96.10.0: check the build of prometheus (entered for 96.9.5)."
    )


# --- Discovery and Add component ---


def test_discovery_proposes_builds_from_the_charts_images():
    tree = DiscoveredChart(
        name="kube-prometheus-stack",
        path="",
        version="96.9.5",
        images=[
            ChartImage(
                path="prometheus.image",
                repository="quay.io/prometheus/prometheus",
                tag="v3.17.0",
                provenance=V.HELM_VALUES,
            ),
            ChartImage(
                path="sidecar.image",
                repository="quay.io/prometheus/prometheus",
                tag="v3.17.0",
                provenance=V.HELM_VALUES,
            ),
        ],
        subcharts=[
            DiscoveredChart(
                name="python-thing",
                path="charts/py",
                images=[
                    ChartImage(
                        path="image",
                        repository="python",
                        tag="3.13.0-slim",
                        provenance=V.CHART_DEFAULT,
                    )
                ],
            )
        ],
    )
    c = {
        x.path: x
        for x in helm.candidates(chart=tree, chart_product=PRODUCTS[4], products=PRODUCTS, owned=[])
        if x.source == "image"
    }
    prom = c["prometheus.image"]
    assert prom.product_ids == ["prometheus-image"] and prom.build_in_catalog is True
    assert (prom.status, prom.version, prom.provenance) == ("matched", "v3.17.0", "helm-values")
    py = c["charts/py:image"]
    assert py.product_ids == ["python-image"] and py.build_in_catalog is False
    assert py.status == "build-not-in-catalog" and "not a build of python" in (py.note or "")


def test_adopting_a_build_candidate_records_the_build_under_the_chart():
    tree = DiscoveredChart(
        name="kps",
        path="",
        images=[
            ChartImage(
                path="prometheus.image",
                repository="quay.io/prometheus/prometheus",
                tag="v3.17.0",
                provenance=V.HELM_VALUES,
            )
        ],
    )
    (cand,) = [
        x
        for x in helm.candidates(chart=tree, chart_product=PRODUCTS[4], products=PRODUCTS, owned=[])
        if x.source == "image"
    ]
    from tps.schemas.helm import AdoptSelection

    new, _, _ = helm.adopt(
        _draft([]),
        profile_id="p",
        chart_installation_id="mon",
        chart_context=CONTEXT,
        selections=[AdoptSelection(candidate=cand, product_id="prometheus-image")],
    )
    (row,) = new.component_profiles[0].installations
    assert (row.product_id, row.recorded_version, row.provenance) == (
        "prometheus-image",
        "v3.17.0",
        "helm-values",
    )
    assert row.owner_chart_installation_id == "mon" and row.chart_context == CONTEXT


def test_add_component_offers_images_with_builds_and_needs_one_of_them():
    d = _draft([])
    opts = helm.component_options(d, profile_id="p", chart_installation_id="mon", products=PRODUCTS)
    assert "prometheus-image" in opts and "kps" not in opts
    with pytest.raises(helm.AdoptError, match="Pick one of prometheus's builds"):
        helm.add_component(
            d,
            profile_id="p",
            chart_installation_id="mon",
            product_id="prometheus-image",
            version="v9",
            products=PRODUCTS,
        )
    new, _ = helm.add_component(
        d,
        profile_id="p",
        chart_installation_id="mon",
        product_id="prometheus-image",
        version="v3.18.0",
        products=PRODUCTS,
    )
    (row,) = new.component_profiles[0].installations
    assert (row.recorded_version, row.provenance) == ("v3.18.0", "manual")
