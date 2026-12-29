"""Dispatch a catalog source reference to its provider (D-25)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from tps.domain import currency, image_tags
from tps.domain.sources import KUBERNETES_FALLBACK_KEY, SourceRef
from tps.providers import (
    anitya,
    artifacthub,
    dockerhub,
    endoflife,
    github,
    gitlab,
    helm,
    k3s_rke2,
    quay,
    rgs,
)
from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider as P
from tps.schemas.common import label
from tps.schemas.evidence import (
    ChartImagesEvidence,
    ImageTag,
    ImageTagsEvidence,
    LifecycleEvidence,
    ReleaseEvidence,
)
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


def image_tags_ref(product: SoftwareProductDraft) -> SourceRef | None:
    """D-72: the registry an image product's tags are fetched from (None: one TPS can't
    query yet, or no repository). A mirror is never asked: the upstream repository is."""
    up = image_tags.upstream(product.image_repository)
    if up is None or up.registry is None:
        return None
    return SourceRef(P.DOCKERHUB if up.registry == "dockerhub" else P.QUAY, up.path)


async def fetch_image_tags(
    http: Http, product: SoftwareProductDraft, ref: SourceRef, in_use: Iterable[str], now: datetime
) -> ImageTagsEvidence:
    """One name-filtered query per tag line in use, then each installed tag on its own when
    a line's query didn't list it (its current digest)."""
    if ref.provider not in (P.DOCKERHUB, P.QUAY) or not ref.key:
        raise ProviderError(f"{ref} is not an image tag source")
    mod = dockerhub if ref.provider == P.DOCKERHUB else quay
    path = ref.key
    installed = sorted(set(in_use))
    found: dict[str, ImageTag] = {}
    filters = sorted({image_tags.query_filter(t) for t in installed})
    for name_filter in filters:
        for t in await mod.tags(http, path, name_filter):
            found.setdefault(t.name, t)
    for name in installed:
        if name not in found and (t := await mod.tag(http, path, name)) is not None:
            found[name] = t
    return ImageTagsEvidence(
        product_id=product.product_id,
        provider_name=label(ref.provider),
        tags=list(found.values()),
        filters=filters,
        source_url=mod.page_url(path),
        retrieved_at=now,
    )
