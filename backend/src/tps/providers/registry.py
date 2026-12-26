"""Dispatch a catalog source reference to its provider (D-25)."""

from dataclasses import dataclass
from datetime import datetime

from tps.domain import currency
from tps.domain.sources import KUBERNETES_FALLBACK_KEY, SourceRef
from tps.providers import anitya, artifacthub, endoflife, github, gitlab, helm, k3s_rke2, rgs
from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider as P
from tps.schemas.common import label
from tps.schemas.evidence import ChartImagesEvidence, LifecycleEvidence, ReleaseEvidence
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
        case P.ANITYA:
            return await anitya.releases(http, pid, ref.key or "", now)
        case P.HELM:
            if not (product.chart_repo_url and product.chart_name):
                raise ProviderError("The chart repository URL and name are required")
            return await helm.releases(http, pid, product.chart_repo_url, product.chart_name, now)
    raise ProviderError(f"{ref} is not a release source")


@dataclass(frozen=True)
class ChartImages:
    """D-34: the Artifact Hub package behind a chart product (None: not listed) and the
    images its newest stable chart version declares."""

    key: str | None
    items: list[ChartImagesEvidence]


async def fetch_chart_images(
    http: Http, product: SoftwareProductDraft, ref: SourceRef, now: datetime
) -> ChartImages:
    if ref.provider == P.ARTIFACTHUB and ref.key:
        key: str | None = ref.key
    elif ref.provider == P.HELM and product.chart_repo_url and product.chart_name:
        key = await artifacthub.find(http, product.chart_repo_url, product.chart_name)
    else:
        raise ProviderError(f"{ref} has no chart upgrade signal")
    if key is None:
        return ChartImages(None, [])
    rels = await artifacthub.releases(http, product.product_id, key, now)
    newest = currency.newest_stable(rels)
    if newest is None:
        return ChartImages(key, [])
    images = await artifacthub.chart_images(http, key, newest.version)
    return ChartImages(
        key,
        [
            ChartImagesEvidence(
                product_id=product.product_id,
                chart_version=newest.version,
                images=images,
                provider_name=label(P.ARTIFACTHUB),
                source_url=artifacthub.page_url(key),
                retrieved_at=now,
            )
        ],
    )
