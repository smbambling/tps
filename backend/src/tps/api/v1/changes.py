from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.schemas.changesets import (
    ChangePreview,
    ChangeRequest,
    DuplicateDraft,
    DuplicateRequest,
    RemoveBatchPreview,
    RemoveBatchRequest,
    RemoveBatchResult,
    SaveResult,
)
from tps.services import changes, duplicate

router = APIRouter(prefix="/changes", tags=["changes"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/preview", response_model=ChangePreview)
def preview_change(
    req: ChangeRequest,
    session: SessionDep,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
) -> ChangePreview:
    """Inventory records, and (D-96) risk acceptances previewed against the current
    snapshot, which a read may build (the user is its builder)."""
    return changes.preview(session, req, current_user)


@router.post("/save", response_model=SaveResult)
def save_change(
    req: ChangeRequest,
    session: SessionDep,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
) -> SaveResult:
    return changes.save(session, req, current_user)


@router.post("/remove-batch/preview", response_model=RemoveBatchPreview)
def preview_remove_batch(req: RemoveBatchRequest, session: SessionDep) -> RemoveBatchPreview:
    return changes.preview_batch(session, req)


@router.post("/remove-batch/save", response_model=RemoveBatchResult)
def save_remove_batch(
    req: RemoveBatchRequest,
    session: SessionDep,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
) -> RemoveBatchResult:
    """Catalog bulk removal: one transaction, a revision check per record (D-4)."""
    return changes.save_batch(session, req, current_user)


@router.post("/duplicate", response_model=DuplicateDraft)
def duplicate_draft(req: DuplicateRequest, session: SessionDep) -> DuplicateDraft:
    """Read-only: builds an unsaved draft; saving goes through preview → save."""
    return duplicate.build(session, req)
