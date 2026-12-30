"""D-34 Find sources: candidates ranked endoflife.date → Anitya → repositories; charts:
Artifact Hub (same repository first) → the repository index."""

from tps.domain import find_sources
from tps.domain.find_sources import ArtifactHubPackage
from tps.domain.sources import AnityaProject, EndoflifeProduct
from tps.schemas.inventory import SoftwareProductDraft

EOL = [
    EndoflifeProduct("prometheus", "Prometheus"),
    EndoflifeProduct("rhel", "RHEL", ("redhat",)),
]
ANITYA = [
    AnityaProject(
        20556, "prometheus", "https://crates.io/crates/prometheus", "crates.io"
    ),
    AnityaProject(
        6527, "prometheus", "https://github.com/prometheus/prometheus", "GitHub"
    ),
    AnityaProject(1, "other", "https://github.com/x/other", "GitHub"),
]


def draft(**kw) -> SoftwareProductDraft:
    base = {"product_id": "prometheus", "display_name": "Prometheus", "purpose": ""}
    return SoftwareProductDraft(**(base | kw))


def test_software_order_and_known_repository_first():
    got = find_sources.candidates(
        draft(release_source="github:prometheus/prometheus"),
        endoflife=EOL,
        anitya=ANITYA,
    )
    assert [(c.provider, c.key) for c in got] == [
        ("endoflife", "prometheus"),
        ("anitya", "6527"),  # its homepage is the known repository
        ("anitya", "20556"),
        ("github", "prometheus/prometheus"),
    ]
    assert got[0].lifecycle_source == got[0].release_source == "endoflife:prometheus"
    assert got[1].release_source == "anitya:6527" and got[1].read_from == "GitHub"
    assert got[1].source_url == "https://release-monitoring.org/project/6527/"
    assert got[0].source_url is None  # endoflife.date's link is already its own page
    assert "homepage is this product's repository" in (got[1].note or "")


def test_repository_from_anitya_homepage_when_none_is_known():
    got = find_sources.candidates(
        draft(display_name="Prom", product_id="prom"),
        anitya=[
            *ANITYA,
            AnityaProject(9, "prom", "https://github.com/a/prom", "GitHub"),
        ],
    )
    assert [(c.provider, c.key) for c in got] == [("anitya", "9"), ("github", "a/prom")]


def test_charts_rank_same_repository_first_then_index():
    packages = [
        ArtifactHubPackage(
            "bitnami/redis", "redis", "https://charts.bitnami.com/bitnami"
        ),
        ArtifactHubPackage("other/redis", "redis", "https://other.test"),
        ArtifactHubPackage("x/redis-ha", "redis-ha", "https://x.test"),
    ]
    product = draft(
        product_id="redis",
        display_name="Redis",
        package_type="helm-chart",
        chart_repo_url="https://other.test/",
        chart_name="redis",
    )
    got = find_sources.candidates(product, artifacthub=packages, endoflife=EOL)
    assert [c.release_source for c in got] == [
        "artifacthub:other/redis",
        "artifacthub:bitnami/redis",
        "helm",
    ]
    assert got[0].fills == {
        "chart_repo_url": "https://other.test",
        "chart_name": "redis",
    }


def test_anitya_for_repository_needs_a_clear_match():
    from tps.schemas.common import EvidenceProvider as P

    hit = find_sources.anitya_for_repository(
        "Prometheus", P.GITHUB, "prometheus/prometheus", ANITYA
    )
    assert hit and hit.project_id == 6527
    assert (
        find_sources.anitya_for_repository("Other", P.GITHUB, "y/other", ANITYA) is None
    )
