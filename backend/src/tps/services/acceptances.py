"""Risk acceptances (D-96): reads, and preview → save through `/changes` (D-4).

States, placement and counts come from `domain/acceptances.py` against the current
snapshot when read; nothing computed is stored. Saving keeps the previous version in the
history, checks the revision (409) and rebuilds the snapshot.
"""

import logging
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from tps.auth import CurrentUser
from tps.db.models import RiskAcceptanceFindingRow, RiskAcceptanceHistoryRow, RiskAcceptanceRow
from tps.domain import acceptances as domain
from tps.domain import report
from tps.reporting import snapshot_builder
from tps.schemas.acceptance_views import AcceptableFindings, AcceptanceDetail, AcceptanceList
from tps.schemas.acceptances import (
    AcceptanceState,
    AcceptanceStateCount,
    FindingKey,
    HistoryEntry,
    StoredAcceptance,
    StoredFinding,
)
from tps.schemas.changesets import ChangePreview, ChangeRequest, SaveResult
from tps.schemas.snapshot import ReportSnapshot
from tps.services import snapshot_hook
from tps.services.errors import Blocked, InvalidPayload, NotFound, StaleRevision

log = logging.getLogger(__name__)

_LOAD = (selectinload(RiskAcceptanceRow.findings), selectinload(RiskAcceptanceRow.history))


# --- Rows ↔ schemas ---


def _finding(f: RiskAcceptanceFindingRow) -> StoredFinding:
    return StoredFinding.model_validate(
        {
            "key": {
                "record_kind": f.record_kind,
                "record_id": f.record_id,
                "finding_type": f.finding_type,
                "product_id": f.product_id,
                "line": f.line,
            },
            "accepted_as": f.accepted_as,
            "record_name": f.record_name,
            "label": f.label,
        }
    )


def stored(row: RiskAcceptanceRow) -> StoredAcceptance:
    return StoredAcceptance(
        acceptance_id=row.acceptance_id,
        name=row.name,
        reason=row.reason,
        accepted_until=row.accepted_until,
        revision=row.revision,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_by=row.updated_by,
        updated_at=row.updated_at,
        findings=[_finding(f) for f in row.findings],
        history=[
            HistoryEntry(
                revision=h.revision,
                accepted_until=h.accepted_until,
                reason=h.reason,
                findings=[StoredFinding.model_validate(f) for f in h.findings],
                saved_by=h.saved_by,
                saved_at=h.saved_at,
            )
            for h in row.history
        ],
    )


def _row(
    session: Session, acceptance_id: str, *, for_update: bool = False
) -> RiskAcceptanceRow | None:
    stmt = select(RiskAcceptanceRow).where(RiskAcceptanceRow.acceptance_id == acceptance_id)
    stmt = stmt.options(*_LOAD)
    if for_update:
        stmt = stmt.with_for_update(of=RiskAcceptanceRow)
    return session.scalars(stmt).one_or_none()


def all_stored(session: Session) -> list[StoredAcceptance]:
    stmt = select(RiskAcceptanceRow).options(*_LOAD).order_by(RiskAcceptanceRow.acceptance_id)
    return [stored(r) for r in session.scalars(stmt)]


# --- Reads ---


def listing(
    session: Session,
    snap: ReportSnapshot,
    *,
    q: str = "",
    state: AcceptanceState | None = None,
    team_id: str | None = None,
) -> AcceptanceList:
    present = domain.acceptable(snap)
    total, counts, items = domain.listing(
        all_stored(session),
        present,
        domain.teams(snap),
        snap.assessment_date,
        q=q,
        state_filter=state,
        team_id=team_id,
    )
    return AcceptanceList(
        meta=report.meta(snap),
        q=q.strip(),
        state=state,
        team_id=team_id,
        total=total,
        states=[AcceptanceStateCount(state=s, count=n) for s, n in counts.items()],
        items=items,
    )


def detail(session: Session, snap: ReportSnapshot, acceptance_id: str) -> AcceptanceDetail:
    row = _row(session, acceptance_id)
    if row is None:
        raise NotFound(f"risk acceptance {acceptance_id} not found")
    a = stored(row)
    present = domain.acceptable(snap)
    s = domain.summary(a, present, domain.teams(snap), snap.assessment_date)
    return AcceptanceDetail(
        **s.model_dump(),
        meta=report.meta(snap),
        findings=domain.findings_view(a, present),
        history=domain.history_view(a),
    )


def findings_for(
    session: Session, snap: ReportSnapshot, records: Iterable[tuple[str, str]]
) -> AcceptableFindings:
    """What the asked records (a row, a fold's members, a record page) can accept."""
    asked = list(dict.fromkeys(records))
    known = set(domain.teams(snap))
    present = domain.acceptable(snap)
    return AcceptableFindings(
        meta=report.meta(snap),
        findings=domain.for_records(
            present, [r for r in asked if r in known], all_stored(session), snap.assessment_date
        ),
        unknown=[f"{k}:{i}" for k, i in asked if (k, i) not in known],
    )


# --- Preview → save ---


def _evaluate(
    session: Session, snap: ReportSnapshot, req: ChangeRequest, *, for_update: bool
) -> tuple[domain.Evaluation, RiskAcceptanceRow | None]:
    row = _row(session, req.target_id, for_update=for_update)
    creating = req.operation == "upsert" and req.base_revision == 0
    if row is None and not creating:
        raise NotFound(f"risk_acceptance {req.target_id} not found")
    if row is not None and not creating and row.revision != req.base_revision:
        raise StaleRevision(row.revision)
    current = None if creating or row is None else stored(row)
    others = [a for a in all_stored(session) if a.acceptance_id != req.target_id]
    try:
        evaluation = domain.evaluate(
            req,
            current,
            domain.acceptable(snap),
            snap.assessment_date,
            taken=row is not None,
            others=others,
        )
    except ValidationError as exc:
        raise InvalidPayload(exc.errors(include_url=False, include_context=False)) from exc
    return evaluation, row


def preview(session: Session, req: ChangeRequest, user: CurrentUser) -> ChangePreview:
    snap = snapshot_builder.current(session, user)
    try:
        return _evaluate(session, snap, req, for_update=False)[0].preview
    finally:
        session.rollback()


def _sync_findings(row: RiskAcceptanceRow, findings: Sequence[StoredFinding]) -> None:
    """Kept findings keep their row (the unique key never collides mid-flush)."""

    def key(f: RiskAcceptanceFindingRow) -> FindingKey:
        return _finding(f).key

    existing = {key(f): f for f in row.findings}
    out: list[RiskAcceptanceFindingRow] = []
    for n, f in enumerate(findings):
        r = existing.get(f.key) or RiskAcceptanceFindingRow(
            record_kind=f.key.record_kind,
            record_id=f.key.record_id,
            finding_type=f.key.finding_type,
            product_id=f.key.product_id,
            line=f.key.line,
        )
        r.position = n
        r.accepted_as = str(f.accepted_as)
        r.record_name = f.record_name
        r.label = f.label
        out.append(r)
    row.findings = out


def save(session: Session, req: ChangeRequest, user: CurrentUser) -> SaveResult:
    snap = snapshot_builder.current(session, user)
    try:
        evaluation, row = _evaluate(session, snap, req, for_update=True)
        if evaluation.preview.is_blocked:
            raise Blocked(evaluation.preview)
        revision: int | None
        if req.operation == "remove":
            session.delete(row)
            revision = None
        else:
            draft = evaluation.draft
            assert draft is not None
            now = datetime.now(UTC)
            if row is None:
                row = RiskAcceptanceRow(
                    acceptance_id=draft.acceptance_id,
                    revision=1,
                    created_by=user.id,
                    created_at=now,
                )
                session.add(row)
            else:
                if evaluation.preview.diffs:
                    before = stored(row)
                    row.history.append(
                        RiskAcceptanceHistoryRow(
                            revision=before.revision,
                            accepted_until=before.accepted_until,
                            reason=before.reason,
                            findings=[f.model_dump(mode="json") for f in before.findings],
                            saved_by=before.updated_by,
                            saved_at=before.updated_at,
                        )
                    )
                row.revision += 1
            row.name = draft.name
            row.reason = draft.reason
            row.accepted_until = draft.accepted_until
            _sync_findings(row, evaluation.findings)
            row.updated_by = user.id
            row.updated_at = now
            revision = row.revision
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise StaleRevision(None) from exc
    except BaseException:
        session.rollback()
        raise

    try:
        snapshot_hook.rebuild_after_save(session, user)
    except Exception:  # never undo a valid save (backend/CLAUDE.md)
        log.exception("snapshot rebuild failed after saving risk acceptance %s", req.target_id)

    return SaveResult(
        target_type="risk_acceptance",
        target_id=req.target_id,
        operation=req.operation,
        revision=revision,
        preview=evaluation.preview,
    )
