import pytest

from tps.domain import helm_catalog as hc
from tps.schemas.common import VersionProvenance as V
from tps.schemas.helm import ArtifactHubChart, HelmCandidate
from tps.schemas.inventory import SoftwareProductDraft


def cand(name, *, repo=None, path=None, source="image", status="unmatched"):
    return HelmCandidate(
        candidate_id=f"{source}:{path or name}",
        source=source,
        path=path or f"{name}.image",
        name=name,
        discovered_version="1.0.0",
        version="1.0.0",
        provenance=V.CHART_DEFAULT,
        status=status,
        repository=repo,
    )


def product(pid, name):
    return SoftwareProductDraft(product_id=pid, display_name=name, purpose="x")


AH = ArtifactHubChart(
    key="prometheus-community/kube-prometheus-stack",
    version="96.9.5",
    page_url="https://artifacthub.io/packages/helm/prometheus-community/kube-prometheus-stack",
    images=[
        "quay.io/prometheus/prometheus:v3.17.0-distroless",
        "quay.io/prometheus/node-exporter:v1.13.1",
        "quay.io/kiwigrid/k8s-sidecar:2.18.1",
        "registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.21.0",
    ],
    source_links=["https://github.com/prometheus/node_exporter"],
)


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("quay.io/prometheus/prometheus", "Prometheus"),
        ("kube-state-metrics", "Kube State Metrics"),
        ("node_exporter", "Node Exporter"),
    ],
)
def test_display_name_from_the_image(raw, name):
    assert hc.display_name(hc.image_name(raw)) == name


@pytest.mark.parametrize(
    ("name", "repo", "links", "out"),
    [
        ("exporter", "ghcr.io/acme/exporter", [], ("acme/exporter", "image-path")),
        ("grafana", "docker.io/grafana/grafana", [], ("grafana/grafana", "image-path")),
        ("grafana", "grafana/grafana", [], ("grafana/grafana", "image-path")),
        (
            "prometheus",
            "quay.io/prometheus/prometheus",
            [],
            ("prometheus/prometheus", "image-path"),
        ),
        (
            "node-exporter",
            "quay.io/prometheus/node-exporter",
            ["https://github.com/prometheus/node_exporter.git"],
            ("prometheus/node_exporter", "chart-links"),
        ),
        (
            "kube-state-metrics",
            "registry.k8s.io/kube-state-metrics/kube-state-metrics",
            [],
            None,
        ),
        ("redis", "redis", [], None),
    ],
)
def test_github_guess(name, repo, links, out):
    assert hc.github_repo(name, repo, links) == out


def test_suggestions_prefer_endoflife_and_tick_only_declared_tracked_images():
    candidates = [
        cand("prometheus", repo="quay.io/prometheus/prometheus"),
        cand(
            "prometheus",
            repo="quay.io/prometheus/prometheus",
            source="manifest",
            path="x",
        ),
        cand("node-exporter", repo="quay.io/prometheus/node-exporter"),
        cand("k8s-sidecar", repo="quay.io/kiwigrid/k8s-sidecar"),
        cand("exporter", repo="ghcr.io/acme/exporter"),
        cand(
            "kube-state-metrics",
            repo="registry.k8s.io/kube-state-metrics/kube-state-metrics",
        ),
        cand("busybox", repo="busybox", path="initContainers[0].image"),
        cand("grafana", repo="grafana/grafana", status="matched"),
        cand("kube-prometheus-stack", source="chart"),
    ]
    out = hc.suggestions(
        candidates=candidates,
        chart_name="kube-prometheus-stack",
        chart_version="96.9.5",
        products=[product("grafana", "Grafana")],
        artifacthub=AH,
        endoflife_names={"prometheus": "prometheus"},
    )
    by = {s.suggestion_id: s for s in out}
    assert list(by) == [
        "prometheus",
        "nodeexporter",
        "k8ssidecar",
        "exporter",
        "kubestatemetrics",
        "busybox",
    ]
    prom = by["prometheus"]
    assert prom.candidate_ids == ["image:prometheus", "manifest:x"]
    assert (
        prom.draft.product_id == "prometheus"
        and prom.draft.display_name == "Prometheus"
    )
    assert (
        prom.draft.lifecycle_source
        == prom.draft.release_source
        == "endoflife:prometheus"
    )
    assert prom.source == "endoflife" and prom.declared and prom.selected

    node = by["nodeexporter"]
    assert node.draft.release_source == "github:prometheus/node_exporter"
    assert node.source == "chart-links" and node.selected

    assert not by["k8ssidecar"].selected and "helper" in by["k8ssidecar"].selection_note
    assert not by["busybox"].selected  # an init container
    exporter = by["exporter"]
    assert exporter.declared is False and not exporter.selected
    assert "doesn't declare" in exporter.selection_note
    ksm = by["kubestatemetrics"]
    assert ksm.source == "none" and ksm.declared and not ksm.selected


def test_without_artifacthub_nothing_starts_ticked():
    [s] = hc.suggestions(
        candidates=[cand("prometheus", repo="quay.io/prometheus/prometheus")],
        chart_name="c",
        chart_version="1",
        products=[],
        endoflife_names={"prometheus": "prometheus"},
    )
    assert s.declared is None and not s.selected
    assert "doesn't list this chart" in s.selection_note


def test_name_check_flags_lookalikes_and_ids_stay_unique():
    products = [
        product("prometheus-operator", "Prometheus Operator"),
        product("loki", "Loki"),
    ]
    [op, loki] = hc.suggestions(
        candidates=[
            cand(
                "prometheus-operatr",
                repo="quay.io/prometheus-operator/prometheus-operatr",
            ),
            cand("loki", repo="grafana/loki", path="a"),
        ],
        chart_name="c",
        chart_version="1",
        products=[*products, product("loki-2", "Old Loki")],
    )
    assert op.similar_product_ids == ["prometheus-operator"]
    assert op.similar_note == "prometheus-operatr: did you mean Prometheus Operator?"
    # An exact name match would have matched the catalog; the ID is still kept unique.
    assert loki.draft.product_id == "loki-3"


def test_anitya_is_offered_unticked_only_on_a_clear_repository_match():
    from tps.domain.sources import AnityaProject

    [s] = hc.suggestions(
        candidates=[cand("exporter", repo="ghcr.io/acme/exporter")],
        chart_name="c",
        chart_version="1",
        products=[],
    )
    assert hc.repository_names([s]) == {s.suggestion_id: "exporter"}
    hit = AnityaProject(42, "exporter", "https://github.com/acme/exporter", "GitHub")
    miss = AnityaProject(43, "exporter", "https://pypi.org/project/exporter", "PyPI")
    [got] = hc.with_anitya([s], {s.suggestion_id: [miss, hit]})
    assert (
        got.anitya_source == "anitya:42"
        and got.draft.release_source == "github:acme/exporter"
    )
    [got] = hc.with_anitya([s], {s.suggestion_id: [miss]})
    assert got.anitya_source is None
