"""Dispatch a catalog source reference to its provider (D-25)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from tps.domain import currency, image_config, image_tags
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
    oci,
    official_images,
    quay,
    rgs,
)
from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider as P
from tps.schemas.common import label
from tps.schemas.evidence import (
    ChartImagesEvidence,
    ImageConfigEvidence,
    ImageTag,
    ImageTagsEvidence,
    LifecycleEvidence,
    OfficialEntry,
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


_TAG_PROVIDERS = {"dockerhub": P.DOCKERHUB, "quay": P.QUAY, "registry": P.REGISTRY}


def image_tags_ref(product: SoftwareProductDraft) -> SourceRef | None:
    """D-72: the registry an image product's tags are fetched from (None: no repository).
    A mirror is never asked: the upstream repository is. Docker Hub and Quay are keyed by
    path, any other registry (M51b) by `host/path`."""
    up = image_tags.upstream(product.image_repository)
    if up is None:
        return None
    key = up.path if up.registry != "registry" else f"{up.host}/{up.path}"
    return SourceRef(_TAG_PROVIDERS[up.registry], key)


async def fetch_image_tags(
    http: Http, product: SoftwareProductDraft, ref: SourceRef, in_use: Iterable[str], now: datetime
) -> tuple[ImageTagsEvidence, str | None]:
    """The image's tags and a note for the refresh results (or None). Docker Hub and Quay:
    one name-filtered query per tag line in use, then each installed tag on its own when a
    line's query didn't list it (its current digest). Any other registry (M51b): the whole
    tag list, kept to the lines in use, and a manifest `HEAD` per installed tag; a login
    demanded is stored as Tags not checked. A Docker Hub official image also reads the
    official-images list (No longer rebuilt); failing to read it only drops that note."""
    if not ref.key or ref.provider not in (P.DOCKERHUB, P.QUAY, P.REGISTRY):
        raise ProviderError(f"{ref} is not an image tag source")
    installed = sorted(set(in_use))
    filters = sorted({image_tags.query_filter(t) for t in installed})
    found: dict[str, ImageTag] = {}
    not_checked: str | None = None
    note: str | None = None
    if ref.provider == P.REGISTRY:
        host, _, path = ref.key.partition("/")
        provider_name, source_url = host, oci.page_url(host, path)
        try:
            listing, digests = await oci.tagged(http, host, path, installed)
        except oci.LoginRequired as exc:
            not_checked = str(exc)
            note = f"{exc}; TPS uses no credentials, so its tags are not checked."
        else:
            for t in listing.tags:
                if image_tags.kept(t, filters, installed):
                    d = digests.get(t.name)
                    found.setdefault(t.name, t.model_copy(update={"digest": d}) if d else t)
            if listing.truncated:
                n = oci.PAGE_SIZE * oci.MAX_PAGES
                not_checked = f"{host} lists more than {n:,} tags; TPS reads at most {n:,}"
                note = f"{not_checked}, so the newest may be past them: tags not checked."
    else:
        mod = dockerhub if ref.provider == P.DOCKERHUB else quay
        provider_name, source_url = label(ref.provider), mod.page_url(ref.key)
        for name_filter in filters:
            for t in await mod.tags(http, ref.key, name_filter):
                found.setdefault(t.name, t)
        for name in installed:
            if name not in found and (t := await mod.tag(http, ref.key, name)) is not None:
                found[name] = t
    official: list[str] | None = None
    entries: list[OfficialEntry] | None = None
    up = image_tags.upstream(product.image_repository)
    if ref.provider == P.DOCKERHUB and up is not None and up.official_name:
        try:
            entries = await official_images.read(http, up.official_name)
            official = (
                None if entries is None else list(dict.fromkeys(t for e in entries for t in e.tags))
            )
        except ProviderError as exc:
            note = f"{exc}: No longer rebuilt is not shown until it can be read."
    return (
        ImageTagsEvidence(
            product_id=product.product_id,
            provider_name=provider_name,
            tags=list(found.values()),
            filters=filters,
            not_checked=not_checked,
            official_tags=official,
            official_entries=entries,
            source_url=source_url,
            retrieved_at=now,
        ),
        note,
    )


async def fetch_image_config(
    http: Http, product: SoftwareProductDraft, ref: SourceRef, tag: str, digest: str, now: datetime
) -> ImageConfigEvidence | None:
    """D-84: what one overwritten tag's build steps say it ships, read once per `digest`
    (D-85: and the distro its first steps name)
    (the tag's digest on its tags evidence). Docker Hub: its layers API (the site API, not
    a pull). Quay and any other registry: the standard registry API's manifest and config
    blob. None: the tag is gone. TPS never pulls a layer, builds or runs an image."""
    if not ref.key or ref.provider not in (P.DOCKERHUB, P.QUAY, P.REGISTRY):
        raise ProviderError(f"{ref} is not an image tag source")
    if ref.provider == P.DOCKERHUB:
        found = await dockerhub.build_steps(http, ref.key, tag)
        if found is None:
            return None
        platform, steps, env, url = found.platform, found.steps, [], found.source_url
        labels: dict[str, str] = {}
        provider_name = label(P.DOCKERHUB)
    else:
        host, path = ("quay.io", ref.key) if ref.provider == P.QUAY else ref.key.split("/", 1)
        cfg = await oci.config(http, host, path, tag)
        if cfg is None:
            return None
        platform, steps, env, labels = cfg.platform, cfg.steps, cfg.env, cfg.labels
        url = quay.page_url(ref.key) if ref.provider == P.QUAY else oci.page_url(host, path)
        provider_name = label(P.QUAY) if ref.provider == P.QUAY else host
    return ImageConfigEvidence(
        product_id=product.product_id,
        tag=tag,
        digest=digest,
        platform=platform,
        variables=image_config.version_variables(steps, env),
        distro=image_config.distro_from_steps(steps, labels),
        distro_checked=True,
        provider_name=provider_name,
        source_url=url,
        retrieved_at=now,
    )


async def read_image_now(
    http: Http, product: SoftwareProductDraft, ref: SourceRef, tag: str, now: datetime
) -> tuple[str | None, ImageConfigEvidence | None]:
    """D-86, Read from image: one tag's current digest from the registry, then D-84's build
    steps at that digest; (None, None) when the tag is gone. Docker Hub and Quay: the tag's
    entry, then the steps (two requests on Docker Hub); any other registry: a manifest
    `HEAD`, then the manifest and config. Nothing is stored; TPS never pulls an image."""
    if not ref.key or ref.provider not in (P.DOCKERHUB, P.QUAY, P.REGISTRY):
        raise ProviderError(f"{ref} is not an image tag source")
    if ref.provider == P.REGISTRY:
        host, _, path = ref.key.partition("/")
        digest = await oci.digest(http, host, path, tag)
    else:
        mod = dockerhub if ref.provider == P.DOCKERHUB else quay
        found = await mod.tag(http, ref.key, tag)
        digest = found.digest if found is not None else None
    if not digest:
        return None, None
    return digest, await fetch_image_config(http, product, ref, tag, digest, now)
