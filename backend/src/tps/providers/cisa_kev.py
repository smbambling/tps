"""CISA's Known Exploited Vulnerabilities catalog (D-89): one JSON download a run."""

from typing import Any

from tps.providers.base import Http, HttpStatusError, ProviderError, parse_date
from tps.schemas.vulnerabilities import KevEntry

FEED = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


def parse(data: Any) -> dict[str, KevEntry]:
    items = data.get("vulnerabilities") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ProviderError("The CISA KEV catalog has an unexpected shape")
    out: dict[str, KevEntry] = {}
    for v in items:
        if not isinstance(v, dict) or not isinstance(v.get("cveID"), str):
            continue
        added = parse_date(v.get("dateAdded"))
        if added is None:
            continue
        cve_id = v["cveID"].strip().upper()
        out[cve_id] = KevEntry(
            cve_id=cve_id,
            date_added=added,
            due_date=parse_date(v.get("dueDate")),
            ransomware=str(v.get("knownRansomwareCampaignUse", "")).casefold() == "known",
        )
    return out


async def catalog(http: Http) -> dict[str, KevEntry]:
    try:
        return parse(await http.json(FEED))
    except HttpStatusError as exc:
        raise ProviderError(f"The CISA KEV catalog answered HTTP {exc.status_code}") from exc
