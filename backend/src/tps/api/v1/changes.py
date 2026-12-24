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
    SaveResult,
)
from tps.services import changes, duplicate

router = APIRouter(prefix="/changes", tags=["changes"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/preview", response_model=ChangePreview)
def preview_change(req: ChangeRequest, session: SessionDep) -> ChangePreview:
    return changes.preview(session, req)


@router.post("/save", response_model=SaveResult)
def save_change(
    req: ChangeRequest,
    session: SessionDep,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
) -> SaveResult:
    return changes.save(session, req, current_user)


@router.post("/duplicate", response_model=DuplicateDraft)
def duplicate_draft(req: DuplicateRequest, session: SessionDep) -> DuplicateDraft:
    """Read-only: builds an unsaved draft; saving goes through preview → save."""
    return duplicate.build(session, req)
