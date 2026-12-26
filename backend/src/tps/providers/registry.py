"""Dispatch a catalog source reference to its provider (D-25)."""

from datetime import datetime

from tps.domain.sources import KUBERNETES_FALLBACK_KEY, SourceRef
from tps.providers import artifacthub, endoflife, github, gitlab, helm, k3s_rke2, rgs
from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider as P
from tps.schemas.evidence import LifecycleEvidence, ReleaseEvidence
from tps.schemas.inventory import SoftwareProductDraft


async def fetch_lifecycle(
    http: Http, product_id: str, ref: SourceRef, now: datetime
) -> list[LifecycleEvidence]:
    match ref.provider:
        case P.ENDOFLIFE:
            return await endoflife.lifecycle(http, product_id, ref.key or "", now)
        case P.RGS:
            return await rgs.lifecycle(http, product_id, ref.key or "", now)
        case P.KUBERNETES_FALLBACK:
            return await endoflife.lifecycle(
                http, product_id, KUBERNETES_FALLBACK_KEY, now, fallback=True
            )
    raise ProviderError(f"{ref} is not a fetched lifecycle source")


async def fetch_releases(
    http: Http, product: SoftwareProductDraft, ref: SourceRef, now: datetime
) -> list[ReleaseEvidence]:
    pid = product.product_id
    match ref.provider:
        case P.ENDOFLIFE:
            return await endoflife.releases(http, pid, ref.key or "", now)
        case P.K3S_CHANNELS | P.RKE2_CHANNELS:
            return await k3s_rke2.releases(http, pid, ref.provider, now)
        case P.GITHUB:
            return await github.releases(http, pid, ref.key or "", now, feed_fallback=True)
        case P.GITLAB:
            return await gitlab.releases(http, pid, ref.key or "", now)
        case P.ARTIFACTHUB:
            return await artifacthub.releases(http, pid, ref.key or "", now)
        case P.HELM:
            if not (product.chart_repo_url and product.chart_name):
                raise ProviderError("The chart repository URL and name are required")
            return await helm.releases(http, pid, product.chart_repo_url, product.chart_name, now)
    raise ProviderError(f"{ref} is not a release source")
