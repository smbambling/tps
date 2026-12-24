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
