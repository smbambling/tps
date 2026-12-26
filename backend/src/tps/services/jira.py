"""Jira CSV import (preview → import, upsert by key) and the Drivers list (D-26, O-5)."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tps.auth import CurrentUser
from tps.db.models import JiraImportRow, JiraTicketRow, SettingRow
from tps.domain import evaluate, jira
from tps.importers import jira_csv
from tps.schemas.changesets import ChangePreview, SaveResult
from tps.schemas.common import JiraWorkType
from tps.schemas.evidence import JiraTicket
from tps.schemas.jira import (
    JiraDrivers,
    JiraDriversChange,
    JiraImport,
    JiraImportReport,
    JiraStatus,
    JiraUpload,
)
from tps.services import inventory, snapshot_hook
from tps.services.errors import Blocked, ServiceError, StaleRevision

log = logging.getLogger(__name__)

DRIVERS_KEY = "jira_drivers"
_IMPORT_LOCK = 0x7495_0003


class ImportRejected(ServiceError):
    status_code = 422

    def __init__(self, report: JiraImportReport) -> None:
        super().__init__("The file cannot be imported")
        self.report = report

    def detail(self) -> Any:
        return {"message": str(self), "report": self.report.model_dump(mode="json")}


# --- Reads ---


def _ticket(row: JiraTicketRow) -> JiraTicket:
    return JiraTicket(
        key=row.key,
        issue_type=row.issue_type,
        status=row.status,
        resolved_at=row.resolved_at,
        components=row.components,
        assignee=row.assignee,
        implementors=row.implementors,
        work_type=JiraWorkType(row.work_type) if row.work_type else None,
        drivers=row.drivers,
    )


def load_tickets(session: Session) -> list[JiraTicket]:
    return [_ticket(r) for r in session.scalars(select(JiraTicketRow).order_by(JiraTicketRow.key))]


def drivers(session: Session) -> JiraDrivers:
    row = session.get(SettingRow, DRIVERS_KEY)
    if row is None:
        return JiraDrivers(values=list(jira.DEFAULT_DRIVERS), revision=0)
    return JiraDrivers(
        values=list(row.value),
        revision=row.revision,
        updated_by=row.updated_by,
        updated_at=row.updated_at,
    )


def _cmap(session: Session) -> jira.ComponentMap:
    return evaluate.component_map(
        inventory.list_records(session, "platform"), inventory.list_records(session, "service")
    )


def _import(row: JiraImportRow) -> JiraImport:
    return JiraImport(
        import_id=row.import_id,
        imported_at=row.imported_at,
        created_by=row.created_by,
        report=JiraImportReport.model_validate(row.report),
    )


def list_imports(session: Session, limit: int = 20) -> list[JiraImport]:
    stmt = select(JiraImportRow).order_by(JiraImportRow.imported_at.desc()).limit(limit)
    return [_import(r) for r in session.scalars(stmt)]


def status(session: Session) -> JiraStatus:
    tickets = load_tickets(session)
    last = list_imports(session, limit=1)
    return JiraStatus(
        ticket_count=len(tickets),
        last_import=last[0] if last else None,
        unattributed=jira.unattributed(tickets, _cmap(session)),
        unknown_drivers=jira.unknown_drivers(tickets, drivers(session).values),
    )


# --- Import ---


def _report(session: Session, upload: JiraUpload) -> tuple[JiraImportReport, list[JiraTicket]]:
    parsed = jira_csv.parse(upload.content)
    keys = [t.key for t in parsed.tickets]
    existing = {
        r.key: _ticket(r)
        for r in session.scalars(select(JiraTicketRow).where(JiraTicketRow.key.in_(keys)))
    }
    report = jira.import_report(
        filename=upload.filename,
        parsed=parsed,
        existing=existing,
        cmap=_cmap(session),
        drivers=drivers(session).values,
    )
    return report, parsed.tickets


def preview_import(session: Session, upload: JiraUpload) -> JiraImportReport:
    try:
        return _report(session, upload)[0]
    finally:
        session.rollback()


def run_import(session: Session, upload: JiraUpload, user: CurrentUser) -> JiraImport:
    """Upsert every ticket by key (re-importing never double-counts), then rebuild."""
    try:
        session.execute(select(func.pg_advisory_xact_lock(_IMPORT_LOCK)))
        report, tickets = _report(session, upload)
        if not report.can_import:
            raise ImportRejected(report)
        now = datetime.now(UTC)
        for t in tickets:
            row = session.get(JiraTicketRow, t.key)
            if row is None:
                row = JiraTicketRow(key=t.key, revision=1, created_by=user.id, created_at=now)
                session.add(row)
            elif _ticket(row).model_dump() == t.model_dump():
                continue
            else:
                row.revision += 1
            data = t.model_dump(mode="json", exclude={"key", "resolved_at"})
            for field, value in data.items():
                setattr(row, field, value)
            row.resolved_at = t.resolved_at
            row.updated_by = user.id
            row.updated_at = now
        record = JiraImportRow(
            import_id=str(uuid.uuid4()),
            imported_at=now,
            created_by=user.id,
            report=report.model_dump(mode="json"),
        )
        session.add(record)
        session.commit()
    except BaseException:
        session.rollback()
        raise
    result = _import(record)
    try:
        snapshot_hook.rebuild_after_save(session, user)
    except Exception:
        log.exception("snapshot rebuild failed after a Jira import")
    return result


# --- Drivers list ---


def _drivers_eval(
    session: Session, change: JiraDriversChange, *, for_update: bool
) -> tuple[ChangePreview, SettingRow | None]:
    stmt = select(SettingRow).where(SettingRow.key == DRIVERS_KEY)
    row = session.scalars(stmt.with_for_update() if for_update else stmt).one_or_none()
    current_revision = row.revision if row else 0
    if change.base_revision != current_revision:
        raise StaleRevision(current_revision)
    current = list(row.value) if row else list(jira.DEFAULT_DRIVERS)
    preview = jira.drivers_preview(
        current=current,
        proposed=change.values,
        base_revision=change.base_revision,
        tickets=load_tickets(session),
    )
    return preview, row


def drivers_preview(session: Session, change: JiraDriversChange) -> ChangePreview:
    try:
        return _drivers_eval(session, change, for_update=False)[0]
    finally:
        session.rollback()


def drivers_save(session: Session, change: JiraDriversChange, user: CurrentUser) -> SaveResult:
    try:
        preview, row = _drivers_eval(session, change, for_update=True)
        if preview.is_blocked:
            raise Blocked(preview)
        now = datetime.now(UTC)
        if row is None:
            row = SettingRow(key=DRIVERS_KEY, revision=0, created_by=user.id, created_at=now)
            session.add(row)
        row.value = jira.normalize_drivers(change.values)
        row.revision += 1
        row.updated_by = user.id
        row.updated_at = now
        revision = row.revision
        session.commit()
    except IntegrityError as exc:  # a concurrent first save created the row
        session.rollback()
        raise StaleRevision(None) from exc
    except BaseException:
        session.rollback()
        raise
    try:
        snapshot_hook.rebuild_after_save(session, user)
    except Exception:
        log.exception("snapshot rebuild failed after saving the Drivers list")
    return SaveResult(
        target_type="jira_drivers",
        target_id=DRIVERS_KEY,
        operation="upsert",
        revision=revision,
        preview=preview,
    )
