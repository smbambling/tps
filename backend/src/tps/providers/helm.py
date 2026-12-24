"""Helm repository `index.yaml` → chart version releases (HTTP(S) repositories only)."""

from datetime import datetime

import yaml

from tps.providers.base import Http, ProviderError, parse_date
from tps.schemas.common import EvidenceProvider, label
from tps.schemas.evidence import ReleaseEvidence


async def releases(
    http: Http, product_id: str, repo_url: str, chart: str, now: datetime
) -> list[ReleaseEvidence]:
    if not repo_url.startswith(("https://", "http://")):
        raise ProviderError(f"Only HTTP(S) chart repositories are supported ({repo_url})")
    url = f"{repo_url.rstrip('/')}/index.yaml"
    try:
        index = yaml.safe_load(await http.text(url))
    except yaml.YAMLError as exc:
        raise ProviderError(f"{url}: not a Helm index") from exc
    entries = index.get("entries") if isinstance(index, dict) else None
    if not isinstance(entries, dict):
        raise ProviderError(f"{url}: not a Helm index")
    versions = entries.get(chart)
    if not isinstance(versions, list):
        raise ProviderError(f"Chart {chart!r} is not in {url}")
    out = []
    for v in versions:
        version = v.get("version") if isinstance(v, dict) else None
        if not isinstance(version, str) or not version:
            continue
        created = v.get("created")
        out.append(
            ReleaseEvidence(
                product_id=product_id,
                version=version,
                released_on=parse_date(created if isinstance(created, str) else str(created or "")),
                provider_name=label(EvidenceProvider.HELM),
                source_url=url,
                retrieved_at=now,
            )
        )
    return out
