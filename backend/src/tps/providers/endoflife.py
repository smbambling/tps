"""endoflife.date v1 API → lifecycle dates per release, and the latest version per release."""

from datetime import datetime
from typing import Any

from tps.domain.sources import EndoflifeProduct
from tps.providers.base import Http, ProviderError, parse_date
from tps.schemas.common import EvidenceProvider, LifecycleStatus, label
from tps.schemas.evidence import LifecycleEvidence, ReleaseEvidence

BASE = "https://endoflife.date/api/v1/products"


async def _releases(http: Http, key: str) -> tuple[list[dict[str, Any]], str]:
    data = await http.json(f"{BASE}/{key}")
    try:
        result = data["result"]
        return list(result["releases"]), result.get("links", {}).get(
            "html"
        ) or f"https://endoflife.date/{key}"
    except (KeyError, TypeError) as exc:
        raise ProviderError(f"endoflife.date {key}: unexpected response") from exc


def _date(rel: dict[str, Any], field: str) -> Any:
    return parse_date(rel.get(field))


async def lifecycle(
    http: Http,
    product_id: str,
    key: str,
    now: datetime,
    *,
    fallback: bool = False,
) -> list[LifecycleEvidence]:
    releases, url = await _releases(http, key)
    provider = label(
        EvidenceProvider.KUBERNETES_FALLBACK if fallback else EvidenceProvider.ENDOFLIFE
    )
    out = []
    for rel in releases:
        name = rel.get("name")
        if not isinstance(name, str) or not name:
            continue
        eol = _date(rel, "eolFrom")
        eoas = _date(rel, "eoasFrom")
        phase = None
        is_eol = rel.get("isEol")
        if eol is None and eoas is None and rel.get("isEoas") is True and rel.get("isEol") is False:
            phase = LifecycleStatus.MAINTENANCE
        out.append(
            LifecycleEvidence(
                product_id=product_id,
                version_line=name,
                released_on=_date(rel, "releaseDate"),
                maintenance_from=eoas,
                support_end_date=eol,
                extended_end_date=_date(rel, "eoesFrom"),
                phase=phase,
                is_supported=(not is_eol) if eol is None and isinstance(is_eol, bool) else None,
                provider_name=provider,
                is_fallback=fallback,
                source_url=url,
                retrieved_at=now,
            )
        )
    return out


async def releases(http: Http, product_id: str, key: str, now: datetime) -> list[ReleaseEvidence]:
    rels, url = await _releases(http, key)
    out = []
    for rel in rels:
        latest = rel.get("latest") or {}
        version = latest.get("name") if isinstance(latest, dict) else None
        if not isinstance(version, str) or not version:
            continue
        out.append(
            ReleaseEvidence(
                product_id=product_id,
                version=version,
                released_on=parse_date(latest.get("date")),
                provider_name=label(EvidenceProvider.ENDOFLIFE),
                source_url=latest.get("link") or url,
                retrieved_at=now,
            )
        )
    return out


async def product_list(http: Http) -> list[EndoflifeProduct]:
    """Every endoflife.date product with its label and aliases."""
    data = await http.json(BASE)
    try:
        products = data["result"]
    except (KeyError, TypeError) as exc:
        raise ProviderError("endoflife.date products: unexpected response") from exc
    out = []
    for p in products:
        name = p.get("name") if isinstance(p, dict) else None
        if not isinstance(name, str) or not name:
            continue
        aliases = tuple(a for a in (p.get("aliases") or ()) if isinstance(a, str) and a)
        lbl = p.get("label")
        out.append(EndoflifeProduct(name, lbl if isinstance(lbl, str) and lbl else name, aliases))
    return out


async def product_names(http: Http) -> dict[str, str]:
    """Every endoflife.date product name and alias (lower-case) → its product name."""
    out: dict[str, str] = {}
    for p in await product_list(http):
        for alias in (p.name, *p.aliases):
            out.setdefault(alias.casefold(), p.name)
    return out
