"""Build and store the report snapshot (inventory + evidence → `domain.evaluate`).

A failed rebuild keeps the previous snapshot and appends a `build_warnings` entry;
it never touches the user's already-committed save.
"""

import logging
import uuid
from datetime import UTC, date, datetime

from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from tps.auth import CurrentUser
from tps.db.models import ReportSnapshotRow
from tps.domain import evaluate
from tps.schemas.snapshot import BuildWarning, ReportSnapshot
from tps.services import evidence, inventory, jira
from tps.services.errors import ServiceError

log = logging.getLogger(__name__)

_LOCK_KEY = 0x7495_0001  # serializes concurrent builds


class SnapshotUnavailable(ServiceError):
    status_code = 503

    def __init__(self) -> None:
        super().__init__("The report snapshot could not be built; see the server log")


def today() -> date:
    return datetime.now(UTC).date()


def _latest(session: Session, *, for_update: bool = False) -> ReportSnapshotRow | None:
    stmt = select(ReportSnapshotRow).order_by(ReportSnapshotRow.generated_at.desc()).limit(1)
    if for_update:
        stmt = stmt.with_for_update()
    return session.scalars(stmt).first()


def load(session: Session) -> ReportSnapshot | None:
    row = _latest(session)
    if row is None:
        return None
    try:
        snap = ReportSnapshot.model_validate(row.payload)
    except ValidationError:
        # Stored by an older snapshot format: it is derived data, so `current` rebuilds it.
        log.info("stored snapshot has an older format; it will be rebuilt")
        return None
    return snap.model_copy(
        update={"build_warnings": [BuildWarning.model_validate(w) for w in row.build_warnings]}
    )


def build(
    session: Session, user: CurrentUser, *, assessment_date: date | None = None
) -> ReportSnapshot:
    """Evaluate and store a new snapshot, replacing the previous one. Commits."""
    session.execute(select(func.pg_advisory_xact_lock(_LOCK_KEY)))
    now = datetime.now(UTC)
    snap = evaluate.build_snapshot(
        snapshot_id=str(uuid.uuid4()),
        assessment_date=assessment_date or now.date(),
        generated_at=now,
        teams=inventory.list_records(session, "team"),
        products=inventory.list_records(session, "software_product"),
        platforms=inventory.list_records(session, "platform"),
        services=inventory.list_records(session, "service"),
        evidence=evidence.load_index(session),
        tickets=jira.load_tickets(session),
        evidence_refreshed_at=run.finished_at if (run := evidence.last_run(session)) else None,
    )
    session.execute(delete(ReportSnapshotRow))
    session.add(
        ReportSnapshotRow(
            snapshot_id=snap.snapshot_id,
            generated_at=snap.generated_at,
            assessment_date=snap.assessment_date,
            payload=snap.model_dump(mode="json", exclude={"build_warnings"}),
            build_warnings=[],
            created_by=user.id,
        )
    )
    session.commit()
    return snap


def _record_failure(session: Session, message: str) -> None:
    row = _latest(session, for_update=True)
    if row is None:
        session.rollback()
        return
    warning = BuildWarning(at=datetime.now(UTC), message=message)
    row.build_warnings = [*row.build_warnings, warning.model_dump(mode="json")]
    session.commit()


def rebuild(
    session: Session, user: CurrentUser, *, assessment_date: date | None = None
) -> ReportSnapshot | None:
    """Build; on failure keep the previous snapshot, add a warning, and return None."""
    try:
        return build(session, user, assessment_date=assessment_date)
    except Exception as exc:
        session.rollback()
        log.exception("report snapshot rebuild failed")
        try:
            _record_failure(session, f"Rebuild failed; showing the previous snapshot ({exc})")
        except Exception:
            session.rollback()
            log.exception("could not record the snapshot build warning")
        return None


def current(session: Session, user: CurrentUser, *, on: date | None = None) -> ReportSnapshot:
    """The stored snapshot, built first if missing or assessed before today."""
    on = on or today()
    snap = load(session)
    if snap is None or snap.assessment_date < on:
        rebuild(session, user, assessment_date=on)
        snap = load(session)
    if snap is None:
        raise SnapshotUnavailable()
    return snap
