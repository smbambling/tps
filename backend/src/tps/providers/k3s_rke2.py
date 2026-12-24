"""K3s/RKE2 release channels (latest per minor), falling back to the GitHub repository.

Channels give the newest version of each minor line (no dates). The repository adds
dated releases, which also feed the N−2 rule. Either half may fail on its own; the
source fails only when both do.
"""

import re
from datetime import datetime

from tps.domain.sources import CHANNEL_REPOS
from tps.providers import github
from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider, label
from tps.schemas.evidence import ReleaseEvidence

CHANNELS = {
    EvidenceProvider.K3S_CHANNELS: "https://update.k3s.io/v1-release/channels",
    EvidenceProvider.RKE2_CHANNELS: "https://update.rke2.io/v1-release/channels",
}
_MINOR_CHANNEL = re.compile(r"^v\d+\.\d+$")


async def _channels(
    http: Http, product_id: str, provider: EvidenceProvider, now: datetime
) -> list[ReleaseEvidence]:
    url = CHANNELS[provider]
    data = await http.json(url)
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ProviderError(f"{label(provider)}: unexpected response")
    out = []
    for ch in items:
        if not isinstance(ch, dict):
            continue
        cid, latest = ch.get("id"), ch.get("latest")
        if isinstance(cid, str) and _MINOR_CHANNEL.match(cid) and isinstance(latest, str):
            out.append(
                ReleaseEvidence(
                    product_id=product_id,
                    version=latest,
                    provider_name=label(provider),
                    source_url=url,
                    retrieved_at=now,
                )
            )
    return out


async def releases(
    http: Http, product_id: str, provider: EvidenceProvider, now: datetime
) -> list[ReleaseEvidence]:
    errors: list[str] = []
    out: list[ReleaseEvidence] = []
    try:
        out += await _channels(http, product_id, provider, now)
    except ProviderError as exc:
        errors.append(str(exc))
    try:
        out += await github.releases(http, product_id, CHANNEL_REPOS[provider], now)
    except ProviderError as exc:
        errors.append(str(exc))
    if len(errors) == 2:
        raise ProviderError("; ".join(errors))
    return out
