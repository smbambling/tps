"""Preview → save (D-4): revision check, server-side preview, audit, snapshot rebuild."""

import logging
from typing import Any

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tps.auth import CurrentUser
from tps.domain.changes import Evaluation, evaluate
from tps.schemas.changesets import ChangePreview, ChangeRequest, SaveResult
from tps.services import inventory, snapshot_hook
from tps.services.errors import Blocked, InvalidPayload, NotFound, StaleRevision

log = logging.getLogger(__name__)


def _evaluate(session: Session, req: ChangeRequest, *, for_update: bool) -> tuple[Evaluation, Any]:
    row = inventory.load_row(session, req.target_type, req.target_id, for_update=for_update)
    creating = req.operation == "upsert" and req.base_revision == 0
    if row is None and not creating:
        raise NotFound(f"{req.target_type} {req.target_id} not found")
    if row is not None and not creating and row.revision != req.base_revision:
        raise StaleRevision(row.revision)

    current = None if creating or row is None else inventory.SCHEMA[req.target_type](row)
    ctx = inventory.build_context(
        session, req.target_type, req.target_id, target_exists=row is not None
    )
    try:
        evaluation = evaluate(req, current, ctx)
    except ValidationError as exc:
        raise InvalidPayload(exc.errors(include_url=False, include_context=False)) from exc
    return evaluation, row


def preview(session: Session, req: ChangeRequest) -> ChangePreview:
    try:
        evaluation, _ = _evaluate(session, req, for_update=False)
        return evaluation.preview
    finally:
        session.rollback()


def save(session: Session, req: ChangeRequest, user: CurrentUser) -> SaveResult:
    try:
        evaluation, row = _evaluate(session, req, for_update=True)
        if evaluation.preview.is_blocked:
            raise Blocked(evaluation.preview)

        revision: int | None
        if req.operation == "remove":
            if req.target_type == "team":
                inventory.unassign_team(session, req.target_id, user)
            session.delete(row)
            revision = None
        else:
            created = row is None
            if created:
                row = inventory.ROW_TYPES[req.target_type]()
                session.add(row)
            inventory.write_draft(row, evaluation.effective)
            inventory.stamp(row, user, created=created)
            revision = row.revision
        session.commit()
    except IntegrityError as exc:
        # A concurrent write slipped past the checks (e.g. same new ID): treat as stale.
        session.rollback()
        raise StaleRevision(None) from exc
    except BaseException:
        session.rollback()
        raise

    try:
        snapshot_hook.rebuild_after_save(session, user)
    except Exception:  # never undo a valid save (backend/CLAUDE.md)
        log.exception("snapshot rebuild failed after saving %s %s", req.target_type, req.target_id)

    return SaveResult(
        target_type=req.target_type,
        target_id=req.target_id,
        operation=req.operation,
        revision=revision,
        preview=evaluation.preview,
    )
