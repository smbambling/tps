"""Helm discovery (read-only: fetch the exact chart, parse, match) and adoption drafts.

Uploaded values, manifests and chart archives are parsed and discarded; only what was
read from a chart archive is kept, per repository + chart + version (D-44 point 9). Adoption
returns an unsaved draft that the editor saves through preview → save (D-27).
"""

import asyncio
import base64
import binascii
import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from tps.auth import CurrentUser
from tps.db.models import ChartReadRow
from tps.domain import chart_versions, helm, helm_catalog
from tps.domain import sources as source_refs
from tps.domain.sources import AnityaProject
from tps.importers import helm_chart
from tps.providers import anitya, artifacthub, endoflife
from tps.providers import helm as helm_provider
from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider, PackageType
from tps.schemas.helm import (
    MAX_ARCHIVE_BYTES,
    ArtifactHubChart,
    ChartRead,
    ChartReadOrigin,
    ChartTarget,
    ChartVersionImages,
    ChartVersionImagesRequest,
    DiscoveredChart,
    HelmAdoptRequest,
    HelmAdoptResult,
    HelmDiscoverRequest,
    HelmDiscovery,
)
from tps.schemas.inventory import (
    ChartInstallation,
    ComponentProfile,
    ServiceDraft,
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
    draft: ServiceDraft, profile_id: str, chart_id: str
) -> tuple[ComponentProfile, ChartInstallation]:
    profile = next((p for p in draft.component_profiles if p.profile_id == profile_id), None)
    if profile is None:
        raise BadRequest(f"Software set {profile_id} is not in the draft.")
    chart = next(
        (c for c in profile.chart_installations if c.chart_installation_id == chart_id), None
    )
    if chart is None:
        raise BadRequest(f"Chart installation {chart_id} is not in {profile_id}.")
    return profile, chart


log = logging.getLogger(__name__)


@dataclass
class _Lookups:
    artifacthub: ArtifactHubChart | None
    artifacthub_note: str | None
    endoflife_names: dict[str, str]


async def _artifacthub(
    http: Http, product: SoftwareProductDraft, repo: str | None, version: str
) -> tuple[ArtifactHubChart | None, str | None]:
    """Artifact Hub's declared images for the exact chart version (D-33). Uses the
    product's `artifacthub:` source, else looks the chart up by repository URL."""
    ref = source_refs.configured(product, "release")
    try:
        if ref is not None and ref.provider == EvidenceProvider.ARTIFACTHUB and ref.key:
            key: str | None = ref.key
        elif repo:
            key = await artifacthub.find(http, repo, product.chart_name or product.product_id)
        else:
            key = None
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


async def _lookups(product: SoftwareProductDraft, repo: str | None, version: str) -> _Lookups:
    async with evidence.make_client() as client:
        http = evidence.make_http(client)
        (ah, note), names = await asyncio.gather(
            _artifacthub(http, product, repo, version), _names(http)
        )
        return _Lookups(ah, note, names)


# --- Kept chart reads (D-44 point 9) ---


@dataclass(frozen=True)
class _Key:
    repo: str  # "" without a repository URL
    chart: str
    version: str


@dataclass
class _Read:
    tree: DiscoveredChart  # with imported values applied, when there are any
    info: ChartRead


def _kept(session: Session, key: _Key) -> ChartReadRow | None:
    return session.scalars(
        select(ChartReadRow).where(
            ChartReadRow.repo_url == key.repo,
            ChartReadRow.chart_name == key.chart,
            ChartReadRow.chart_version == key.version,
        )
    ).one_or_none()


def _info(row: ChartReadRow, *, kept: bool, note: str | None = None) -> ChartRead:
    return ChartRead(
        origin=cast(ChartReadOrigin, row.origin),
        source=row.source,
        read_at=row.read_at,
        digest=row.digest,
        kept=kept,
        note=note,
    )


def _keep(
    session: Session,
    key: _Key,
    *,
    tree: DiscoveredChart,
    digest: str,
    origin: ChartReadOrigin,
    source: str,
    user: CurrentUser,
) -> ChartReadRow:
    """Store (or replace) the read of one chart version: the chart defaults only."""
    row = _kept(session, key)
    if row is None:
        row = ChartReadRow(
            repo_url=key.repo,
            chart_name=key.chart,
            chart_version=key.version,
            created_by=user.id,
        )
        session.add(row)
    row.digest = digest
    row.origin = origin
    row.source = source
    row.read_at = datetime.now(UTC)
    row.updated_by = user.id
    row.chart = tree.model_dump(mode="json")
    session.flush()
    return row


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse(
    archive: bytes, values: dict[str, Any] | None
) -> tuple[DiscoveredChart, DiscoveredChart]:
    """(chart defaults, with imported values applied)."""
    try:
        defaults = helm_chart.read_chart(archive)
        return defaults, helm_chart.read_chart(archive, values) if values else defaults
    except helm_chart.ChartReadError as exc:
        raise DiscoveryFailed(str(exc)) from exc


async def _entry(repo: str, chart: str, version: str) -> helm_provider.ChartEntry:
    async with evidence.make_client() as client:
        return await helm_provider.chart_entry(evidence.make_http(client), repo, chart, version)


async def _download(url: str) -> bytes:
    async with evidence.make_client() as client:
        return await helm_provider.download_archive(evidence.make_http(client), url)


def _read_upload(
    session: Session,
    req: HelmDiscoverRequest,
    key: _Key,
    values: dict[str, Any] | None,
    user: CurrentUser,
) -> _Read:
    try:
        data = base64.b64decode(req.archive_base64 or "", validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BadRequest("The uploaded chart archive could not be decoded.") from exc
    if len(data) > MAX_ARCHIVE_BYTES:
        raise BadRequest("The chart archive is larger than 20 MB.")
    defaults, tree = _parse(data, values)
    if defaults.version and defaults.version != key.version:
        raise BadRequest(
            f"This archive is {defaults.name} {defaults.version}, not {key.version}. "
            "Upload the archive of the installed version."
        )
    name = (req.archive_name or "").strip() or f"{defaults.name}-{defaults.version}.tgz"
    row = _keep(
        session, key, tree=defaults, digest=_sha256(data), origin="upload", source=name, user=user
    )
    return _Read(tree, _info(row, kept=False))


def _read_download(
    session: Session,
    req: HelmDiscoverRequest | ChartVersionImagesRequest,
    key: _Key,
    values: dict[str, Any] | None,
    user: CurrentUser,
) -> _Read:
    """Use the kept read unless the index names a different digest, Read again was asked,
    or imported values need the archive itself."""
    kept = _kept(session, key)
    use_kept = kept is not None and not req.read_again and not values
    http_repo = key.repo.startswith(("https://", "http://"))
    if use_kept and kept is not None and not http_repo:
        return _Read(DiscoveredChart.model_validate(kept.chart), _info(kept, kept=True))
    if not http_repo:
        if kept is not None and values:
            raise BadRequest(
                "Imported values need the chart archive: upload it again with the values."
            )
        raise BadRequest(
            "Discover downloads only from HTTP(S) chart repositories: upload the chart "
            "archive (helm pull) instead."
        )
    try:
        entry = asyncio.run(_entry(key.repo, key.chart, key.version))
    except ProviderError as exc:
        if use_kept and kept is not None:
            note = f"The repository index could not be read ({exc}); the kept copy was used."
            tree = DiscoveredChart.model_validate(kept.chart)
            return _Read(tree, _info(kept, kept=True, note=note))
        raise DiscoveryFailed(str(exc)) from exc
    if use_kept and kept is not None and (entry.digest is None or entry.digest == kept.digest):
        return _Read(DiscoveredChart.model_validate(kept.chart), _info(kept, kept=True))
    try:
        data = asyncio.run(_download(entry.archive_url))
    except ProviderError as exc:
        raise DiscoveryFailed(str(exc)) from exc
    defaults, tree = _parse(data, values)
    row = _keep(
        session,
        key,
        tree=defaults,
        digest=_sha256(data),
        origin="download",
        source=entry.archive_url,
        user=user,
    )
    return _Read(tree, _info(row, kept=False))


def _target(
    session: Session, target: ChartTarget
) -> tuple[
    ServiceDraft,
    ComponentProfile,
    ChartInstallation,
    list[SoftwareProductDraft],
    SoftwareProductDraft,
    _Key,
    str | None,
]:
    draft = _draft(target.draft)
    profile, chart = _locate(draft, target.profile_id, target.chart_installation_id)
    products = inventory.list_records(session, "software_product")
    chart_product = next((p for p in products if p.product_id == chart.product_id), None)
    if chart_product is None or chart_product.package_type != PackageType.HELM_CHART:
        raise BadRequest(f"{chart.product_id} is not a Helm chart in the catalog.")
    sources = helm.chart_sources(products)
    repo = helm.repo_url(chart, sources)
    key = _Key((repo or "").rstrip("/"), helm.chart_name(chart, sources), chart.chart_version)
    return draft, profile, chart, products, chart_product, key, repo


def kept_read(session: Session, target: ChartTarget) -> ChartRead | None:
    """The kept read of this chart version, if Discover has read it before."""
    try:
        *_, key, _ = _target(session, target)
        row = _kept(session, key)
        return _info(row, kept=True) if row else None
    finally:
        session.rollback()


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


def discover(session: Session, req: HelmDiscoverRequest, user: CurrentUser) -> HelmDiscovery:
    """Read the exact chart (kept read, upload or download), then match it to the catalog.
    Only the chart read is stored (D-44 point 9); imported documents are discarded."""
    target = ChartTarget(
        draft=req.draft, profile_id=req.profile_id, chart_installation_id=req.chart_installation_id
    )
    _, profile, chart, products, chart_product, key, repo = _target(session, target)
    uploading = req.archive_base64 is not None
    # A custom chart with no repository (RRDP) is read from its kept upload afterwards.
    nowhere = not repo or not chart_product.chart_name
    if not uploading and nowhere and _kept(session, key) is None:
        session.rollback()
        raise BadRequest(
            "The chart needs a repository URL and chart name (catalog, or the repo override), "
            "or upload the chart archive."
        )
    try:
        override = helm_chart.load_values(req.values_yaml) if req.values_yaml else None
        manifest = helm_chart.manifest_images(req.manifest_yaml) if req.manifest_yaml else []
    except helm_chart.ChartReadError as exc:
        session.rollback()
        raise BadRequest(str(exc)) from exc
    try:
        read = (
            _read_upload(session, req, key, override, user)
            if uploading
            else _read_download(session, req, key, override, user)
        )
        session.commit()
    except BaseException:
        session.rollback()
        raise
    tree = read.tree
    lookups = asyncio.run(_lookups(chart_product, repo, chart.chart_version))

    charts = chart_versions.catalog(products)
    warnings: list[str] = []
    if tree.version and tree.version != chart.chart_version:
        warnings.append(f"The archive says version {tree.version}, not {chart.chart_version}.")
    if req.values_yaml:
        warnings.append("Imported values do not prove what is actually running.")
    if req.manifest_yaml:
        warnings.append("An imported manifest does not prove what is actually running.")
    candidates = helm.candidates(
        chart_tree=tree,
        chart_product=chart_product,
        products=products,
        chart=chart,
        catalog_version=charts.version(chart.product_id, chart.chart_version),
        manifest=manifest,
    )
    suggestions = helm_catalog.suggestions(
        candidates=candidates,
        chart_name=tree.name,
        chart_version=chart.chart_version,
        products=products,
        chart_links=helm.chart_links(tree),
        artifacthub=lookups.artifacthub,
        endoflife_names=lookups.endoflife_names,
    )
    searches = helm_catalog.repository_names(suggestions)
    if searches:
        suggestions = helm_catalog.with_anitya(suggestions, asyncio.run(_anitya(searches)))
    sources = helm.chart_sources(products)
    return HelmDiscovery(
        chart_installation_id=chart.chart_installation_id,
        chart_name=tree.name,
        chart_version=chart.chart_version,
        app_version=tree.app_version,
        archive_url=read.info.source,
        chart_context=helm.chart_context(chart, sources),
        candidates=candidates,
        warnings=warnings,
        artifacthub=lookups.artifacthub,
        artifacthub_note=lookups.artifacthub_note,
        suggestions=suggestions,
        read=read.info,
    )


async def _declared(
    product: SoftwareProductDraft, version: str
) -> tuple[ArtifactHubChart | None, str | None]:
    async with evidence.make_client() as client:
        return await _artifacthub(
            evidence.make_http(client), product, product.chart_repo_url, version
        )


def version_images(
    session: Session, req: ChartVersionImagesRequest, user: CurrentUser
) -> ChartVersionImages:
    """D-76 (M62): an external chart version's images for its catalog record: the chart
    archive's (kept read, else downloaded and kept, D-44 point 9) and Artifact Hub's declared
    images, matched to catalog image builds. Only the chart read is stored."""
    try:
        product = SoftwareProductDraft.model_validate(req.product)
    except ValidationError as exc:
        raise InvalidPayload(exc.errors(include_url=False, include_context=False)) from exc
    if product.package_type != PackageType.HELM_CHART:
        raise BadRequest(f"{product.product_id or 'This product'} is not a Helm chart.")
    if chart_versions.is_custom(product):
        raise BadRequest("A custom chart's images are typed: nothing is read for it.")
    version = req.version.strip()
    products = [
        p
        for p in inventory.list_records(session, "software_product")
        if p.product_id != product.product_id
    ]
    repo = (product.chart_repo_url or "").rstrip("/")
    key = _Key(repo, product.chart_name or product.product_id, version)
    tree: DiscoveredChart | None = None
    info: ChartRead | None = None
    read_note: str | None = None
    try:
        if not repo or not product.chart_name:
            row = _kept(session, key)
            if row is not None:
                tree, info = DiscoveredChart.model_validate(row.chart), _info(row, kept=True)
            else:
                read_note = (
                    "The chart has no repository URL and chart name yet, so its archive "
                    "was not read."
                )
        else:
            try:
                read = _read_download(session, req, key, None, user)
                tree, info = read.tree, read.info
            except (BadRequest, DiscoveryFailed) as exc:
                read_note = f"The chart archive could not be read: {exc}"
        session.commit()
    except BaseException:
        session.rollback()
        raise
    if tree is not None and tree.version and tree.version != version:
        read_note = f"The archive says version {tree.version}, not {version}."
    ah, ah_note = asyncio.run(_declared(product, version))
    current = next((v for v in product.chart_versions if v.version.strip() == version), None)
    return ChartVersionImages(
        version=version,
        read=info,
        read_note=read_note,
        artifacthub_url=ah.page_url if ah else None,
        artifacthub_note=ah_note,
        suggestions=helm.version_images(
            chart_tree=tree,
            declared=ah.images if ah else [],
            products=products,
            current=current,
        ),
    )


def adopt(session: Session, req: HelmAdoptRequest) -> HelmAdoptResult:
    """D-76: unsaved drafts; nothing is written. The chart product's draft (its version's
    images) is saved before the service's, each through its own preview → save."""
    draft = _draft(req.draft)
    products = inventory.list_records(session, "software_product")
    session.rollback()
    _, chart = _locate(draft, req.profile_id, req.chart_installation_id)
    chart_product = next((p for p in products if p.product_id == chart.product_id), None)
    if chart_product is None or chart_product.package_type != PackageType.HELM_CHART:
        raise BadRequest(f"{chart.product_id} is not a Helm chart in the catalog.")
    try:
        got = helm.adopt(
            draft,
            profile_id=req.profile_id,
            chart_installation_id=req.chart_installation_id,
            chart_product=SoftwareProductDraft.model_validate(
                chart_product.model_dump(exclude={"meta"})
            ),
            selections=req.selections,
            products=products,
        )
    except helm.AdoptError as exc:
        raise BadRequest(str(exc)) from exc
    return HelmAdoptResult(
        draft=got.draft.model_dump(mode="json"),
        review_paths=got.review,
        skipped=got.skipped,
        product=got.product.model_dump(mode="json") if got.product else None,
        product_base_revision=chart_product.meta.revision if got.product else None,
        product_review_paths=got.product_review,
    )
