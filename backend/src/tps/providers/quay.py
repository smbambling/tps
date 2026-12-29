"""Quay tags (anonymous `quay.io` API, D-72): active tags filtered by name, with push
dates and manifest digests, and one tag's current digest.

Quay publishes no numeric rate limit and answers 429 when exceeded; that becomes a
refresh failure naming Quay, and the last tags fetched are kept.
"""

from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from tps.providers.base import Http, HttpStatusError, ProviderError
from tps.schemas.evidence import ImageTag

NAME = "Quay"
API = "https://quay.io/api/v1/repository"
SITE = "https://quay.io/repository"
LIMIT = 100
MAX_PAGES = 5


def _split(repository: str) -> tuple[str, str]:
    parts = [p for p in repository.strip("/").split("/") if p]
    if len(parts) != 2:
        raise ProviderError(f"{NAME} needs namespace/repository, not {repository!r}")
    return parts[0], parts[1]


def page_url(repository: str) -> str:
    ns, repo = _split(repository)
    return f"{SITE}/{ns}/{repo}?tab=tags"


def _error(exc: HttpStatusError, repository: str) -> ProviderError:
    if exc.status_code == 429:
        return ProviderError(
            f"{NAME} {repository}: rate limit reached (HTTP 429); the last tags fetched are kept."
        )
    if exc.status_code in (401, 403, 404):
        return ProviderError(f"{NAME} lists no public repository {repository}")
    return ProviderError(f"{NAME} {repository}: HTTP {exc.status_code}")


def _tag(item: Any) -> ImageTag | None:
    if not isinstance(item, dict):
        return None
    name = item.get("name")
    if not isinstance(name, str) or not name:
        return None
    ts = item.get("start_ts")
    digest = item.get("manifest_digest")
    return ImageTag(
        name=name,
        pushed_on=datetime.fromtimestamp(ts, UTC).date() if isinstance(ts, int | float) else None,
        digest=digest if isinstance(digest, str) and digest else None,
    )


async def _page(http: Http, repository: str, query: str) -> dict[str, Any]:
    ns, repo = _split(repository)
    url = f"{API}/{quote(ns)}/{quote(repo)}/tag/?onlyActiveTags=true&limit={LIMIT}&{query}"
    try:
        data = await http.json(url)
    except HttpStatusError as exc:
        raise _error(exc, repository) from exc
    if not isinstance(data, dict) or not isinstance(data.get("tags"), list):
        raise ProviderError(f"{NAME} {repository}: unexpected response")
    return data


async def tags(http: Http, repository: str, name_filter: str) -> list[ImageTag]:
    """Active tags whose name contains `name_filter` (Quay's `like` filter), at most
    `MAX_PAGES` pages."""
    out: list[ImageTag] = []
    for page in range(1, MAX_PAGES + 1):
        data = await _page(
            http, repository, f"page={page}&filter_tag_name={quote('like:' + name_filter)}"
        )
        out.extend(t for t in map(_tag, data["tags"]) if t is not None)
        if data.get("has_additional") is not True:
            break
    return out


async def tag(http: Http, repository: str, name: str) -> ImageTag | None:
    """One active tag as Quay lists it now (None: the tag is gone)."""
    data = await _page(http, repository, f"specificTag={quote(name)}")
    return next((t for t in map(_tag, data["tags"]) if t is not None and t.name == name), None)
