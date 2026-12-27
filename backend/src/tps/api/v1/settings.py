"""Settings edited outside the inventory pipeline: the Environments list (D-43)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.schemas.changesets import ChangePreview, SaveResult
from tps.schemas.environments import EnvironmentReplace, Environments, EnvironmentsChange
from tps.services import environments

router = APIRouter(prefix="/settings", tags=["settings"])
SessionDep = Annotated[Session, Depends(get_session)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]


@router.get("/environments", response_model=Environments)
def get_environments(session: SessionDep) -> Environments:
    return environments.get(session)


@router.post("/environments/preview", response_model=ChangePreview)
def preview_environments(change: EnvironmentsChange, session: SessionDep) -> ChangePreview:
    return environments.preview(session, change)


@router.post("/environments/save", response_model=SaveResult)
def save_environments(
    change: EnvironmentsChange, session: SessionDep, current_user: UserDep
) -> SaveResult:
    return environments.save(session, change, current_user)


@router.post("/environments/replace/preview", response_model=ChangePreview)
def preview_replace(req: EnvironmentReplace, session: SessionDep) -> ChangePreview:
    return environments.replace_preview(session, req)


@router.post("/environments/replace/save", response_model=SaveResult)
def save_replace(req: EnvironmentReplace, session: SessionDep, current_user: UserDep) -> SaveResult:
    return environments.replace_save(session, req, current_user)
