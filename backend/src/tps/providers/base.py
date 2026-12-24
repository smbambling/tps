"""Shared HTTP access for evidence providers: one client, per-refresh response cache,
a concurrency cap, and errors normalized to `ProviderError`."""

import asyncio
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

import httpx


class ProviderError(Exception):
    """A source could not be fetched or understood; its previous evidence is kept."""


_Key = tuple[str, tuple[tuple[str, str], ...]]


class Http:
    def __init__(self, client: httpx.AsyncClient, *, concurrency: int = 8) -> None:
        self.client = client
        self._sem = asyncio.Semaphore(concurrency)
        self._cache: dict[_Key, asyncio.Future[httpx.Response]] = {}

    async def _fetch(self, url: str, headers: Mapping[str, str]) -> httpx.Response:
        async with self._sem:
            try:
                resp = await self.client.get(url, headers=dict(headers), follow_redirects=True)
            except httpx.HTTPError as exc:
                raise ProviderError(f"{url}: {type(exc).__name__}") from exc
        if resp.status_code >= 400:
            raise ProviderError(f"{url}: HTTP {resp.status_code}")
        return resp

    async def get(self, url: str, headers: Mapping[str, str] | None = None) -> httpx.Response:
        key = (url, tuple(sorted((headers or {}).items())))
        if key not in self._cache:
            self._cache[key] = asyncio.ensure_future(self._fetch(url, headers or {}))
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
