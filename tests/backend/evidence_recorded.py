"""Recorded upstream responses (tests/fixtures/evidence) behind an httpx MockTransport.

Provider tests never touch the network.
"""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx

from tps.providers.base import Http

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "evidence"
NOW = datetime(2026, 6, 1, 12, tzinfo=UTC)

_AH = "https://artifacthub.io/api/v1/packages"
_ANITYA = "https://release-monitoring.org/api/v2"
_HUB = "https://hub.docker.com/v2/namespaces/library/repositories/postgres/tags"
_QUAY = "https://quay.io/api/v1/repository/prometheus/prometheus/tag/?onlyActiveTags=true&limit=100"
ROUTES: dict[str, str] = {
    "https://endoflife.date/api/v1/products": "endoflife_products.json",
    "https://endoflife.date/api/v1/products/rhel": "endoflife_rhel.json",
    "https://endoflife.date/api/v1/products/kubernetes": "endoflife_kubernetes.json",
    "https://ranchergovernment.com/product-lifecycle-dates": "rgs_lifecycle.html",
    "https://update.k3s.io/v1-release/channels": "k3s_channels.json",
    "https://api.github.com/repos/k3s-io/k3s/releases?per_page=100&page=1": (
        "github_k3s_releases.json"
    ),
    "https://gitlab.com/api/v4/projects/group%2Fproject/releases?per_page=100&page=1": (
        "gitlab_releases.json"
    ),
    "https://charts.example.test/index.yaml": "helm_index.yaml",
    f"{_AH}/helm/prometheus-community/kube-prometheus-stack": (
        "artifacthub_kube_prometheus_stack.json"
    ),
    f"{_AH}/helm/prometheus-community/kube-prometheus-stack/96.9.5": (
        "artifacthub_kube_prometheus_stack_96.9.5.json"
    ),
    f"{_AH}/search?ts_query_web=kube-prometheus-stack&kind=0&limit=60": (
        "artifacthub_search_kube_prometheus_stack.json"
    ),
    "https://github.com/prometheus/prometheus/releases.atom": "github_prometheus_releases.atom",
    f"{_AH}/helm/prometheus-community/kube-prometheus-stack/96.10.0": (
        "artifacthub_kube_prometheus_stack_96.10.0.json"
    ),
    f"{_ANITYA}/versions/?project_id=22896": "anitya_versions_22896.json",
    f"{_ANITYA}/projects/?name=prometheus&items_per_page=20": "anitya_projects_prometheus.json",
    f"{_HUB}?name=trixie&page_size=100&page=1": "dockerhub_postgres_trixie_p1.json",
    f"{_HUB}?name=trixie&page_size=100&page=2": "dockerhub_postgres_trixie_p2.json",
    f"{_HUB}/15.20-trixie": "dockerhub_postgres_15.20-trixie.json",
    f"{_QUAY}&page=1&filter_tag_name=like%3A-distroless": "quay_prometheus_distroless.json",
    f"{_QUAY}&specificTag=v3.0.0": "quay_prometheus_v3.0.0.json",
}


def recorded(routes: dict[str, str] | None = None, *, calls: list[str] | None = None):
    table = ROUTES if routes is None else routes

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if calls is not None:
            calls.append(url)
        name = table.get(url)
        if name is None:
            return httpx.Response(404, text="not recorded")
        return httpx.Response(200, content=(FIXTURES / name).read_bytes())

    return httpx.MockTransport(handler)


def run_with(transport: httpx.MockTransport, fn: Callable[[Http], object]):
    async def go():
        async with httpx.AsyncClient(transport=transport) as client:
            return await fn(Http(client))

    return asyncio.run(go())
