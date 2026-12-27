"""D-34: chart-owned components compare with their chart's newest version."""

import pytest
from report_fixtures import NOW, inst, platform, product, release, service, snap

from tps.domain import chart_upgrade
from tps.domain.evaluate import EvidenceIndex
from tps.schemas.evidence import ChartImagesEvidence

PRODUCTS = [
    product("prometheus", "Prometheus", release_source="github:prometheus/prometheus"),
    product("grafana", "Grafana", release_source="endoflife:grafana"),
    product("alertmanager", "Alertmanager"),
    product(
        "kps",
        "kube-prometheus-stack",
        "helm-chart",
        release_source="artifacthub:prometheus-community/kube-prometheus-stack",
    ),
    product(
        "private",
        "Private chart",
        "helm-chart",
        release_source="helm",
        chart_repo_url="https://charts.internal",
        chart_name="private",
    ),
]
CHART = ChartImagesEvidence(
    product_id="kps",
    chart_version="96.10.0",
    images=[
        "quay.io/prometheus/prometheus:v3.18.0-distroless",
        "docker.io/grafana/grafana:13.4.1@sha256:abc",
        "quay.io/prometheus/alertmanager@sha256:abc",
    ],
    provider_name="Artifact Hub",
    retrieved_at=NOW,
)


@pytest.mark.parametrize(
    ("image", "tag"),
    [
        ("quay.io/prometheus/prometheus:v3.18.0", "v3.18.0"),
        ("grafana/grafana:13.4.1@sha256:abc", "13.4.1"),
        ("localhost:5000/x/y", None),
        ("quay.io/a/b@sha256:abc", None),
    ],
)
def test_image_tag(image, tag):
    assert chart_upgrade.image_tag(image) == tag


def test_declared_version_matches_by_image_name():
    assert chart_upgrade.declared_version("prometheus", CHART, PRODUCTS) == "v3.18.0-distroless"
    assert chart_upgrade.declared_version("alertmanager", CHART, PRODUCTS) is None  # no tag
    two = CHART.model_copy(update={"images": [*CHART.images, "ghcr.io/x/prometheus:v3.1.0"]})
    assert chart_upgrade.declared_version("prometheus", two, PRODUCTS) is None


def _evaluate(chart_id="kps", charts=None, releases=None, **component):
    chart = {
        "chart_installation_id": "mon",
        "product_id": chart_id,
        "chart_version": "96.9.5",
        "release_name": "mon",
        "namespace": "mon",
    }
    repo = "https://charts.internal" if chart_id == "private" else ""
    context = {"chart_context": f"{repo}|{'private' if repo else chart_id}|96.9.5"}
    owned = inst(
        "prom",
        "prometheus",
        "v3.17.0",
        owner_chart_installation_id="mon",
        **(context | component),
    )
    loose = inst("graf", "grafana", "12.0.0")
    evidence = EvidenceIndex(
        charts=charts if charts is not None else {"kps": CHART},
        releases=releases
        or {
            "prometheus": [release("prometheus", "3.19.0")],
            "grafana": [release("grafana", "12.0.5")],
        },
    )
    s = snap(
        [platform("sea")],
        [service("mon", {"p": [owned, loose]}, [("sea-i", "sea", "p", [chart])])],
        evidence=evidence,
        products=PRODUCTS,
    )
    rows = {i.installation_id: i for i in s.services[0].instances[0].installations}
    return rows["prom"], rows["graf"]


def test_chart_owned_component_follows_the_chart_and_keeps_upstream_as_the_grey_tag():
    prom, graf = _evaluate(provenance="chart-default", evidence_validity="valid")
    assert prom.update_basis == "chart" and prom.currency_band == "amber"
    assert prom.update_to == "v3.18.0-distroless" and prom.chart_version == "96.10.0"
    assert prom.newest_stable == "3.19.0"  # upstream, information only
    # D-39: `3.17.0 → 3.18.0 (3.19.0)`; the chart decides, no line decision.
    assert prom.newer_line_release == "3.19.0" and prom.line_maintained is None
    assert prom.currency_note == "kube-prometheus-stack chart 96.10.0 brings v3.18.0-distroless."
    assert prom.release_provider == "kube-prometheus-stack chart 96.10.0 (Artifact Hub)"
    # Independent installations keep the upstream comparison.
    assert graf.update_basis == "upstream" and graf.update_to == "12.0.5"


def test_upstream_newer_but_chart_current_is_green():
    current = CHART.model_copy(update={"images": ["quay.io/prometheus/prometheus:v3.17.0"]})
    prom, _ = _evaluate(
        charts={"kps": current}, provenance="chart-default", evidence_validity="valid"
    )
    assert prom.currency_band == "green" and prom.update_to is None
    assert prom.newest_stable == "3.19.0"


@pytest.mark.parametrize(
    ("provenance", "pin", "text"),
    [
        (
            "helm-values",
            "values",
            "defaults to v3.18.0-distroless; your values pin v3.17.0.",
        ),
        (
            "manual",
            "manual",
            "defaults to v3.18.0-distroless; v3.17.0 recorded manually.",
        ),
    ],
)
def test_pinned_versions_still_compare_with_the_chart(provenance, pin, text):
    prom, _ = _evaluate(provenance=provenance, evidence_validity="valid")
    assert prom.currency_band == "amber" and prom.chart_pin == pin
    assert prom.currency_note.endswith(text)


def test_unlisted_chart_not_refreshed_is_gray_with_a_releases_link():
    prom, _ = _evaluate(chart_id="private", provenance="chart-default", evidence_validity="valid")
    assert prom.currency_band == "gray" and prom.update_to is None and prom.newest_stable is None
    assert prom.update_basis == "chart"
    assert prom.currency_note == (
        "No chart comparison: refresh evidence to read Private chart on Artifact Hub."
    )
    assert prom.releases_url == "https://github.com/prometheus/prometheus/releases"


def test_chart_artifacthub_does_not_list_compares_with_upstream():
    """D-44 point 2: refreshed (the chart has releases), no Artifact Hub read."""
    prom, _ = _evaluate(
        chart_id="private",
        charts={},
        releases={
            "prometheus": [release("prometheus", "3.17.0"), release("prometheus", "3.17.2")],
            "private": [release("private", "96.9.5")],
        },
        provenance="manual",
        evidence_validity="unverified",
    )
    assert prom.update_basis == "upstream" and prom.currency_band == "amber"
    assert prom.update_to == "3.17.2" and prom.chart_version is None
    assert prom.currency_note == (
        "Compared with upstream Prometheus: Artifact Hub doesn't list Private chart."
    )
    assert prom.releases_url is None  # the upstream comparison replaces the D-34 link
    assert prom.update_reason  # the D-39 deciding step follows the reason


def test_custom_chart_components_compare_with_upstream_and_the_chart_row_says_why():
    custom = product("rrdp", "RRDP", "helm-chart", chart_name="rrdp")
    nginx = product("nginx", "nginx", release_source="endoflife:nginx")
    chart = {
        "chart_installation_id": "rrdp-rel",
        "product_id": "rrdp",
        "chart_version": "1.0.3",
        "release_name": "rrdp",
        "namespace": "rrdp",
    }
    owned = inst("nginx", "nginx", "1.27.3", owner_chart_installation_id="rrdp-rel")
    s = snap(
        [platform("sea")],
        [service("rrdp", {"p": [owned]}, [("sea-i", "sea", "p", [chart])])],
        evidence=EvidenceIndex(
            releases={"nginx": [release("nginx", "1.27.3"), release("nginx", "1.27.5")]}
        ),
        products=[custom, nginx],
    )
    rows = {i.installation_id: i for i in s.services[0].instances[0].installations}
    n = rows["nginx"]
    assert n.update_basis == "upstream" and n.currency_band == "amber" and n.update_to == "1.27.5"
    assert n.currency_note == (
        "Compared with upstream nginx: RRDP is a custom chart, its versions aren't tracked."
    )
    assert rows["rrdp-rel"].currency_note == chart_upgrade.CUSTOM_CHART_NOTE


def test_listed_chart_without_a_single_image_keeps_d34():
    """A gap in a listed chart's declaration never switches it to upstream."""
    none = CHART.model_copy(update={"images": ["docker.io/grafana/grafana:13.4.1"]})
    prom, _ = _evaluate(
        charts={"kps": none},
        releases={"prometheus": [release("prometheus", "3.19.0")], "kps": [release("kps", "1")]},
        provenance="chart-default",
        evidence_validity="valid",
    )
    assert prom.update_basis == "chart" and prom.currency_band == "gray"
    assert "declares no single image" in (prom.currency_note or "")
    assert prom.releases_url == "https://github.com/prometheus/prometheus/releases"


def test_listed_chart_not_refreshed_says_so():
    prom, _ = _evaluate(charts={}, provenance="chart-default", evidence_validity="valid")
    assert prom.currency_band == "gray"
    assert "refresh evidence" in prom.currency_note


def test_stale_chart_context_stays_gray_without_a_note():
    prom, _ = _evaluate(provenance="chart-default", chart_context="old|ctx|1")
    assert prom.evidence_validity == "stale-chart-context" and prom.currency_band == "gray"
    assert prom.currency_note is None


def test_instance_rows_list_each_chart_followed_by_its_components():
    """M23: independent software (with its runtimes) first, then each chart and the
    components it owns, so the report can nest them under the chart."""
    custom = product("rrdp", "RRDP", "helm-chart", chart_name="rrdp")
    chart = {
        "chart_installation_id": "rrdp-rel",
        "product_id": "rrdp",
        "chart_version": "1.0.3",
        "release_name": "rrdp",
        "namespace": "rrdp",
    }
    owned = inst("nginx", "nginx", "1.27.3", owner_chart_installation_id="rrdp-rel")
    lone = inst("pg", "postgresql", "15.2")
    s = snap(
        [platform("sea")],
        [service("rrdp", {"p": [owned, lone]}, [("sea-i", "sea", "p", [chart])])],
        products=[custom, product("nginx", "nginx"), product("postgresql", "PostgreSQL")],
    )
    rows = s.services[0].instances[0].installations
    assert [(i.installation_id, i.kind, i.owner_chart_installation_id) for i in rows] == [
        ("pg", "software", None),
        ("rrdp-rel", "chart", None),
        ("nginx", "software", "rrdp-rel"),
    ]


def test_chart_target_links_the_components_own_release_of_that_version():
    rels = {
        "prometheus": [
            release("prometheus", "v3.18.0", source_url="https://gh/prometheus/v3.18.0"),
            release("prometheus", "3.19.0", source_url="https://gh/prometheus/v3.19.0"),
        ],
        "grafana": [release("grafana", "12.0.5")],
    }
    prom, _ = _evaluate(releases=rels, provenance="chart-default", evidence_validity="valid")
    assert prom.update_to == "v3.18.0-distroless"
    assert prom.update_to_url == "https://gh/prometheus/v3.18.0"
