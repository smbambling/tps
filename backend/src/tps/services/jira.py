"""Jira CSV import (preview → import, upsert by key), the Drivers list (D-26, O-5), the Jira
projects setting and the Jira page's setup and export guidance (D-50)."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tps.auth import CurrentUser
from tps.db.models import JiraImportRow, JiraTicketRow, SettingRow
from tps.domain import evaluate, jira, jira_queries
from tps.importers import jira_csv
from tps.reporting import snapshot_builder
from tps.schemas.changesets import ChangePreview, SaveResult
from tps.schemas.common import JiraWorkType
from tps.schemas.evidence import JiraTicket
from tps.schemas.jira import (
    JiraDrivers,
    JiraDriversChange,
    JiraFieldIds,
    JiraGuide,
    JiraImport,
    JiraImportReport,
    JiraProjects,
    JiraProjectsChange,
    JiraStatus,
    JiraUploadBatch,
)
from tps.services import inventory, snapshot_hook
from tps.services.errors import Blocked, ServiceError, StaleRevision

log = logging.getLogger(__name__)

DRIVERS_KEY = "jira_drivers"
PROJECTS_KEY = "jira_projects"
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


def last_imported_at(session: Session) -> datetime | None:
    """D-92 §1: when the latest Jira import was made."""
    return session.scalars(select(func.max(JiraImportRow.imported_at))).first()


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


def _report(session: Session, batch: JiraUploadBatch) -> tuple[JiraImportReport, list[JiraTicket]]:
    files = [(u.filename, jira_csv.parse(u.content)) for u in batch.files]
    tickets = jira.combined_tickets(p for _, p in files)
    keys = [t.key for t in tickets]
    existing = {
        r.key: _ticket(r)
        for r in session.scalars(select(JiraTicketRow).where(JiraTicketRow.key.in_(keys)))
    }
    report = jira.import_report(
        files=files,
        existing=existing,
        cmap=_cmap(session),
        drivers=drivers(session).values,
    )
    return report, tickets


def preview_import(session: Session, upload: JiraUploadBatch) -> JiraImportReport:
    try:
        return _report(session, upload)[0]
    finally:
        session.rollback()


def run_import(session: Session, upload: JiraUploadBatch, user: CurrentUser) -> JiraImport:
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


# --- Jira projects (D-50) ---


def _projects_row(session: Session, *, for_update: bool = False) -> SettingRow | None:
    stmt = select(SettingRow).where(SettingRow.key == PROJECTS_KEY)
    return session.scalars(stmt.with_for_update() if for_update else stmt).one_or_none()


def projects(session: Session) -> JiraProjects:
    row = _projects_row(session)
    if row is None:
        return JiraProjects(projects=[], field_ids=JiraFieldIds(), revision=0)
    return JiraProjects(
        projects=row.value.get("projects", []),
        field_ids=JiraFieldIds.model_validate(row.value.get("field_ids", {})),
        revision=row.revision,
        updated_by=row.updated_by,
        updated_at=row.updated_at,
    )


def _ticket_counts(session: Session) -> dict[str, int]:
    counts: dict[str, int] = {}
    for key in session.scalars(select(JiraTicketRow.key)):
        p = jira_queries.ticket_project(key)
        counts[p] = counts.get(p, 0) + 1
    return counts


def _projects_eval(
    session: Session, change: JiraProjectsChange, *, for_update: bool
) -> tuple[ChangePreview, SettingRow | None]:
    row = _projects_row(session, for_update=for_update)
    current_revision = row.revision if row else 0
    if change.base_revision != current_revision:
        raise StaleRevision(current_revision)
    current = projects(session)
    preview = jira_queries.projects_preview(
        current=current.projects,
        current_ids=current.field_ids,
        proposed=change.projects,
        proposed_ids=change.field_ids,
        base_revision=change.base_revision,
        ticket_counts=_ticket_counts(session),
    )
    return preview, row


def projects_preview(session: Session, change: JiraProjectsChange) -> ChangePreview:
    try:
        return _projects_eval(session, change, for_update=False)[0]
    finally:
        session.rollback()


def projects_save(session: Session, change: JiraProjectsChange, user: CurrentUser) -> SaveResult:
    try:
        preview, row = _projects_eval(session, change, for_update=True)
        if preview.is_blocked:
            raise Blocked(preview)
        now = datetime.now(UTC)
        if row is None:
            row = SettingRow(key=PROJECTS_KEY, revision=0, created_by=user.id, created_at=now)
            session.add(row)
        row.value = {
            "projects": [p.model_dump() for p in jira_queries.normalize_projects(change.projects)],
            "field_ids": jira_queries.normalize_ids(change.field_ids).model_dump(),
        }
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
        log.exception("snapshot rebuild failed after saving the Jira projects")
    return SaveResult(
        target_type="jira_projects",
        target_id=PROJECTS_KEY,
        operation="upsert",
        revision=revision,
        preview=preview,
    )


# --- The Jira page's guidance (D-50) ---


def guide(session: Session, user: CurrentUser) -> JiraGuide:
    """Setup facts and every query, for the snapshot's assessment date (as Overview)."""
    on = snapshot_builder.current(session, user).assessment_date
    settings = projects(session)
    records = [
        jira_queries.RecordComponent("platform", p.platform_id, p.display_name, p.jira_component)
        for p in inventory.list_records(session, "platform")
    ] + [
        jira_queries.RecordComponent("service", s.service_id, s.display_name, s.jira_component)
        for s in inventory.list_records(session, "service")
    ]
    try:
        return jira_queries.guide(
            on=on,
            projects=settings.projects,
            ids=settings.field_ids,
            records=records,
            drivers=drivers(session).values,
            tickets=load_tickets(session),
        )
    finally:
        session.rollback()
