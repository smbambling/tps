"""The managed Environments list (D-43): read, list edits and Replace, with preview → save."""

import logging
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from tps.auth import CurrentUser
from tps.db.models import ServiceRow, SettingRow
from tps.domain import environments as env
from tps.schemas.changesets import ChangePreview, SaveResult
from tps.schemas.environments import (
    EnvironmentInstance,
    EnvironmentReplace,
    Environments,
    EnvironmentsChange,
)
from tps.services import snapshot_hook
from tps.services.errors import Blocked, StaleRevision

log = logging.getLogger(__name__)

KEY = "environments"


def _row(session: Session, *, for_update: bool = False) -> SettingRow | None:
    stmt = select(SettingRow).where(SettingRow.key == KEY)
    return session.scalars(stmt.with_for_update() if for_update else stmt).one_or_none()


def list_values(session: Session) -> list[str]:
    row = _row(session)
    return list(row.value) if row else list(env.DEFAULT_ENVIRONMENTS)


def _services(session: Session, *, for_update: bool = False) -> list[ServiceRow]:
    stmt = (
        select(ServiceRow)
        .options(selectinload(ServiceRow.instances))
        .order_by(ServiceRow.service_id)
    )
    return list(session.scalars(stmt.with_for_update() if for_update else stmt))


def _uses(rows: list[ServiceRow]) -> dict[str, list[EnvironmentInstance]]:
    out: dict[str, list[EnvironmentInstance]] = defaultdict(list)
    for s in rows:
        for i in s.instances:
            if i.environment:
                out[i.environment].append(
                    EnvironmentInstance(
                        service_id=s.service_id,
                        service_name=s.display_name,
                        instance_id=i.instance_id,
                        instance_name=i.display_name,
                    )
                )
    return out


def get(session: Session) -> Environments:
    row = _row(session)
    values = list(row.value) if row else list(env.DEFAULT_ENVIRONMENTS)
    rows = _services(session)
    uses = _uses(rows)
    used_by = {i.service_id for insts in uses.values() for i in insts}
    return Environments(
        values=values,
        revision=row.revision if row else 0,
        updated_by=row.updated_by if row else None,
        updated_at=row.updated_at if row else None,
        in_use=env.in_use(uses, values),
        service_revisions={s.service_id: s.revision for s in rows if s.service_id in used_by},
    )


def _list_eval(
    session: Session, change: EnvironmentsChange, *, for_update: bool
) -> tuple[ChangePreview, SettingRow | None, dict[str, str], list[ServiceRow]]:
    row = _row(session, for_update=for_update)
    current_revision = row.revision if row else 0
    if change.base_revision != current_revision:
        raise StaleRevision(current_revision)
    current = list(row.value) if row else list(env.DEFAULT_ENVIRONMENTS)
    renames = env.case_renames(current, change.values)
    rows = _services(session, for_update=for_update and bool(renames))
    uses = _uses(rows)
    affected = {i.service_id for old in renames for i in uses.get(old, [])}
    for s in rows:
        if s.service_id in affected and change.service_revisions.get(s.service_id) != s.revision:
            raise StaleRevision(s.revision)
    preview = env.list_preview(
        current=current,
        proposed=change.values,
        base_revision=change.base_revision,
        uses=uses,
    )
    return preview, row, renames, [s for s in rows if s.service_id in affected]


def preview(session: Session, change: EnvironmentsChange) -> ChangePreview:
    try:
        return _list_eval(session, change, for_update=False)[0]
    finally:
        session.rollback()


def save(session: Session, change: EnvironmentsChange, user: CurrentUser) -> SaveResult:
    renamed_services: list[ServiceRow] = []
    try:
        result, row, renames, renamed_services = _list_eval(session, change, for_update=True)
        if result.is_blocked:
            raise Blocked(result)
        now = datetime.now(UTC)
        for s in renamed_services:
            for i in s.instances:
                if i.environment in renames:
                    i.environment = renames[i.environment]
            s.revision += 1
            s.updated_by = user.id
            s.updated_at = now
        if row is None:
            row = SettingRow(key=KEY, revision=0, created_by=user.id, created_at=now)
            session.add(row)
        row.value = env.normalize(change.values)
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
    if renamed_services:
        try:
            snapshot_hook.rebuild_after_save(session, user)
        except Exception:
            log.exception("snapshot rebuild failed after renaming an environment")
    return SaveResult(
        target_type="environments",
        target_id=env.TARGET_ID,
        operation="upsert",
        revision=revision,
        preview=result,
    )


def _replace_eval(
    session: Session, req: EnvironmentReplace, *, for_update: bool
) -> tuple[ChangePreview, list[ServiceRow]]:
    rows = _services(session, for_update=for_update)
    uses = _uses(rows)
    affected = {i.service_id for i in uses.get(req.from_value, [])}
    for s in rows:
        if s.service_id in affected and req.service_revisions.get(s.service_id) != s.revision:
            raise StaleRevision(s.revision)
    result = env.replace_preview(
        from_value=req.from_value,
        to_value=req.to_value,
        values=list_values(session),
        uses=uses,
    )
    return result, [s for s in rows if s.service_id in affected]


def replace_preview(session: Session, req: EnvironmentReplace) -> ChangePreview:
    try:
        return _replace_eval(session, req, for_update=False)[0]
    finally:
        session.rollback()


def replace_save(session: Session, req: EnvironmentReplace, user: CurrentUser) -> SaveResult:
    try:
        result, rows = _replace_eval(session, req, for_update=True)
        if result.is_blocked:
            raise Blocked(result)
        now = datetime.now(UTC)
        for s in rows:
            for i in s.instances:
                if i.environment == req.from_value:
                    i.environment = req.to_value
            s.revision += 1
            s.updated_by = user.id
            s.updated_at = now
        session.commit()
    except BaseException:
        session.rollback()
        raise
    try:
        snapshot_hook.rebuild_after_save(session, user)
    except Exception:
        log.exception("snapshot rebuild failed after replacing an environment")
    return SaveResult(
        target_type="environments",
        target_id=env.TARGET_ID,
        operation="upsert",
        revision=None,
        preview=result,
    )
