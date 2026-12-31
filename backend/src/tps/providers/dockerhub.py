"""Docker Hub tags (anonymous Hub API, D-72): name-filtered tag lists with push dates and
digests, and one tag's current digest. Listing tags is not a pull (no manifest `GET`).

The Hub API allows 180 requests a minute per IP; a 429 becomes a refresh failure naming
Docker Hub, and the last tags fetched are kept. Each reply's `x-ratelimit-remaining` is
kept by `Http.remaining` for D-85's distro-read budget.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from tps.providers.base import Http, HttpStatusError, ProviderError, RateLimited, parse_date
from tps.schemas.evidence import ImageTag

NAME = "Docker Hub"
API = "https://hub.docker.com/v2/namespaces"
SITE = "https://hub.docker.com"
PAGE_SIZE = 100
MAX_PAGES = 5


def _split(repository: str) -> tuple[str, str]:
    """`postgres` → (`library`, `postgres`); `bitnami/redis` → (`bitnami`, `redis`)."""
    parts = [p for p in repository.strip("/").split("/") if p]
    if len(parts) == 1:
        return "library", parts[0]
    if len(parts) == 2:
        return parts[0], parts[1]
    raise ProviderError(f"{NAME} needs namespace/repository, not {repository!r}")


def page_url(repository: str) -> str:
    ns, repo = _split(repository)
    return f"{SITE}/_/{repo}/tags" if ns == "library" else f"{SITE}/r/{ns}/{repo}/tags"


def _error(
    exc: HttpStatusError, repository: str, kept: str = "the last tags fetched are kept"
) -> ProviderError:
    if exc.status_code == 429:
        reset = exc.headers.get("x-ratelimit-reset", "")
        when = (
            f" until {datetime.fromtimestamp(int(reset), UTC):%H:%M} UTC" if reset.isdigit() else ""
        )
        return RateLimited(
            f"{NAME} {repository}: rate limit reached (180 requests a minute){when}; {kept}."
        )
    if exc.status_code == 404:
        return ProviderError(f"{NAME} lists no repository {repository}")
    return ProviderError(f"{NAME} {repository}: HTTP {exc.status_code}")


def _tag(item: Any) -> ImageTag | None:
    if not isinstance(item, dict):
        return None
    name = item.get("name")
    if not isinstance(name, str) or not name:
        return None
    digest = item.get("digest")
    return ImageTag(
        name=name,
        pushed_on=parse_date(item.get("tag_last_pushed")) or parse_date(item.get("last_updated")),
        digest=digest if isinstance(digest, str) and digest else None,
    )


async def _json(http: Http, url: str, repository: str) -> Any:
    try:
        return await http.json(url)
    except HttpStatusError as exc:
        raise _error(exc, repository) from exc


async def tags(http: Http, repository: str, name_filter: str) -> list[ImageTag]:
    """Tags whose name contains `name_filter` (Hub's own substring filter), newest pushed
    first as Hub lists them, at most `MAX_PAGES` pages."""
    ns, repo = _split(repository)
    base = f"{API}/{quote(ns)}/repositories/{quote(repo)}/tags"
    out: list[ImageTag] = []
    for page in range(1, MAX_PAGES + 1):
        url = f"{base}?name={quote(name_filter)}&page_size={PAGE_SIZE}&page={page}"
        data = await _json(http, url, repository)
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise ProviderError(f"{NAME} {repository}: unexpected response")
        out.extend(t for t in map(_tag, results) if t is not None)
        if not data.get("next"):
            break
    return out


async def tag(http: Http, repository: str, name: str) -> ImageTag | None:
    """One tag as Hub lists it now (None: the tag is gone)."""
    ns, repo = _split(repository)
    url = f"{API}/{quote(ns)}/repositories/{quote(repo)}/tags/{quote(name)}"
    try:
        data = await http.json(url)
    except HttpStatusError as exc:
        if exc.status_code == 404:
            return None
        raise _error(exc, repository) from exc
    found = _tag(data)
    if found is None:
        raise ProviderError(f"{NAME} {repository}:{name}: unexpected response")
    return found


# --- D-84: an overwritten tag's build steps ---

LAYERS_API = "https://hub.docker.com/v2/repositories"
PLATFORM = ("linux", "amd64")


@dataclass(frozen=True)
class Steps:
    """One platform's build steps as Docker Hub's layers page lists them."""

    platform: str  # `linux/amd64`
    digest: str | None  # that platform's image digest
    steps: list[str]
    source_url: str


def layers_url(repository: str, tag: str, digest: str | None = None) -> str:
    ns, repo = _split(repository)
    url = f"{SITE}/layers/{ns}/{repo}/{tag}"
    return f"{url}/images/{digest.replace(':', '-')}" if digest else url


async def build_steps(http: Http, repository: str, tag: str) -> Steps | None:
    """The tag's build steps for `linux/amd64` (else the first platform listed), from the
    layers API Docker Hub's layers page uses: the site API, not a pull. None: the tag is
    gone or lists no image."""
    ns, repo = _split(repository)
    url = f"{LAYERS_API}/{quote(ns)}/{quote(repo)}/tags/{quote(tag)}/images"
    try:
        data = await http.json(url)
    except HttpStatusError as exc:
        if exc.status_code == 404:
            return None
        raise _error(exc, repository, "the last reading is kept") from exc
    if not isinstance(data, list):
        raise ProviderError(f"{NAME} {repository}:{tag}: unexpected layers response")
    images = [i for i in data if isinstance(i, dict)]
    pick = next(
        (i for i in images if (i.get("os"), i.get("architecture")) == PLATFORM), None
    ) or next(iter(images), None)
    if pick is None:
        return None
    layers = pick.get("layers")
    steps = [
        str(x.get("instruction"))
        for x in (layers if isinstance(layers, list) else [])
        if isinstance(x, dict) and isinstance(x.get("instruction"), str)
    ]
    digest = pick.get("digest") if isinstance(pick.get("digest"), str) else None
    return Steps(
        platform=f"{pick.get('os')}/{pick.get('architecture')}",
        digest=digest,
        steps=steps,
        source_url=layers_url(repository, tag, digest),
    )
