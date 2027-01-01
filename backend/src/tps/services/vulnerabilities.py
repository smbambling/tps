"""D-89: Refresh vulnerabilities (by hand only) and the Vulnerabilities page.

NVD is read one product at a time, paced to its public limit; each product's kept CVEs are
replaced only when its read succeeded, and the run is written after every product so the
page can show progress. One run at a time (409). Nothing here touches the report snapshot:
vulnerabilities are their own dimension. D-91: `stored` hands Summary the reads, counted
when the page is read.
"""

import asyncio
import logging
import uuid
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, cast

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from tps.auth import CurrentUser
from tps.config import get_settings
from tps.db.models import (
    SoftwareProductRow,
    VulnerabilityReadRow,
    VulnerabilityRecordRow,
    VulnerabilityRunRow,
)
from tps.domain import report, vulnerabilities
from tps.domain.vulnerabilities import ProductRead, ScopedProduct, Stored, UnknownWhere
from tps.providers import cisa_kev, epss, nvd
from tps.providers.base import Http, ProviderError
from tps.reporting import snapshot_builder
from tps.schemas.snapshot import ReportSnapshot
from tps.schemas.vulnerabilities import (
    CpeCandidates,
    CpeEntry,
    EpssScore,
    KevEntry,
    ProductReadResult,
    VulnerabilitiesView,
    VulnerabilityRecord,
    VulnerabilityRun,
)
from tps.services.errors import ServiceError

log = logging.getLogger(__name__)

_LOCK_KEY = 0x7495_0089  # held only while a run is being started
RunStatus = Literal["running", "done", "stopped"]
STALE_AFTER = timedelta(minutes=15)  # a running run with no heartbeat for this long stopped


class RefreshInProgress(ServiceError):
    status_code = 409

    def __init__(self) -> None:
        super().__init__("A vulnerabilities refresh is already running")


class OutOfScope(ServiceError):
    status_code = 422

    def __init__(self, ids: Sequence[str]) -> None:
        super().__init__(f"Not software that runs anywhere: {', '.join(ids)}")


class UnknownRecord(ServiceError):
    status_code = 422


class UnknownProduct(ServiceError):
    status_code = 404

    def __init__(self, product_id: str) -> None:
        super().__init__(f"Not in the catalog: {product_id}")


# --- Reading what is stored ---


def _scope(session: Session, user: CurrentUser) -> list[ScopedProduct]:
    snap = snapshot_builder.current(session, user)
    return _scope_of(snap)


def _scope_of(snap: ReportSnapshot) -> list[ScopedProduct]:
    return vulnerabilities.in_scope(report.software_rows(snap, team_id=None))


def _cpes(session: Session) -> dict[str, str | None]:
    return {
        pid: cpe
        for pid, cpe in session.execute(
            select(SoftwareProductRow.product_id, SoftwareProductRow.nvd_cpe)
        )
    }


def _records(session: Session) -> dict[str, list[VulnerabilityRecord]]:
    out: dict[str, list[VulnerabilityRecord]] = defaultdict(list)
    for row in session.scalars(select(VulnerabilityRecordRow).order_by(VulnerabilityRecordRow.pk)):
        out[row.product_id].append(VulnerabilityRecord.model_validate(row.payload))
    return dict(out)


def _reads(session: Session) -> dict[str, ProductRead]:
    return {
        r.product_id: ProductRead(cpe=r.cpe, read_at=r.read_at, not_yet_scored=r.not_yet_scored)
        for r in session.scalars(select(VulnerabilityReadRow))
    }


def _run(row: VulnerabilityRunRow, now: datetime | None = None) -> VulnerabilityRun:
    results = [ProductReadResult.model_validate(r) for r in row.results]
    status = row.status
    note = row.note
    if status == "running" and (now or datetime.now(UTC)) - row.heartbeat_at > STALE_AFTER:
        status, note = "stopped", note or "Stopped before it finished."
    return VulnerabilityRun(
        run_id=row.run_id,
        started_at=row.started_at,
        finished_at=row.finished_at,
        created_by=row.created_by,
        status=cast(RunStatus, status),
        product_ids=row.product_ids,
        total=row.total,
        done=sum(1 for r in results if r.status != "not_mapped"),
        current=row.current,
        results=results,
        failed_count=vulnerabilities.run_counts(results),
        note=note,
    )


def _latest(session: Session) -> VulnerabilityRunRow | None:
    return session.scalars(
        select(VulnerabilityRunRow).order_by(VulnerabilityRunRow.started_at.desc()).limit(1)
    ).first()


def last_run(session: Session) -> VulnerabilityRun | None:
    row = _latest(session)
    return _run(row) if row else None


def view(
    session: Session,
    user: CurrentUser,
    *,
    q: str | None = None,
    exploited: bool = False,
    critical: bool = False,
    outside: bool = False,
    where: str | None = None,
) -> VulnerabilitiesView:
    """D-90 §8: the ranges are compared with the snapshot's versions when the page is read,
    so a saved version change shows without a refresh. D-91 §5: `where` narrows to one
    record (422 for one the snapshot does not hold)."""
    snap = snapshot_builder.current(session, user)
    at = None
    if where:
        try:
            at = vulnerabilities.where_in(snap, where)
        except UnknownWhere as exc:
            raise UnknownRecord(str(exc)) from exc
    return vulnerabilities.view(
        _scope_of(snap),
        _cpes(session),
        _records(session),
        _reads(session),
        last_run(session),
        q=q,
        exploited=exploited,
        critical=critical,
        outside=outside,
        where=at,
    )


def stored(session: Session, snap: ReportSnapshot) -> Stored:
    """D-91 §6: what Summary's CVE counts read, with the snapshot it was given."""
    return Stored(
        _scope_of(snap), _cpes(session), _records(session), _reads(session), last_run(session)
    )


# --- Refresh ---


@dataclass
class Read:
    """One product's NVD read: `records` None when it failed (its stored CVEs are kept)."""

    product: ScopedProduct
    cpe: str
    records: list[VulnerabilityRecord] | None
    read_count: int = 0
    not_yet_scored: int = 0
    message: str | None = None


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=get_settings().nvd_timeout_seconds,
        headers={"User-Agent": "tps-vulnerabilities-refresh"},
    )


async def _read_one(
    http: Http,
    pacer: nvd.Pacer,
    p: ScopedProduct,
    cpe: str,
    kev: dict[str, KevEntry],
    now: datetime,
    epss_failed: list[str],
) -> Read:
    try:
        match = vulnerabilities.match_string(cpe, p.operating_system)
        raw = await nvd.cves(http, pacer, match, cpe)
    except ProviderError as exc:
        return Read(p, cpe, None, message=str(exc))
    except Exception as exc:  # a provider bug must not stop the other products
        log.exception("NVD read for %s failed", p.product_id)
        return Read(p, cpe, None, message=f"Unexpected error ({type(exc).__name__})")
    kept = vulnerabilities.keep(raw, kev, now.date())
    scores: dict[str, EpssScore] = {}
    if kept.cves:
        try:
            scores = await epss.scores(http, [c.cve_id for c in kept.cves])
        except ProviderError as exc:
            log.warning("EPSS unavailable: %s", exc)
            epss_failed.append(str(exc))
    records = [
        vulnerabilities.record(c, kev.get(c.cve_id), scores.get(c.cve_id)) for c in kept.cves
    ]
    return Read(p, cpe, records, read_count=len(raw), not_yet_scored=kept.not_yet_scored)


async def read_all(
    targets: Sequence[tuple[ScopedProduct, str]],
    now: datetime,
    on_read: Callable[[Read, ScopedProduct | None], None],
    pacer: nvd.Pacer | None = None,
) -> str | None:
    """Read every target in turn; `on_read` gets each result and the next product. The KEV
    catalog comes first: without it no product is read (an old KEV CVE would be dropped).
    Returns a run-wide note."""
    pacer = pacer or nvd.Pacer()
    async with make_client() as client:
        http = Http(client, concurrency=2, per_host=1, retries=get_settings().evidence_retries)
        try:
            kev = await cisa_kev.catalog(http)
        except ProviderError as exc:
            for i, (p, cpe) in enumerate(targets):
                nxt = targets[i + 1][0] if i + 1 < len(targets) else None
                on_read(Read(p, cpe, None, message=f"Not read: {exc}"), nxt)
            return f"The CISA KEV catalog could not be read, so nothing was replaced ({exc})."
        epss_failed: list[str] = []
        for i, (p, cpe) in enumerate(targets):
            read = await _read_one(http, pacer, p, cpe, kev, now, epss_failed)
            on_read(read, targets[i + 1][0] if i + 1 < len(targets) else None)
    if epss_failed:
        return f"FIRST EPSS could not be read, so some CVEs have no EPSS ({epss_failed[0]})."
    return None


def _store(session: Session, read: Read, now: datetime) -> None:
    if read.records is None:
        return  # a failed read keeps the product's stored CVEs
    pid = read.product.product_id
    session.execute(delete(VulnerabilityRecordRow).where(VulnerabilityRecordRow.product_id == pid))
    session.add_all(
        VulnerabilityRecordRow(
            product_id=pid,
            cve_id=r.cve_id,
            payload=r.model_dump(mode="json"),
            retrieved_at=now,
        )
        for r in read.records
    )
    row = session.get(VulnerabilityReadRow, pid) or VulnerabilityReadRow(product_id=pid)
    row.cpe, row.read_at = read.cpe, now
    row.read_count, row.not_yet_scored = read.read_count, read.not_yet_scored
    session.add(row)


def _start(
    session: Session, user: CurrentUser, product_ids: Sequence[str] | None
) -> tuple[VulnerabilityRunRow, list[tuple[ScopedProduct, str]]]:
    if not session.execute(select(func.pg_try_advisory_xact_lock(_LOCK_KEY))).scalar():
        session.rollback()
        raise RefreshInProgress()
    latest = _latest(session)
    if latest is not None and _run(latest).status == "running":
        session.rollback()
        raise RefreshInProgress()
    scope = _scope(session, user)
    chosen = scope
    if product_ids is not None:
        outside = vulnerabilities.outside_scope(product_ids, {p.product_id for p in scope})
        if outside:
            session.rollback()
            raise OutOfScope(outside)
        wanted = set(product_ids)
        chosen = [p for p in scope if p.product_id in wanted]
    cpes = _cpes(session)
    targets = [(p, c) for p in chosen if (c := cpes.get(p.product_id))]
    now = datetime.now(UTC)
    row = VulnerabilityRunRow(
        run_id=str(uuid.uuid4()),
        started_at=now,
        heartbeat_at=now,
        created_by=user.id,
        status="running",
        product_ids=list(dict.fromkeys(product_ids)) if product_ids is not None else None,
        total=len(targets),
        current=targets[0][0].display_name if targets else None,
        results=[
            ProductReadResult(
                product_id=p.product_id, display_name=p.display_name, status="not_mapped"
            ).model_dump(mode="json")
            for p in chosen
            if not cpes.get(p.product_id)
        ],
    )
    session.add(row)
    session.commit()
    return row, targets


def refresh(
    session: Session, user: CurrentUser, product_ids: Sequence[str] | None = None
) -> VulnerabilityRun:
    """Read NVD for every mapped product in scope (or the products named), storing each
    product as it is read. Takes a few minutes: NVD's public limit is 5 requests in 30
    seconds."""
    row, targets = _start(session, user, product_ids)
    started = row.started_at

    def on_read(read: Read, nxt: ScopedProduct | None) -> None:
        now = datetime.now(UTC)
        _store(session, read, now)
        result = ProductReadResult(
            product_id=read.product.product_id,
            display_name=read.product.display_name,
            cpe=read.cpe,
            status="ok" if read.records is not None else "failed",
            message=read.message,
            kept_count=len(read.records or ()),
            not_yet_scored=read.not_yet_scored,
            read_count=read.read_count,
        )
        row.results = [*row.results, result.model_dump(mode="json")]
        row.current = nxt.display_name if nxt else None
        row.heartbeat_at = now
        session.commit()

    try:
        row.note = asyncio.run(read_all(targets, started, on_read)) if targets else None
        row.status = "done"
    except Exception:
        log.exception("vulnerabilities refresh stopped")
        session.rollback()
        row.status, row.note = "stopped", "Stopped by an unexpected error; read products are kept."
    now = datetime.now(UTC)
    row.finished_at = row.heartbeat_at = now
    row.current = None
    session.add(row)
    session.execute(delete(VulnerabilityRunRow).where(VulnerabilityRunRow.run_id != row.run_id))
    session.commit()
    return _run(row)


# --- Find: CPE candidates from NVD's dictionary ---


def cpe_candidates(session: Session, product_id: str, name: str | None = None) -> CpeCandidates:
    """Find (D-89 §2): NVD's CPE dictionary searched by the name, and by the product's
    purpose too when it says more ("RHEL", "Red Hat Enterprise Linux"); nothing is set."""
    product = session.get(SoftwareProductRow, product_id)
    if product is None and not name:
        raise UnknownProduct(product_id)
    names: list[str] = []
    for n in (
        name,
        product.display_name if product else None,
        product.purpose if product else None,
    ):
        n = (n or "").strip()
        if n and n.casefold() not in {x.casefold() for x in names}:
            names.append(n)
    names = names[:2]
    query = " or ".join(names)
    if not names:
        return CpeCandidates(query="", candidates=[])

    async def fetch() -> tuple[list[CpeEntry], list[str]]:
        entries: list[CpeEntry] = []
        errors: list[str] = []
        async with make_client() as client:
            http, pacer = Http(client, per_host=1), nvd.Pacer()
            for n in names:
                try:
                    entries += await nvd.cpe_search(http, pacer, n)
                except ProviderError as exc:
                    errors.append(str(exc))
        return entries, errors

    entries, errors = asyncio.run(fetch())
    if len(errors) == len(names):
        return CpeCandidates(query=query, candidates=[], message=errors[0])
    return CpeCandidates(query=query, candidates=vulnerabilities.cpe_candidates(entries, names))
