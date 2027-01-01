"""Evidence refresh (manual only, O-2) and loading stored evidence for the snapshot.

A source that fails keeps its previous evidence; the run records which sources failed.
Sources no longer configured for a product have their evidence removed.
"""

import asyncio
import logging
import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from tps.auth import CurrentUser
from tps.config import get_settings
from tps.db.models import EvidenceRecordRow, EvidenceRefreshRunRow
from tps.domain import (
    find_sources,
    image_config,
    image_tags,
    lifecycle,
    policy,
    read_dates,
    refresh_scope,
    sources,
)
from tps.domain.evaluate import EvidenceIndex
from tps.domain.sources import SourceKind, SourceRef
from tps.providers import anitya, artifacthub, endoflife, github, registry
from tps.providers.base import Http, ProviderError, RateLimited
from tps.schemas.common import EvidenceProvider, PackageType
from tps.schemas.evidence import (
    ChartImagesEvidence,
    EndoflifeMatch,
    FindSourcesResult,
    ImageConfigEvidence,
    ImageTagsEvidence,
    KeptEvidence,
    LifecycleEvidence,
    RefreshRun,
    ReleaseEvidence,
    SourceCheck,
    SourceResult,
)
from tps.schemas.inventory import SoftwareProduct, SoftwareProductDraft
from tps.services import inventory, snapshot_hook
from tps.services.errors import ServiceError

log = logging.getLogger(__name__)

_LOCK_KEY = 0x7495_0002  # one refresh at a time
FALLBACK = SourceRef(EvidenceProvider.KUBERNETES_FALLBACK, None)

Evidence = (
    LifecycleEvidence
    | ReleaseEvidence
    | ChartImagesEvidence
    | ImageTagsEvidence
    | ImageConfigEvidence
)
JobKind = Literal["lifecycle", "release", "chart", "tags", "config"]
CHART_SOURCES = frozenset({EvidenceProvider.ARTIFACTHUB, EvidenceProvider.HELM})


class RefreshInProgress(ServiceError):
    status_code = 409

    def __init__(self) -> None:
        super().__init__("An evidence refresh is already running")


class UnknownProducts(ServiceError):
    """M71: a refresh of selected products named a product the catalog doesn't hold."""

    status_code = 422

    def __init__(self, ids: Sequence[str]) -> None:
        super().__init__(f"Not in the catalog: {', '.join(ids)}")


@dataclass(frozen=True)
class Job:
    kind: JobKind
    ref: SourceRef
    product: SoftwareProduct
    tags: tuple[str, ...] = ()  # kind `tags`: the image product's tags in use (D-72)
    digest: str | None = None  # kind `config`: the one tag's digest to read (D-84)

    @property
    def source(self) -> str:
        """The stored evidence's source: one per tag for a `config` reading (D-84)."""
        return f"{self.ref}@{self.tags[0]}" if self.kind == "config" else str(self.ref)


@dataclass
class Outcome:
    job: Job
    items: list[Evidence] | None  # None: failed, or (D-85) a distro read not made
    message: str | None = None
    advisory: str | None = None
    note: str | None = None
    deferred: str | None = None  # D-85: why the distro was not checked this time
    limited: bool = False  # the provider refused for its rate limit


def plan(
    products: Sequence[SoftwareProduct], tags_in_use: Mapping[str, set[str]] | None = None
) -> list[Job]:
    """What to fetch: each product's lifecycle and release source, plus the
    Kubernetes-upstream fallback for K3s/RKE2, plus the newest chart version's declared
    images for each Helm chart (D-34), plus (D-72) the registry tags of each image product
    with tags in use on a registry TPS can query. Manual lifecycle needs no fetch."""
    jobs: list[Job] = []
    for p in products:
        in_use = (tags_in_use or {}).get(p.product_id)
        tags_ref = registry.image_tags_ref(p) if p.package_type == PackageType.IMAGE else None
        if in_use and tags_ref is not None:
            jobs.append(Job("tags", tags_ref, p, tuple(sorted(in_use))))
        lc = sources.configured(p, "lifecycle")
        if lc is not None and lc.provider != EvidenceProvider.MANUAL:
            jobs.append(Job("lifecycle", lc, p))
        if policy.is_k3s_rke2(p.product_id):
            jobs.append(Job("lifecycle", FALLBACK, p))
        rel = sources.configured(p, "release")
        if rel is not None:
            jobs.append(Job("release", rel, p))
            if p.package_type == PackageType.HELM_CHART and rel.provider in CHART_SOURCES:
                jobs.append(Job("chart", rel, p))
    return jobs


def make_client() -> httpx.AsyncClient:
    settings = get_settings()
    return httpx.AsyncClient(
        timeout=settings.evidence_timeout_seconds,
        headers={"User-Agent": "tps-evidence-refresh"},
    )


def make_http(client: httpx.AsyncClient) -> Http:
    settings = get_settings()
    return Http(
        client,
        concurrency=settings.evidence_concurrency,
        per_host=settings.evidence_per_host_concurrency,
        retries=settings.evidence_retries,
    )


async def _chart_job(http: Http, job: Job, now: datetime) -> Outcome:
    found = await registry.fetch_chart_images(http, job.product, job.ref, now)
    if found.key is None:
        return Outcome(
            job,
            [],
            note="Artifact Hub doesn't list this chart, so its components get no chart comparison.",
        )
    advisory = (
        sources.artifacthub_advisory(job.product, found.key)
        if job.ref.provider == EvidenceProvider.HELM
        else None
    )
    return Outcome(job, list(found.items), advisory=advisory)


async def _anitya_advisory(http: Http, job: Job) -> str | None:
    """D-34: a GitHub/GitLab source Anitya also tracks (information only)."""
    if job.kind != "release" or job.ref.provider not in sources.REPOSITORY_PROVIDERS:
        return None
    key = job.ref.key or ""
    try:
        projects = await anitya.search(http, key.rsplit("/", 1)[-1])
    except ProviderError as exc:
        log.info("Anitya search unavailable: %s", exc)
        return None
    found = sources.anitya_tracking(projects, job.ref.provider, key)
    return sources.anitya_advisory(job.product, found) if found else None


async def _run_job(http: Http, job: Job, now: datetime) -> Outcome:
    out = await _fetch_job(http, job, now)
    out.advisory = out.advisory or await _anitya_advisory(http, job)
    return out


async def _fetch_job(http: Http, job: Job, now: datetime) -> Outcome:
    try:
        items: list[Evidence]
        if job.kind == "chart":
            return await _chart_job(http, job, now)
        if job.kind == "tags":
            found, note = await registry.fetch_image_tags(http, job.product, job.ref, job.tags, now)
            return Outcome(job, [found], note=note)
        if job.kind == "config":
            assert job.digest is not None
            read = await registry.fetch_image_config(
                http, job.product, job.ref, job.tags[0], job.digest, now
            )
            return Outcome(job, [read] if read else [])
        if job.kind == "lifecycle":
            items = list(await registry.fetch_lifecycle(http, job.product.product_id, job.ref, now))
        else:
            items = list(await registry.fetch_releases(http, job.product, job.ref, now))
    except ProviderError as exc:
        return Outcome(job, None, str(exc), limited=isinstance(exc, RateLimited))
    except Exception as exc:  # a provider bug must not abort the whole refresh
        log.exception("evidence source %s failed", job.ref)
        return Outcome(job, None, f"Unexpected error ({type(exc).__name__})")
    return Outcome(job, items)


async def _endoflife_names(http: Http, jobs: Sequence[Job]) -> dict[str, str]:
    """The endoflife.date product list, fetched only when a repository source is used.
    Failing to fetch it only means no advisories."""
    if not any(j.ref.provider in sources.REPOSITORY_PROVIDERS for j in jobs):
        return {}
    try:
        return await endoflife.product_names(http)
    except ProviderError as exc:
        log.warning("endoflife.date product list unavailable: %s", exc)
        return {}


@dataclass
class Fetched:
    outcomes: list[Outcome]
    names: dict[str, str]
    remaining: dict[str, int]  # D-85: each host's remaining-request count from its replies


async def fetch_all(jobs: Sequence[Job], now: datetime) -> Fetched:
    async with make_client() as client:
        http = make_http(client)
        outcomes, names = await asyncio.gather(
            asyncio.gather(*(_run_job(http, j, now) for j in jobs)), _endoflife_names(http, jobs)
        )
        return Fetched(list(outcomes), names, dict(http.remaining))


def _lowest(*counts: Mapping[str, int]) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in counts:
        for host, n in c.items():
            out[host] = min(n, out.get(host, n))
    return out


def _advisory(items: Sequence[Outcome], names: dict[str, str]) -> str | None:
    msgs = [
        sources.endoflife_advisory(o.job.product, name)
        for o in items
        if (name := sources.endoflife_alternative(o.job.product, o.job.ref, names))
    ]
    msgs += [o.advisory for o in items if o.advisory]
    return " ".join(dict.fromkeys(msgs)) or None


def _feed_note(items: Sequence[Outcome]) -> str | None:
    """D-33: say when a GitHub source was read from its releases feed; D-34: a chart
    Artifact Hub doesn't list."""
    notes = [o.note for o in items if o.note]
    if notes:
        return notes[0]
    if not any(r.provider_name == github.FEED_PROVIDER_NAME for o in items for r in o.items or ()):
        return None
    fix = (
        "the configured GITHUB_TOKEN had no requests left"
        if get_settings().github_token
        else "set GITHUB_TOKEN to raise the limit from 60 to 5,000 requests an hour"
    )
    return (
        "Read from the GitHub releases feed because the API quota ran out; it lists only "
        f"recent releases ({fix})."
    )


def _results(outcomes: Sequence[Outcome], names: dict[str, str]) -> list[SourceResult]:
    groups: dict[tuple[JobKind, str], list[Outcome]] = defaultdict(list)
    for o in outcomes:
        groups[(o.job.kind, str(o.job.ref))].append(o)
    out = []
    for (kind, source), items in sorted(groups.items()):
        failed = [o for o in items if o.items is None and o.deferred is None]
        deferred = [o for o in items if o.deferred is not None]
        out.append(
            SourceResult(
                source=source,
                kind=kind,
                product_ids=sorted({o.job.product.product_id for o in items}),
                ok=not failed,
                item_count=sum(len(o.items or ()) for o in items),
                message=failed[0].message if failed else None,
                advisory=_advisory(items, names),
                note=_feed_note(items),
                distro_not_checked=sorted(
                    f"{o.job.product.product_id}:{o.job.tags[0]}" for o in deferred
                ),
                distro_not_checked_reason=deferred[0].deferred if deferred else None,
            )
        )
    return out


def _store(
    session: Session,
    outcomes: Sequence[Outcome],
    jobs: Sequence[Job],
    scope: Collection[str] | None = None,
    readings_kept: Collection[tuple[str, str]] = (),
) -> None:
    """`readings_kept` (D-84): the (product, source) of each tag reading that still applies
    though it was not read again (its digest is unchanged): kept, never dropped."""
    wanted: dict[tuple[str, str], set[str]] = defaultdict(set)
    for j in jobs:
        wanted[(j.product.product_id, j.kind)].add(j.source)
    for pid, source in readings_kept:
        wanted[(pid, "config")].add(source)
    # Drop evidence of sources a product no longer uses: only the refreshed products' (M71).
    stored = select(EvidenceRecordRow)
    if scope is not None:
        stored = stored.where(EvidenceRecordRow.product_id.in_(scope))
    for row in session.scalars(stored):
        if row.source not in wanted.get((row.product_id, row.kind), set()):
            session.delete(row)
    for o in outcomes:
        if o.items is None:
            continue  # keep the previous evidence of a failed source
        pid, source = o.job.product.product_id, o.job.source
        session.execute(
            delete(EvidenceRecordRow).where(
                EvidenceRecordRow.product_id == pid,
                EvidenceRecordRow.kind == o.job.kind,
                EvidenceRecordRow.source == source,
            )
        )
        session.add_all(
            EvidenceRecordRow(
                product_id=pid,
                kind=o.job.kind,
                source=source,
                payload=item.model_dump(mode="json"),
                retrieved_at=item.retrieved_at,
            )
            for item in o.items
        )


def _config_jobs(
    session: Session,
    products: Sequence[SoftwareProduct],
    jobs: Sequence[Job],
    outcomes: Sequence[Outcome],
) -> tuple[list[Job], list[tuple[Job, image_config.ConfigRead]], list[tuple[str, str]]]:
    """After the tags job, from the tags just fetched (else the stored ones): D-84's version
    reads (each gives the distro too), D-85's distro-only reads in the budget's order, and
    the stored readings still in use."""
    tag_refs = {j.product.product_id: j for j in jobs if j.kind == "tags"}
    if not tag_refs:
        return [], [], []
    tags: dict[str, ImageTagsEvidence] = {}
    last: dict[tuple[str, str], ImageConfigEvidence] = {}
    for row in session.scalars(
        select(EvidenceRecordRow).where(
            EvidenceRecordRow.product_id.in_(tag_refs),
            EvidenceRecordRow.kind.in_(("tags", "config")),
        )
    ):
        if row.kind == "tags":
            tags[row.product_id] = ImageTagsEvidence.model_validate(row.payload)
        else:
            c = ImageConfigEvidence.model_validate(row.payload)
            last[(c.product_id, c.tag)] = c
    for o in outcomes:
        if o.job.kind == "tags" and o.items:
            fresh = o.items[0]
            assert isinstance(fresh, ImageTagsEvidence)
            tags[o.job.product.product_id] = fresh
    by_id = {p.product_id: p for p in products}
    reads = image_config.config_reads([by_id[pid] for pid in tag_refs if pid in by_id], tags, last)
    made = [
        (Job("config", tag_refs[r.product_id].ref, by_id[r.product_id], (r.tag,), r.digest), r)
        for r in reads
    ]
    versions = [j for j, r in made if r.version]
    distros = [(j, r) for j, r in made if not r.version]
    in_use = {
        (p.product_id, f"{tag_refs[p.product_id].ref}@{b.tag.strip()}")
        for p in products
        if p.product_id in tag_refs
        for b in p.builds
    }
    return versions, distros, sorted(in_use)


_HUB_HOST = "hub.docker.com"


def _distro_reads(
    reads: Sequence[tuple[Job, image_config.ConfigRead]],
    remaining: Mapping[str, int],
    now: datetime,
) -> list[Outcome]:
    """D-85: distro-only reads, a later step after the tags and version reads. Docker Hub's
    are spent while its remaining-request count (from those replies) stays above the
    reserve; the rest, and any its rate limit refuses, wait for a later refresh, named in
    the results and never an error. Other registries' limits are looser: all are read."""
    if not reads:
        return []
    reserve = get_settings().evidence_dockerhub_reserve
    hub = [r for j, r in reads if j.ref.provider == EvidenceProvider.DOCKERHUB]
    left = remaining.get(_HUB_HOST)
    _, wait = image_config.spend(hub, left, reserve)
    waiting = {(r.product_id, r.tag) for r in wait}
    run = [j for j, r in reads if (r.product_id, r.tag) not in waiting]
    reason = image_config.budget_reason("Docker Hub", left, reserve)
    out = [Outcome(j, None, deferred=reason) for j, r in reads if (r.product_id, r.tag) in waiting]
    if run:
        fetched = asyncio.run(fetch_all(run, now)).outcomes
        for o in fetched:
            if o.items is None and o.message and o.limited:
                o.deferred, o.message = f"{o.message.rstrip('.')}; read at a later refresh", None
        out += fetched
    return out


def refresh(
    session: Session, user: CurrentUser, product_ids: Sequence[str] | None = None
) -> RefreshRun:
    """Fetch every configured source, store what succeeded, rebuild the snapshot. M71: with
    `product_ids`, only those products' sources; every other product keeps its evidence and
    its last outcome, which the stored run carries forward."""
    if not session.execute(select(func.pg_try_advisory_xact_lock(_LOCK_KEY))).scalar():
        session.rollback()
        raise RefreshInProgress()
    started = datetime.now(UTC)
    products = inventory.list_records(session, "software_product")
    scope: list[str] | None = None
    if product_ids is not None:
        unknown = refresh_scope.unknown_ids(product_ids, {p.product_id for p in products})
        if unknown:
            session.rollback()
            raise UnknownProducts(unknown)
        scope = list(dict.fromkeys(product_ids))
        products = [p for p in products if p.product_id in scope]
    previous = last_run(session) if scope is not None else None
    jobs = plan(
        products,
        image_tags.tags_in_use(products),
    )
    first = asyncio.run(fetch_all(jobs, started))
    outcomes, names, remaining = first.outcomes, first.names, first.remaining
    version_jobs, distro_reads, kept_readings = _config_jobs(session, products, jobs, outcomes)
    if version_jobs:
        read = asyncio.run(fetch_all(version_jobs, started))
        outcomes, jobs = [*outcomes, *read.outcomes], [*jobs, *version_jobs]
        remaining = _lowest(remaining, read.remaining)
    if distro_reads:
        outcomes = [*outcomes, *_distro_reads(distro_reads, remaining, started)]
        jobs = [*jobs, *(j for j, _ in distro_reads)]
    _store(session, outcomes, jobs, scope, kept_readings)
    fresh = _results(outcomes, names)
    kept = (
        refresh_scope.kept_results(previous.results, previous.finished_at, scope)
        if previous is not None and scope is not None
        else []
    )
    results = fresh + kept
    run = RefreshRun(
        run_id=str(uuid.uuid4()),
        started_at=started,
        finished_at=datetime.now(UTC),
        created_by=user.id,
        product_ids=scope,
        results=results,
        failed_count=sum(1 for r in results if not r.ok),
        advisory_count=sum(1 for r in results if r.advisory),
    )
    session.execute(delete(EvidenceRefreshRunRow))
    session.add(
        EvidenceRefreshRunRow(
            run_id=run.run_id,
            started_at=run.started_at,
            finished_at=run.finished_at,
            created_by=run.created_by,
            product_ids=scope,
            results=[r.model_dump(mode="json") for r in results],
        )
    )
    session.commit()
    try:
        snapshot_hook.rebuild_after_save(session, user)
    except Exception:
        log.exception("snapshot rebuild failed after an evidence refresh")
    return run


def last_run(session: Session) -> RefreshRun | None:
    row = session.scalars(
        select(EvidenceRefreshRunRow).order_by(EvidenceRefreshRunRow.finished_at.desc()).limit(1)
    ).first()
    if row is None:
        return None
    results = [SourceResult.model_validate(r) for r in row.results]
    return RefreshRun(
        run_id=row.run_id,
        started_at=row.started_at,
        finished_at=row.finished_at,
        created_by=row.created_by,
        product_ids=row.product_ids,
        results=results,
        failed_count=sum(1 for r in results if not r.ok),
        advisory_count=sum(1 for r in results if r.advisory),
    )


def kept(
    session: Session,
    run: RefreshRun | None = None,
    products: Sequence[SoftwareProduct] | None = None,
) -> list[KeptEvidence]:
    """D-92 §2: evidence the last refresh covering each product did not update."""
    run = run if run is not None else last_run(session)
    if run is None:
        return []
    products = products if products is not None else inventory.list_records(
        session, "software_product"
    )
    names = {
        p.product_id: read_dates.ProductName(p.display_name, p.package_type.value) for p in products
    }
    failed = {pid for r in run.results if not r.ok for pid in r.product_ids}
    stored = (
        read_dates.StoredItem(row.product_id, row.kind, row.source, row.retrieved_at)
        for row in session.scalars(
            select(EvidenceRecordRow).where(EvidenceRecordRow.product_id.in_(failed))
        )
    )
    return read_dates.kept_evidence(names, run, stored)


def load_index(session: Session) -> EvidenceIndex:
    lifecycle: dict[str, list[LifecycleEvidence]] = defaultdict(list)
    releases: dict[str, list[ReleaseEvidence]] = defaultdict(list)
    charts: dict[str, ChartImagesEvidence] = {}
    tags: dict[str, ImageTagsEvidence] = {}
    configs: dict[tuple[str, str], ImageConfigEvidence] = {}
    for row in session.scalars(select(EvidenceRecordRow).order_by(EvidenceRecordRow.pk)):
        if row.kind == "lifecycle":
            lifecycle[row.product_id].append(LifecycleEvidence.model_validate(row.payload))
        elif row.kind == "release":
            releases[row.product_id].append(ReleaseEvidence.model_validate(row.payload))
        elif row.kind == "chart":
            charts[row.product_id] = ChartImagesEvidence.model_validate(row.payload)
        elif row.kind == "tags":
            tags[row.product_id] = ImageTagsEvidence.model_validate(row.payload)
        elif row.kind == "config":
            c = ImageConfigEvidence.model_validate(row.payload)
            configs[(c.product_id, c.tag)] = c
    return EvidenceIndex(
        lifecycle=dict(lifecycle),
        releases=dict(releases),
        charts=charts,
        image_tags=tags,
        image_configs=configs,
    )


# --- Catalog editor helpers: endoflife.date search and "Check source" (nothing stored) ---

PRODUCT_LIST_TTL_SECONDS = 3600
_product_list: tuple[datetime, list[sources.EndoflifeProduct]] | None = None


def clear_product_list_cache() -> None:
    global _product_list
    _product_list = None


async def _fetch_product_list() -> list[sources.EndoflifeProduct]:
    async with make_client() as client:
        return await endoflife.product_list(make_http(client))


def _endoflife_products() -> list[sources.EndoflifeProduct]:
    """The cached endoflife.date product list. Raises ProviderError when unavailable."""
    global _product_list
    now = datetime.now(UTC)
    if _product_list is None or (now - _product_list[0]).total_seconds() > PRODUCT_LIST_TTL_SECONDS:
        _product_list = (now, asyncio.run(_fetch_product_list()))
    return _product_list[1]


def search_endoflife(query: str) -> list[EndoflifeMatch]:
    """Raises ProviderError when the product list can't be fetched."""
    return [
        EndoflifeMatch(name=p.name, label=p.label)
        for p in sources.search_endoflife(_endoflife_products(), query)
    ]


def find_source_candidates(draft: SoftwareProductDraft) -> FindSourcesResult:
    """Find sources (D-34): searches each provider by name; matching and ranking are in
    `domain/find_sources.py`. A provider that can't be reached is named, not fatal."""
    unavailable: list[str] = []
    names = find_sources.queries(draft)
    chart = draft.package_type == PackageType.HELM_CHART
    eol: list[sources.EndoflifeProduct] = []
    if not chart:
        try:
            eol = _endoflife_products()
        except ProviderError as exc:
            log.warning("endoflife.date product list unavailable: %s", exc)
            unavailable.append("endoflife.date")

    async def fetch() -> tuple[list[sources.AnityaProject], list[find_sources.ArtifactHubPackage]]:
        async with make_client() as client:
            http = make_http(client)
            if chart:
                found = await asyncio.gather(
                    *(artifacthub.search(http, n) for n in names), return_exceptions=True
                )
                if any(isinstance(f, BaseException) for f in found):
                    unavailable.append("Artifact Hub")
                return [], [p for f in found if isinstance(f, list) for p in f]
            projects = await asyncio.gather(
                *(anitya.search(http, n) for n in dict.fromkeys(n.casefold() for n in names)),
                return_exceptions=True,
            )
            if any(isinstance(f, BaseException) for f in projects):
                unavailable.append("release-monitoring.org")
            return [p for f in projects if isinstance(f, list) for p in f], []

    projects, packages = asyncio.run(fetch())
    return FindSourcesResult(
        candidates=find_sources.candidates(
            draft, endoflife=eol, anitya=projects, artifacthub=packages
        ),
        unavailable=unavailable,
    )


def check_source(draft: SoftwareProductDraft, kind: SourceKind) -> SourceCheck:
    text = draft.lifecycle_source if kind == "lifecycle" else draft.release_source
    if not text or not text.strip():
        return SourceCheck(ok=False, source="", kind=kind, message=f"No {kind} source is set.")
    try:
        ref = sources.parse(text, kind)
    except sources.InvalidSource as exc:
        return SourceCheck(ok=False, source=text, kind=kind, message=str(exc))
    now = datetime.now(UTC)
    pid = draft.product_id or "check"
    if ref.provider == EvidenceProvider.MANUAL:
        items = lifecycle.manual_evidence(pid, draft.manual_lifecycle, now)
        return sources.check_summary(kind, str(ref), lifecycle_items=items)

    async def fetch() -> SourceCheck:
        async with make_client() as client:
            http = make_http(client)
            if kind == "lifecycle":
                lc = await registry.fetch_lifecycle(http, pid, ref, now)
                return sources.check_summary(kind, str(ref), lifecycle_items=lc)
            rel = await registry.fetch_releases(http, draft, ref, now)
            out = sources.check_summary(kind, str(ref), release_items=rel)
            if ref.provider == EvidenceProvider.ARTIFACTHUB and ref.key:
                out = out.model_copy(
                    update={"fills": await artifacthub.package_fills(http, ref.key)}
                )
            return out

    try:
        return asyncio.run(fetch())
    except ProviderError as exc:
        return SourceCheck(ok=False, source=str(ref), kind=kind, message=str(exc))
