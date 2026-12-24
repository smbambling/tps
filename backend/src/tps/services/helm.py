"""Helm discovery (read-only: fetch the exact chart, parse, match) and adoption drafts.

Uploaded values and manifests are parsed and discarded; nothing is stored. Adoption
returns an unsaved draft that the editor saves through preview → save (D-27).
"""

import asyncio

from pydantic import ValidationError
from sqlalchemy.orm import Session

from tps.config import get_settings
from tps.domain import helm
from tps.importers import helm_chart
from tps.providers import helm as helm_provider
from tps.providers.base import Http, ProviderError
from tps.schemas.common import PackageType
from tps.schemas.helm import HelmAdoptRequest, HelmAdoptResult, HelmDiscoverRequest, HelmDiscovery
from tps.schemas.inventory import ChartInstallation, ServiceDraft, ServiceInstance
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


async def _fetch(repo: str, name: str, version: str) -> tuple[str, bytes]:
    async with evidence.make_client() as client:
        http = Http(client, concurrency=get_settings().evidence_concurrency)
        return await helm_provider.fetch_chart_archive(http, repo, name, version)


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
        archive_url, data = asyncio.run(_fetch(repo, chart_product.chart_name, chart.chart_version))
    except ProviderError as exc:
        raise DiscoveryFailed(str(exc)) from exc
    try:
        tree = helm_chart.read_chart(data, override)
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
    warnings = []
    if tree.version and tree.version != chart.chart_version:
        warnings.append(f"The archive says version {tree.version}, not {chart.chart_version}.")
    if req.values_yaml:
        warnings.append("Imported values do not prove what is actually running.")
    if req.manifest_yaml:
        warnings.append("An imported manifest does not prove what is actually running.")
    return HelmDiscovery(
        chart_installation_id=chart.chart_installation_id,
        chart_name=tree.name,
        chart_version=chart.chart_version,
        app_version=tree.app_version,
        archive_url=archive_url,
        chart_context=helm.chart_context(chart, sources),
        candidates=helm.candidates(
            chart=tree,
            chart_product=chart_product,
            products=products,
            owned=owned,
            manifest=manifest,
        ),
        warnings=warnings,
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
