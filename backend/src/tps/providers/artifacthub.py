"""Artifact Hub (public API, no key) for Helm charts (D-33): chart versions with dates,
including OCI-hosted charts, and the images declared for one chart version.

Declared images only feed catalog suggestions (D-32); they never set an installed version.
"""

from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import quote

from tps.domain.find_sources import ArtifactHubPackage
from tps.providers.base import Http, HttpStatusError, ProviderError
from tps.schemas.common import EvidenceProvider, label
from tps.schemas.evidence import ReleaseEvidence
from tps.schemas.helm import ArtifactHubChart

API = "https://artifacthub.io/api/v1"
SITE = "https://artifacthub.io/packages/helm"


def page_url(key: str) -> str:
    return f"{SITE}/{key}"


def _split(key: str) -> tuple[str, str]:
    repo, _, chart = key.partition("/")
    if not repo or not chart:
        raise ProviderError(f"Artifact Hub needs repository/chart, not {key!r}")
    return repo, chart


async def _package(http: Http, key: str, version: str | None = None) -> dict[str, Any]:
    repo, chart = _split(key)
    url = f"{API}/packages/helm/{quote(repo)}/{quote(chart)}"
    if version:
        url += f"/{quote(version)}"
    try:
        data = await http.json(url)
    except HttpStatusError as exc:
        if exc.status_code == 404:
            what = f"{key} {version}" if version else key
            raise ProviderError(f"Artifact Hub lists no Helm chart {what}") from exc
        raise
    if not isinstance(data, dict):
        raise ProviderError(f"Artifact Hub {key}: unexpected response")
    return data


def _date(ts: Any) -> date | None:
    return datetime.fromtimestamp(ts, UTC).date() if isinstance(ts, int | float) else None


async def releases(http: Http, product_id: str, key: str, now: datetime) -> list[ReleaseEvidence]:
    data = await _package(http, key)
    versions = data.get("available_versions")
    if not isinstance(versions, list):
        raise ProviderError(f"Artifact Hub {key}: no versions listed")
    deprecated = data.get("deprecated") is True
    out: list[ReleaseEvidence] = []
    for v in versions:
        if not isinstance(v, dict):
            continue
        version = v.get("version")
        if not isinstance(version, str) or not version:
            continue
        out.append(
            ReleaseEvidence(
                product_id=product_id,
                version=version,
                released_on=_date(v.get("ts")),
                prerelease=v.get("prerelease") is True,
                provider_name=label(EvidenceProvider.ARTIFACTHUB),
                source_url=page_url(key),
                retrieved_at=now,
                chart_deprecated=deprecated,
            )
        )
    return out


async def chart(http: Http, key: str, version: str) -> ArtifactHubChart:
    """One chart version: its declared images and source links."""
    data = await _package(http, key, version)
    images = [
        i["image"]
        for i in data.get("containers_images") or []
        if isinstance(i, dict) and isinstance(i.get("image"), str) and i["image"]
    ]
    links = [
        link["url"]
        for link in data.get("links") or []
        if isinstance(link, dict) and isinstance(link.get("url"), str)
    ]
    home = data.get("home_url")
    if isinstance(home, str) and home:
        links.append(home)
    return ArtifactHubChart(
        key=key,
        version=version,
        page_url=page_url(key),
        deprecated=data.get("deprecated") is True,
        images=images,
        source_links=links,
    )


def fills(data: dict[str, Any]) -> dict[str, str]:
    """The chart repository URL and chart name of a package document (D-35)."""
    repo = data.get("repository")
    url = repo.get("url") if isinstance(repo, dict) else None
    name = data.get("name")
    out: dict[str, str] = {}
    if isinstance(url, str) and url:
        out["chart_repo_url"] = url
    if isinstance(name, str) and name:
        out["chart_name"] = name
    return out


async def package_fills(http: Http, key: str) -> dict[str, str]:
    return fills(await _package(http, key))


async def chart_images(http: Http, key: str, version: str) -> list[str]:
    return (await chart(http, key, version)).images


async def search(http: Http, name: str) -> list[ArtifactHubPackage]:
    """Helm chart packages whose name matches, for Find sources (D-34)."""
    url = f"{API}/packages/search?ts_query_web={quote(name)}&kind=0&limit=60"
    data = await http.json(url)
    packages = data.get("packages") if isinstance(data, dict) else None
    out: list[ArtifactHubPackage] = []
    for p in packages if isinstance(packages, list) else []:
        if not isinstance(p, dict) or not isinstance(p.get("name"), str):
            continue
        repo = p.get("repository")
        if not isinstance(repo, dict) or not isinstance(repo.get("name"), str):
            continue
        version, app = p.get("version"), p.get("app_version")
        out.append(
            ArtifactHubPackage(
                key=f"{repo['name']}/{p['name']}",
                name=p["name"],
                repo_url=str(repo.get("url") or ""),
                version=version if isinstance(version, str) else None,
                app_version=app if isinstance(app, str) else None,
            )
        )
    return out


def _norm_url(url: str) -> str:
    return url.strip().rstrip("/").casefold()


async def find(http: Http, repo_url: str, chart_name: str) -> str | None:
    """The `repository/chart` key of the Artifact Hub package for a chart repository URL
    and chart name, or None when Artifact Hub doesn't list it."""
    url = f"{API}/packages/search?ts_query_web={quote(chart_name)}&kind=0&limit=60"
    data = await http.json(url)
    packages = data.get("packages") if isinstance(data, dict) else None
    want = _norm_url(repo_url)
    for p in packages if isinstance(packages, list) else []:
        if not isinstance(p, dict) or p.get("name") != chart_name:
            continue
        repo = p.get("repository")
        if isinstance(repo, dict) and _norm_url(str(repo.get("url", ""))) == want:
            return f"{repo.get('name')}/{chart_name}"
    return None
