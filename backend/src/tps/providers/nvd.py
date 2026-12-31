"""NVD (D-89): the CVE API 2.0 by `virtualMatchString`, and the CPE dictionary search for
Find. No API key in v1: every request waits for NVD's public limit (5 in 30 seconds)."""

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import quote

from tps.providers.base import Http, HttpStatusError, ProviderError, RateLimited, parse_date
from tps.schemas.vulnerabilities import CpeEntry, CpeRange, CvssScore, NvdCve

CVE_API = "https://services.nvd.nist.gov/rest/json/cves/2.0"
CPE_API = "https://services.nvd.nist.gov/rest/json/cpes/2.0"
PAGE_SIZE = 2000  # NVD's largest CVE page
CPE_PAGE_SIZE = 500
PUBLIC_LIMIT = 5
PUBLIC_WINDOW = 30.0
_METRICS = (("cvssMetricV40", "4.0"), ("cvssMetricV31", "3.1"), ("cvssMetricV30", "3.0"))


class Pacer:
    """At most `limit` requests started in any `window` seconds (NVD's rolling window),
    with a little room so a request NVD clocks late is not refused."""

    def __init__(
        self,
        limit: int = PUBLIC_LIMIT,
        window: float = PUBLIC_WINDOW,
        *,
        margin: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.limit = limit
        self.window = window + margin
        self._clock = clock
        self._sleep = sleep
        self._starts: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            while True:
                now = self._clock()
                while self._starts and now - self._starts[0] >= self.window:
                    self._starts.popleft()
                if len(self._starts) < self.limit:
                    self._starts.append(now)
                    return
                await self._sleep(self.window - (now - self._starts[0]))


def _message(exc: HttpStatusError) -> ProviderError:
    """NVD states why in a `message` header; 403 and 429 are its rate limit."""
    said = (exc.headers.get("message") or "").strip()
    if exc.status_code in (403, 429):
        why = f": {said}" if said else ""
        return RateLimited(
            f"NVD refused the request for its rate limit (HTTP {exc.status_code}){why}"
        )
    return ProviderError(f"NVD answered HTTP {exc.status_code}" + (f": {said}" if said else ""))


async def _get(http: Http, pacer: Pacer, url: str) -> dict[str, Any]:
    await pacer.wait()
    try:
        data = await http.json(url)
    except HttpStatusError as exc:
        raise _message(exc) from exc
    if not isinstance(data, dict):
        raise ProviderError("NVD sent an unexpected response")
    return data


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _scores(metrics: Any) -> list[CvssScore]:
    out: list[CvssScore] = []
    if not isinstance(metrics, dict):
        return out
    for key, version in _METRICS:
        items = metrics.get(key)
        for m in items if isinstance(items, list) else []:
            data = m.get("cvssData") if isinstance(m, dict) else None
            score = data.get("baseScore") if isinstance(data, dict) else None
            if not isinstance(score, (int, float)):
                continue
            out.append(
                CvssScore(
                    version=version,
                    score=float(score),
                    source=_str(m.get("source")),
                    primary=m.get("type") == "Primary",
                )
            )
    return out


def _vendor_product(criteria: str) -> str | None:
    fields = criteria.split(":")
    return f"{fields[3]}:{fields[4]}" if len(fields) > 4 else None


def _ranges(configurations: Any, cpe: str) -> list[CpeRange]:
    """The vulnerable `cpeMatch` entries naming this vendor and product."""
    out: list[CpeRange] = []
    for conf in configurations if isinstance(configurations, list) else []:
        nodes = conf.get("nodes") if isinstance(conf, dict) else None
        for node in nodes if isinstance(nodes, list) else []:
            matches = node.get("cpeMatch") if isinstance(node, dict) else None
            for m in matches if isinstance(matches, list) else []:
                if not isinstance(m, dict) or m.get("vulnerable") is not True:
                    continue
                criteria = _str(m.get("criteria"))
                if criteria is None or _vendor_product(criteria.lower()) != cpe:
                    continue
                out.append(
                    CpeRange(
                        criteria=criteria,
                        start_including=_str(m.get("versionStartIncluding")),
                        start_excluding=_str(m.get("versionStartExcluding")),
                        end_including=_str(m.get("versionEndIncluding")),
                        end_excluding=_str(m.get("versionEndExcluding")),
                    )
                )
    return out


def _description(items: Any) -> str:
    for d in items if isinstance(items, list) else []:
        if isinstance(d, dict) and d.get("lang") == "en" and isinstance(d.get("value"), str):
            return " ".join(str(d["value"]).split())
    return ""


def parse_cve(item: Any, cpe: str) -> NvdCve | None:
    cve = item.get("cve") if isinstance(item, dict) else None
    if not isinstance(cve, dict):
        return None
    cve_id = _str(cve.get("id"))
    published = parse_date(cve.get("published"))
    if cve_id is None or published is None:
        return None
    return NvdCve(
        cve_id=cve_id,
        published=published,
        status=_str(cve.get("vulnStatus")) or "",
        description=_description(cve.get("descriptions")),
        scores=_scores(cve.get("metrics")),
        ranges=_ranges(cve.get("configurations"), cpe),
    )


async def cves(http: Http, pacer: Pacer, match: str, cpe: str) -> list[NvdCve]:
    """Every CVE NVD matches to the CPE, paged, rejected ones left out by NVD. No date
    parameters: NVD caps a date range at 120 days, so the window is applied after."""
    out: list[NvdCve] = []
    start = 0
    while True:
        url = (
            f"{CVE_API}?virtualMatchString={quote(match, safe=':*')}&noRejected"
            f"&resultsPerPage={PAGE_SIZE}&startIndex={start}"
        )
        data = await _get(http, pacer, url)
        items = data.get("vulnerabilities")
        total = data.get("totalResults")
        if not isinstance(items, list) or not isinstance(total, int):
            raise ProviderError("NVD sent an unexpected CVE response")
        out += [c for i in items if (c := parse_cve(i, cpe)) is not None]
        start += len(items)
        if not items or start >= total:
            return out


async def cpe_search(http: Http, pacer: Pacer, name: str) -> list[CpeEntry]:
    """Find (D-89 §2): NVD's CPE dictionary entries whose title or name has the words."""
    url = f"{CPE_API}?keywordSearch={quote(name.strip())}&resultsPerPage={CPE_PAGE_SIZE}"
    data = await _get(http, pacer, url)
    items = data.get("products")
    if not isinstance(items, list):
        raise ProviderError("NVD sent an unexpected CPE response")
    out: list[CpeEntry] = []
    for i in items:
        cpe = i.get("cpe") if isinstance(i, dict) else None
        if not isinstance(cpe, dict) or not isinstance(cpe.get("cpeName"), str):
            continue
        titles = cpe.get("titles")
        title = next(
            (
                t["title"]
                for t in (titles if isinstance(titles, list) else [])
                if isinstance(t, dict) and t.get("lang") == "en" and isinstance(t.get("title"), str)
            ),
            None,
        )
        out.append(
            CpeEntry(
                cpe_name=str(cpe["cpeName"]).lower(),
                title=title,
                deprecated=cpe.get("deprecated") is True,
            )
        )
    return out
