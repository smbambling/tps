"""FIRST EPSS (D-89): the probability of exploitation in the next 30 days, for the CVEs
kept, in batches by CVE ID."""

from collections.abc import Sequence
from typing import Any

from tps.providers.base import Http, HttpStatusError, ProviderError, parse_date
from tps.schemas.vulnerabilities import EpssScore

API = "https://api.first.org/data/v1/epss"
BATCH = 100  # keeps the URL under 2,000 characters


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def parse(data: Any) -> dict[str, EpssScore]:
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ProviderError("FIRST EPSS sent an unexpected response")
    out: dict[str, EpssScore] = {}
    for d in items:
        if not isinstance(d, dict) or not isinstance(d.get("cve"), str):
            continue
        p, pct = _float(d.get("epss")), _float(d.get("percentile"))
        if p is None or pct is None:
            continue
        out[d["cve"]] = EpssScore(
            cve_id=d["cve"], probability=p, percentile=pct, scored_on=parse_date(d.get("date"))
        )
    return out


async def scores(http: Http, cve_ids: Sequence[str]) -> dict[str, EpssScore]:
    out: dict[str, EpssScore] = {}
    ids = list(dict.fromkeys(cve_ids))
    for i in range(0, len(ids), BATCH):
        batch = ids[i : i + BATCH]
        try:
            data = await http.json(f"{API}?cve={','.join(batch)}&limit={len(batch)}")
        except HttpStatusError as exc:
            raise ProviderError(f"FIRST EPSS answered HTTP {exc.status_code}") from exc
        out |= parse(data)
    return out
