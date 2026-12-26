"""Helm discovery (read-only: fetch the exact chart, parse, match) and adoption drafts.

Uploaded values and manifests are parsed and discarded; nothing is stored. Adoption
returns an unsaved draft that the editor saves through preview → save (D-27).
"""

import asyncio
import logging
from dataclasses import dataclass

from pydantic import ValidationError
from sqlalchemy.orm import Session

from tps.domain import helm, helm_catalog
from tps.domain import sources as source_refs
from tps.domain.sources import AnityaProject
from tps.importers import helm_chart
from tps.providers import anitya, artifacthub, endoflife
from tps.providers import helm as helm_provider
from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider, PackageType
from tps.schemas.helm import (
    ArtifactHubChart,
    HelmAdoptRequest,
    HelmAdoptResult,
    HelmDiscoverRequest,
    HelmDiscovery,
)
from tps.schemas.inventory import (
    ChartInstallation,
    ServiceDraft,
    ServiceInstance,
    SoftwareProductDraft,
)
from tps.services import evidence, inventory
from tps.services.errors import InvalidPayload, ServiceError


class DiscoveryFailed(ServiceError):
    """The chart repository or archive could not be fetched or read."""

    status_code = 502


class BadRequest(ServiceError):
    status_code = 422


def _draft(payload: dict) -> ServiceDraft:
    try:
        return ServiceDraft.model_validate(payload)
    except ValidationError as exc:
        raise InvalidPayload(exc.errors(include_url=False, include_context=False)) from exc


def _locate(
    draft: ServiceDraft, instance_id: str, chart_id: str
) -> tuple[ServiceInstance, ChartInstallation]:
    inst = next((i for i in draft.instances if i.instance_id == instance_id), None)
    if inst is None:
        raise BadRequest(f"Instance {instance_id} is not in the draft.")
    chart = next((c for c in inst.chart_installations if c.chart_installation_id == chart_id), None)
    if chart is None:
        raise BadRequest(f"Chart installation {chart_id} is not on {instance_id}.")
    return inst, chart


log = logging.getLogger(__name__)


@dataclass
class _Fetched:
    archive_url: str
    archive: bytes
    artifacthub: ArtifactHubChart | None
    artifacthub_note: str | None
    endoflife_names: dict[str, str]


async def _artifacthub(
    http: Http, product: SoftwareProductDraft, repo: str, version: str
) -> tuple[ArtifactHubChart | None, str | None]:
    """Artifact Hub's declared images for the exact chart version (D-33). Uses the
    product's `artifacthub:` source, else looks the chart up by repository URL."""
    ref = source_refs.configured(product, "release")
    try:
        if ref is not None and ref.provider == EvidenceProvider.ARTIFACTHUB and ref.key:
            key: str | None = ref.key
        else:
            key = await artifacthub.find(http, repo, product.chart_name or product.product_id)
        if key is None:
            return (
                None,
                "Artifact Hub doesn't list this chart; suggestions use Discover's findings alone.",
            )
        return await artifacthub.chart(http, key, version), None
    except ProviderError as exc:
        log.warning("Artifact Hub unavailable for discovery: %s", exc)
        return (
            None,
            f"Artifact Hub could not be read ({exc}); suggestions use Discover's findings alone.",
        )


async def _names(http: Http) -> dict[str, str]:
    try:
        return await endoflife.product_names(http)
    except ProviderError as exc:
        log.warning("endoflife.date product list unavailable: %s", exc)
        return {}


async def _fetch(product: SoftwareProductDraft, repo: str, version: str) -> _Fetched:
    async with evidence.make_client() as client:
        http = evidence.make_http(client)
        (url, data), (ah, note), names = await asyncio.gather(
            helm_provider.fetch_chart_archive(http, repo, product.chart_name or "", version),
            _artifacthub(http, product, repo, version),
            _names(http),
        )
        return _Fetched(url, data, ah, note, names)


async def _anitya(names: dict[str, str]) -> dict[str, list[AnityaProject]]:
    """Anitya projects per suggestion; failing to search only means no Anitya offer."""
    async with evidence.make_client() as client:
        http = evidence.make_http(client)

        async def one(name: str) -> list[AnityaProject]:
            try:
                return await anitya.search(http, name)
            except ProviderError as exc:
                log.info("Anitya search unavailable: %s", exc)
                return []

        found = await asyncio.gather(*(one(n) for n in names.values()))
        return dict(zip(names, found, strict=True))


def discover(session: Session, req: HelmDiscoverRequest) -> HelmDiscovery:
    draft = _draft(req.draft)
    inst, chart = _locate(draft, req.instance_id, req.chart_installation_id)
    products = inventory.list_records(session, "software_product")
    session.rollback()
    by_id = {p.product_id: p for p in products}
    chart_product = by_id.get(chart.product_id)
    if chart_product is None or chart_product.package_type != PackageType.HELM_CHART:
        raise BadRequest(f"{chart.product_id} is not a Helm chart in the catalog.")
    sources = helm.chart_sources(products)
    repo = helm.repo_url(chart, sources)
    if not repo or not chart_product.chart_name:
        raise BadRequest(
            "The chart needs a repository URL and chart name (catalog, or the repo override)."
        )

    try:
        override = helm_chart.load_values(req.values_yaml) if req.values_yaml else None
        manifest = helm_chart.manifest_images(req.manifest_yaml) if req.manifest_yaml else []
    except helm_chart.ChartReadError as exc:
        raise BadRequest(str(exc)) from exc
    try:
        fetched = asyncio.run(_fetch(chart_product, repo, chart.chart_version))
    except ProviderError as exc:
        raise DiscoveryFailed(str(exc)) from exc
    try:
        tree = helm_chart.read_chart(fetched.archive, override)
    except helm_chart.ChartReadError as exc:
        raise DiscoveryFailed(str(exc)) from exc

    profile = next(
        (p for p in draft.component_profiles if p.profile_id == inst.component_profile_id), None
    )
    owned = [
        i
        for i in (profile.installations if profile else [])
        if i.owner_chart_installation_id == chart.chart_installation_id
    ]
    warnings: list[str] = []
    if tree.version and tree.version != chart.chart_version:
        warnings.append(f"The archive says version {tree.version}, not {chart.chart_version}.")
    if req.values_yaml:
        warnings.append("Imported values do not prove what is actually running.")
    if req.manifest_yaml:
        warnings.append("An imported manifest does not prove what is actually running.")
    candidates = helm.candidates(
        chart=tree,
        chart_product=chart_product,
        products=products,
        owned=owned,
        manifest=manifest,
    )
    suggestions = helm_catalog.suggestions(
        candidates=candidates,
        chart_name=tree.name,
        chart_version=chart.chart_version,
        products=products,
        chart_links=helm.chart_links(tree),
        artifacthub=fetched.artifacthub,
        endoflife_names=fetched.endoflife_names,
    )
    searches = helm_catalog.repository_names(suggestions)
    if searches:
        suggestions = helm_catalog.with_anitya(suggestions, asyncio.run(_anitya(searches)))
    return HelmDiscovery(
        chart_installation_id=chart.chart_installation_id,
        chart_name=tree.name,
        chart_version=chart.chart_version,
        app_version=tree.app_version,
        archive_url=fetched.archive_url,
        chart_context=helm.chart_context(chart, sources),
        candidates=candidates,
        warnings=warnings,
        artifacthub=fetched.artifacthub,
        artifacthub_note=fetched.artifacthub_note,
        suggestions=suggestions,
    )


def adopt(session: Session, req: HelmAdoptRequest) -> HelmAdoptResult:
    draft = _draft(req.draft)
    product_ids = [p.product_id for p in inventory.list_records(session, "software_product")]
    session.rollback()
    try:
        new, review, skipped = helm.adopt(
            draft,
            instance_id=req.instance_id,
            chart_installation_id=req.chart_installation_id,
            chart_context=req.chart_context,
            selections=req.selections,
            link_installation_ids=req.link_installation_ids,
            product_ids=product_ids,
        )
    except helm.AdoptError as exc:
        raise BadRequest(str(exc)) from exc
    return HelmAdoptResult(draft=new.model_dump(mode="json"), review_paths=review, skipped=skipped)
