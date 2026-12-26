"""Evidence refresh (manual only, O-2) and loading stored evidence for the snapshot.

A source that fails keeps its previous evidence; the run records which sources failed.
Sources no longer configured for a product have their evidence removed.
"""

import asyncio
import logging
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from tps.auth import CurrentUser
from tps.config import get_settings
from tps.db.models import EvidenceRecordRow, EvidenceRefreshRunRow
from tps.domain import lifecycle, policy, sources
from tps.domain.evaluate import EvidenceIndex
from tps.domain.sources import SourceKind, SourceRef
from tps.providers import endoflife, github, registry
from tps.providers.base import Http, ProviderError
from tps.schemas.common import EvidenceProvider
from tps.schemas.evidence import (
    EndoflifeMatch,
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

Evidence = LifecycleEvidence | ReleaseEvidence


class RefreshInProgress(ServiceError):
    status_code = 409

    def __init__(self) -> None:
        super().__init__("An evidence refresh is already running")


@dataclass(frozen=True)
class Job:
    kind: SourceKind
    ref: SourceRef
    product: SoftwareProduct


@dataclass
class Outcome:
    job: Job
    items: list[Evidence] | None  # None: failed
    message: str | None = None


def plan(products: Sequence[SoftwareProduct]) -> list[Job]:
    """What to fetch: each product's lifecycle and release source, plus the
    Kubernetes-upstream fallback for K3s/RKE2. Manual lifecycle needs no fetch."""
    jobs: list[Job] = []
    for p in products:
        lc = sources.configured(p, "lifecycle")
        if lc is not None and lc.provider != EvidenceProvider.MANUAL:
            jobs.append(Job("lifecycle", lc, p))
        if policy.is_k3s_rke2(p.product_id):
            jobs.append(Job("lifecycle", FALLBACK, p))
        rel = sources.configured(p, "release")
        if rel is not None:
            jobs.append(Job("release", rel, p))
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


async def _run_job(http: Http, job: Job, now: datetime) -> Outcome:
    try:
        items: list[Evidence]
        if job.kind == "lifecycle":
            items = list(await registry.fetch_lifecycle(http, job.product.product_id, job.ref, now))
        else:
            items = list(await registry.fetch_releases(http, job.product, job.ref, now))
    except ProviderError as exc:
        return Outcome(job, None, str(exc))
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


async def fetch_all(jobs: Sequence[Job], now: datetime) -> tuple[list[Outcome], dict[str, str]]:
    async with make_client() as client:
        http = make_http(client)
        outcomes, names = await asyncio.gather(
            asyncio.gather(*(_run_job(http, j, now) for j in jobs)), _endoflife_names(http, jobs)
        )
        return list(outcomes), names


def _advisory(items: Sequence[Outcome], names: dict[str, str]) -> str | None:
    msgs = [
        sources.endoflife_advisory(o.job.product, name)
        for o in items
        if (name := sources.endoflife_alternative(o.job.product, o.job.ref, names))
    ]
    return " ".join(msgs) or None


def _feed_note(items: Sequence[Outcome]) -> str | None:
    """D-33: say when a GitHub source was read from its releases feed."""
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
    groups: dict[tuple[SourceKind, str], list[Outcome]] = defaultdict(list)
    for o in outcomes:
        groups[(o.job.kind, str(o.job.ref))].append(o)
    out = []
    for (kind, source), items in sorted(groups.items()):
        failed = [o for o in items if o.items is None]
        out.append(
            SourceResult(
                source=source,
                kind=kind,
                product_ids=sorted(o.job.product.product_id for o in items),
                ok=not failed,
                item_count=sum(len(o.items or ()) for o in items),
                message=failed[0].message if failed else None,
                advisory=_advisory(items, names),
                note=_feed_note(items),
            )
        )
    return out


def _store(session: Session, outcomes: Sequence[Outcome], jobs: Sequence[Job]) -> None:
    wanted: dict[tuple[str, str], set[str]] = defaultdict(set)
    for j in jobs:
        wanted[(j.product.product_id, j.kind)].add(str(j.ref))
    # Drop evidence of sources a product no longer uses.
    for row in session.scalars(select(EvidenceRecordRow)):
        if row.source not in wanted.get((row.product_id, row.kind), set()):
            session.delete(row)
    for o in outcomes:
        if o.items is None:
            continue  # keep the previous evidence of a failed source
        pid, source = o.job.product.product_id, str(o.job.ref)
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


def refresh(session: Session, user: CurrentUser) -> RefreshRun:
    """Fetch every configured source, store what succeeded, rebuild the snapshot."""
    if not session.execute(select(func.pg_try_advisory_xact_lock(_LOCK_KEY))).scalar():
        session.rollback()
        raise RefreshInProgress()
    started = datetime.now(UTC)
    jobs = plan(inventory.list_records(session, "software_product"))
    outcomes, names = asyncio.run(fetch_all(jobs, started))
    _store(session, outcomes, jobs)
    results = _results(outcomes, names)
    run = RefreshRun(
        run_id=str(uuid.uuid4()),
        started_at=started,
        finished_at=datetime.now(UTC),
        created_by=user.id,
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
        results=results,
        failed_count=sum(1 for r in results if not r.ok),
        advisory_count=sum(1 for r in results if r.advisory),
    )


def load_index(session: Session) -> EvidenceIndex:
    lifecycle: dict[str, list[LifecycleEvidence]] = defaultdict(list)
    releases: dict[str, list[ReleaseEvidence]] = defaultdict(list)
    for row in session.scalars(select(EvidenceRecordRow).order_by(EvidenceRecordRow.pk)):
        if row.kind == "lifecycle":
            lifecycle[row.product_id].append(LifecycleEvidence.model_validate(row.payload))
        elif row.kind == "release":
            releases[row.product_id].append(ReleaseEvidence.model_validate(row.payload))
    return EvidenceIndex(lifecycle=dict(lifecycle), releases=dict(releases))


# --- Catalog editor helpers: endoflife.date search and "Check source" (nothing stored) ---

PRODUCT_LIST_TTL_SECONDS = 3600
_product_list: tuple[datetime, list[sources.EndoflifeProduct]] | None = None


def clear_product_list_cache() -> None:
    global _product_list
    _product_list = None


async def _fetch_product_list() -> list[sources.EndoflifeProduct]:
    async with make_client() as client:
        return await endoflife.product_list(make_http(client))


def search_endoflife(query: str) -> list[EndoflifeMatch]:
    """Raises ProviderError when the product list can't be fetched."""
    global _product_list
    now = datetime.now(UTC)
    if _product_list is None or (now - _product_list[0]).total_seconds() > PRODUCT_LIST_TTL_SECONDS:
        _product_list = (now, asyncio.run(_fetch_product_list()))
    return [
        EndoflifeMatch(name=p.name, label=p.label)
        for p in sources.search_endoflife(_product_list[1], query)
    ]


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
            return sources.check_summary(kind, str(ref), release_items=rel)

    try:
        return asyncio.run(fetch())
    except ProviderError as exc:
        return SourceCheck(ok=False, source=str(ref), kind=kind, message=str(exc))
