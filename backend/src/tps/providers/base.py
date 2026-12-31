"""Shared HTTP access for evidence providers: one client, per-refresh response cache,
a concurrency cap overall and per host, one retry when a connection drops, and errors
normalized to `ProviderError`."""

import asyncio
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

# A dropped connection is retried; an HTTP error response (404, rate limit, …) never is.
RETRYABLE = (httpx.ConnectError, httpx.RemoteProtocolError)


class ProviderError(Exception):
    """A source could not be fetched or understood; its previous evidence is kept."""


class RateLimited(ProviderError):
    """D-85: the provider refused for its rate limit (a distro read then waits for a later
    refresh instead of failing)."""


class HttpStatusError(ProviderError):
    """An HTTP error response; providers may turn it into a clearer message."""

    def __init__(self, url: str, response: httpx.Response) -> None:
        super().__init__(f"{url}: HTTP {response.status_code}")
        self.url = url
        self.status_code = response.status_code
        self.headers = response.headers


_Key = tuple[str, str, tuple[tuple[str, str], ...]]


class Http:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        concurrency: int = 8,
        per_host: int = 2,
        retries: int = 1,
        retry_delay: float = 1.0,
    ) -> None:
        self.client = client
        self._sem = asyncio.Semaphore(concurrency)
        self._per_host = per_host
        self._host_sems: dict[str, asyncio.Semaphore] = {}
        self._retries = retries
        self._retry_delay = retry_delay
        self._cache: dict[_Key, asyncio.Future[httpx.Response]] = {}
        # D-85: each host's remaining-request count (`x-ratelimit-remaining`), the lowest
        # a successful reply stated during this refresh (Docker Hub's site API sends it).
        self.remaining: dict[str, int] = {}

    def _host_sem(self, url: str) -> asyncio.Semaphore:
        host = urlsplit(url).netloc.lower()
        if host not in self._host_sems:
            self._host_sems[host] = asyncio.Semaphore(self._per_host)
        return self._host_sems[host]

    async def _fetch(self, method: str, url: str, headers: Mapping[str, str]) -> httpx.Response:
        # Per-host slot first, so requests queued for a busy host don't hold global slots.
        async with self._host_sem(url), self._sem:
            for attempt in range(self._retries + 1):
                try:
                    resp = await self.client.request(
                        method, url, headers=dict(headers), follow_redirects=True
                    )
                    break
                except RETRYABLE as exc:
                    if attempt < self._retries:
                        await asyncio.sleep(self._retry_delay)
                        continue
                    raise ProviderError(f"{url}: {type(exc).__name__}") from exc
                except httpx.HTTPError as exc:
                    raise ProviderError(f"{url}: {type(exc).__name__}") from exc
            else:  # only when retries < 0: no attempt was made
                raise ProviderError(f"{url}: not fetched")
        if resp.status_code >= 400:
            raise HttpStatusError(url, resp)
        left = resp.headers.get("x-ratelimit-remaining", "").strip()
        if left.isdigit():
            host = urlsplit(url).netloc.lower()
            self.remaining[host] = min(int(left), self.remaining.get(host, int(left)))
        return resp

    async def get(self, url: str, headers: Mapping[str, str] | None = None) -> httpx.Response:
        return await self._cached("GET", url, headers)

    async def head(self, url: str, headers: Mapping[str, str] | None = None) -> httpx.Response:
        """A `HEAD` (a registry manifest's digest without pulling it, D-72)."""
        return await self._cached("HEAD", url, headers)

    async def _cached(
        self, method: str, url: str, headers: Mapping[str, str] | None
    ) -> httpx.Response:
        key = (method, url, tuple(sorted((headers or {}).items())))
        if key not in self._cache:
            self._cache[key] = asyncio.ensure_future(self._fetch(method, url, headers or {}))
        return await self._cache[key]

    async def json(self, url: str, headers: Mapping[str, str] | None = None) -> Any:
        resp = await self.get(url, headers)
        try:
            return resp.json()
        except ValueError as exc:
            raise ProviderError(f"{url}: response is not JSON") from exc

    async def text(self, url: str, headers: Mapping[str, str] | None = None) -> str:
        return (await self.get(url, headers)).text


def parse_date(value: Any) -> date | None:
    """ISO date or datetime string → date; anything else → None."""
    if not isinstance(value, str) or not value:
        return None
    try:
        if len(value) == 10:
            return date.fromisoformat(value)
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None
