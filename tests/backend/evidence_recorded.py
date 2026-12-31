"""Recorded upstream responses (tests/fixtures/evidence) behind an httpx MockTransport.

Provider tests never touch the network.
"""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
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


@dataclass(frozen=True)
class Recorded:
    """A recorded response with a status or headers. `bearer`: the registry answered 401
    with this `WWW-Authenticate` challenge until a token was sent (the anonymous flow)."""

    file: str | None = None
    status: int = 200
    headers: Mapping[str, str] = field(default_factory=dict[str, str])
    bearer: str | None = None


_GHCR = "https://ghcr.io/v2/dexidp/dex"
_GHCR_CHALLENGE = (
    'Bearer realm="https://ghcr.io/token",service="ghcr.io",scope="repository:dexidp/dex:pull"'
)
_DEX_PAGES = [
    "n=1000",
    "last=sha256-a1a6ef1799dac316809ff9601815430631433e18b5aa9aa237ae9fb8518e476a.sig&n=1000",
    "last=sha256-d54e978dece4343a3854493d2ea353f51ec92f2a048e35202ca1de2137837934&n=1000",
    "last=sha256-a677c7f1a8d741aa8abc860f72c2aba4b65cbf7968a9a5567c52ac351f18bc5a&n=1000",
]
_APP_CHALLENGE = (
    'Bearer realm="https://ghcr.io/token",service="ghcr.io",scope="repository:owner/app:pull"'
)
# Recorded 2026-12-29 (M51b). The ghcr.io dex pages keep the Link chain as served; their
# cosign signature tags (`sha256-….sig`, about 3,300) were trimmed, and pause's manifest map
# keeps the tagged manifests only.
REGISTRY_ROUTES: dict[str, str | Recorded] = {
    **{
        f"{_GHCR}/tags/list?{q}": Recorded(
            f"ghcr_dex_tags_p{i + 1}.json",
            headers=(
                {"link": f'</v2/dexidp/dex/tags/list?{_DEX_PAGES[i + 1]}>; rel="next"'}
                if i + 1 < len(_DEX_PAGES)
                else {}
            ),
            bearer=_GHCR_CHALLENGE,
        )
        for i, q in enumerate(_DEX_PAGES)
    },
    "https://ghcr.io/token?scope=repository%3Adexidp%2Fdex%3Apull&service=ghcr.io": (
        "ghcr_token.json"
    ),
    f"HEAD {_GHCR}/manifests/v2.41.1-alpine": Recorded(
        headers={
            "docker-content-digest": (
                "sha256:bc7cfce7c17f52864e2bb2a4dc1d2f86a41e3019f6d42e81d92a301fad0c8a1d"
            )
        },
        bearer=_GHCR_CHALLENGE,
    ),
    # A repository with no public tags: ghcr.io denies the anonymous token (403).
    "https://ghcr.io/v2/owner/app/tags/list?n=1000": Recorded(bearer=_APP_CHALLENGE),
    "https://ghcr.io/token?scope=repository%3Aowner%2Fapp%3Apull&service=ghcr.io": Recorded(
        "ghcr_denied.json", status=403
    ),
    "https://registry.k8s.io/v2/pause/tags/list?n=1000": "k8s_pause_tags.json",
    "https://raw.githubusercontent.com/docker-library/official-images/master/library/postgres": (
        "official_images_postgres.txt"
    ),
}

_BIND = "https://hub.docker.com/v2/namespaces/internetsystemsconsortium/repositories/bind9/tags"
_DEX_AMD64 = "sha256:bdf1b97afc58a4b5696348d9f15f02654688a9620cf4ca510ff36fcbbf54a86e"
_DEX_CONFIG = "sha256:8ff1b28fdd563039995430889928c0307f1735eb5287891bda9031e756803b40"
# Recorded 2026-12-31 (M72, D-84): bind9's tags (9.18, 9.20, 9.21 only) and tag 9.18's
# build steps from Docker Hub's layers API; dex's index, amd64 manifest and config blob
# from ghcr.io (the standard registry API's config read).
CONFIG_ROUTES: dict[str, str | Recorded] = {
    f"{_BIND}?name=&page_size=100&page=1": "dockerhub_bind9_tags.json",
    "https://hub.docker.com/v2/repositories/internetsystemsconsortium/bind9/tags/9.18/images": (
        "dockerhub_bind9_918_images.json"
    ),
    # D-86 (M74), Read from image: tag 9.18's own entry (from the listing above).
    f"{_BIND}/9.18": "dockerhub_bind9_tag_9.18.json",
    f"{_GHCR}/manifests/v2.41.1-alpine": Recorded("ghcr_dex_index.json", bearer=_GHCR_CHALLENGE),
    f"{_GHCR}/manifests/{_DEX_AMD64}": Recorded("ghcr_dex_amd64.json", bearer=_GHCR_CHALLENGE),
    f"{_GHCR}/blobs/{_DEX_CONFIG}": Recorded("ghcr_dex_config.json", bearer=_GHCR_CHALLENGE),
}

_PY = "https://hub.docker.com/v2/namespaces/library/repositories/python/tags"
_LAYERS = "https://hub.docker.com/v2/repositories/library"
_LEFT = {"x-ratelimit-remaining": "150"}
# Recorded 2026-12-31 (M73, D-85): python's official-images list, three of its slim tags
# (the listing trimmed to them), and the layers API's amd64 and arm64 entries of
# python:3.12.15-slim (off the list since 3.12.16), ubuntu:24.04 and busybox:1.37.
DISTRO_ROUTES: dict[str, str | Recorded] = {
    "https://raw.githubusercontent.com/docker-library/official-images/master/library/python": (
        "official_images_python.txt"
    ),
    f"{_PY}?name=slim&page_size=100&page=1": Recorded(
        "dockerhub_python_slim_tags.json", headers=_LEFT
    ),
    f"{_LAYERS}/python/tags/3.12.15-slim/images": Recorded(
        "dockerhub_python_3.12.15-slim_images.json", headers=_LEFT
    ),
    f"{_LAYERS}/ubuntu/tags/24.04/images": Recorded(
        "dockerhub_ubuntu_24.04_images.json", headers=_LEFT
    ),
    f"{_LAYERS}/busybox/tags/1.37/images": Recorded(
        "dockerhub_busybox_1.37_images.json", headers=_LEFT
    ),
}

ROUTES: dict[str, str | Recorded] = {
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
    **REGISTRY_ROUTES,
    **CONFIG_ROUTES,
    **DISTRO_ROUTES,
}


def recorded(
    routes: Mapping[str, str | Recorded] | None = None,
    *,
    calls: list[str] | None = None,
):
    """Routes are keyed by URL (`GET`) or `HEAD <url>`."""
    table = ROUTES if routes is None else routes

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        key = url if request.method == "GET" else f"{request.method} {url}"
        if calls is not None:
            calls.append(key)
        entry = table.get(key)
        if entry is None:
            return httpx.Response(404, text="not recorded")
        rec = Recorded(entry) if isinstance(entry, str) else entry
        if rec.bearer and not request.headers.get("authorization", "").startswith("Bearer "):
            return httpx.Response(401, headers={"www-authenticate": rec.bearer})
        body = (FIXTURES / rec.file).read_bytes() if rec.file else b""
        return httpx.Response(rec.status, content=body, headers=dict(rec.headers))

    return httpx.MockTransport(handler)


def run_with(transport: httpx.MockTransport, fn: Callable[[Http], object]):
    async def go():
        async with httpx.AsyncClient(transport=transport) as client:
            return await fn(Http(client))

    return asyncio.run(go())


# D-89 (M77): NVD, CISA KEV and FIRST EPSS, recorded 2026-12-31 for BIND (`isc:bind`): six
# CVEs on two pages of three (`nvd.PAGE_SIZE` set to 3), English descriptions only, without
# references; the CPE search keeps 15 `isc:bind` entries and the other products; the KEV
# catalog keeps CVE-2015-5477 and two others.
NVD_CVES = (
    "https://services.nvd.nist.gov/rest/json/cves/2.0?virtualMatchString=cpe:2.3:a:isc:bind:*"
    "&noRejected&resultsPerPage=3&startIndex={start}"
)
NVD_KEPT = ["CVE-2015-5477", "CVE-2026-1519", "CVE-2026-3593", "CVE-2026-13321"]
NVD_ROUTES: dict[str, str | Recorded] = {
    NVD_CVES.format(start=0): "nvd_bind_cves_p1.json",
    NVD_CVES.format(start=3): "nvd_bind_cves_p2.json",
    "https://services.nvd.nist.gov/rest/json/cpes/2.0?keywordSearch=BIND&resultsPerPage=500": (
        "nvd_cpe_bind.json"
    ),
    "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json": (
        "cisa_kev.json"
    ),
    f"https://api.first.org/data/v1/epss?cve={','.join(NVD_KEPT)}&limit=4": "epss_bind.json",
}
