"""Preview → save (D-4): revision check, server-side preview, audit, snapshot rebuild."""

import logging
from typing import Any

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tps.auth import CurrentUser
from tps.domain.changes import Evaluation, evaluate
from tps.schemas.changesets import (
    ChangePreview,
    ChangeRequest,
    RemoveBatchPreview,
    RemoveBatchRequest,
    RemoveBatchResult,
    SaveResult,
    TargetType,
)
from tps.services import acceptances, inventory, snapshot_hook
from tps.services.errors import Blocked, InvalidPayload, NotFound, StaleRevision

BATCH_TYPES = frozenset({"software_product"})

log = logging.getLogger(__name__)


def _target(req: ChangeRequest) -> TargetType:
    if req.target_type == "risk_acceptance":
        raise InvalidPayload([{"msg": "A risk acceptance is not an inventory record."}])
    return req.target_type


def _evaluate(session: Session, req: ChangeRequest, *, for_update: bool) -> tuple[Evaluation, Any]:
    target = _target(req)
    row = inventory.load_row(session, target, req.target_id, for_update=for_update)
    creating = req.operation == "upsert" and req.base_revision == 0
    if row is None and not creating:
        raise NotFound(f"{req.target_type} {req.target_id} not found")
    if row is not None and not creating and row.revision != req.base_revision:
        raise StaleRevision(row.revision)

    current = None if creating or row is None else inventory.SCHEMA[target](row)
    ctx = inventory.build_context(session, target, req.target_id, target_exists=row is not None)
    try:
        evaluation = evaluate(req, current, ctx)
    except ValidationError as exc:
        raise InvalidPayload(exc.errors(include_url=False, include_context=False)) from exc
    return evaluation, row


def preview(session: Session, req: ChangeRequest, user: CurrentUser) -> ChangePreview:
    if req.target_type == "risk_acceptance":  # D-96
        return acceptances.preview(session, req, user)
    try:
        evaluation, _ = _evaluate(session, req, for_update=False)
        return evaluation.preview
    finally:
        session.rollback()


def save(session: Session, req: ChangeRequest, user: CurrentUser) -> SaveResult:
    if req.target_type == "risk_acceptance":  # D-96
        return acceptances.save(session, req, user)
    target = _target(req)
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
                row = inventory.ROW_TYPES[target]()
                session.add(row)
            inventory.write_draft(row, evaluation.effective, user)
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


def _check_batch(batch: RemoveBatchRequest) -> None:
    for req in batch.changes:
        if req.operation != "remove" or req.target_type not in BATCH_TYPES:
            raise InvalidPayload([{"msg": "Only catalog product removals can be sent together."}])
    ids = [(r.target_type, r.target_id) for r in batch.changes]
    if len(set(ids)) != len(ids):
        raise InvalidPayload([{"msg": "A record is listed twice."}])


def preview_batch(session: Session, batch: RemoveBatchRequest) -> RemoveBatchPreview:
    """Each removal's preview; a stale revision anywhere is a 409 (D-4)."""
    _check_batch(batch)
    try:
        return RemoveBatchPreview(
            previews=[_evaluate(session, r, for_update=False)[0].preview for r in batch.changes]
        )
    finally:
        session.rollback()


def save_batch(session: Session, batch: RemoveBatchRequest, user: CurrentUser) -> RemoveBatchResult:
    """All or nothing: any stale revision is a 409 and any blocked removal a 422 naming it;
    otherwise every record is removed in one transaction and the snapshot rebuilds once."""
    _check_batch(batch)
    results: list[SaveResult] = []
    try:
        evaluated = [(r, *_evaluate(session, r, for_update=True)) for r in batch.changes]
        for _, evaluation, _ in evaluated:
            if evaluation.preview.is_blocked:
                raise Blocked(evaluation.preview)
        for req, evaluation, row in evaluated:
            session.delete(row)
            results.append(
                SaveResult(
                    target_type=req.target_type,
                    target_id=req.target_id,
                    operation=req.operation,
                    revision=None,
                    preview=evaluation.preview,
                )
            )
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
        log.exception("snapshot rebuild failed after removing %d records", len(results))
    return RemoveBatchResult(results=results)
