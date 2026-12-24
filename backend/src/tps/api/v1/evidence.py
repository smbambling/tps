from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.domain import sources
from tps.schemas.evidence import ProviderOption, RefreshRun
from tps.services import evidence

router = APIRouter(prefix="/evidence", tags=["evidence"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/refresh", response_model=RefreshRun)
def refresh(
    session: SessionDep, current_user: Annotated[CurrentUser, Depends(get_current_user)]
) -> RefreshRun:
    """Manual only (O-2): fetch every configured source, then rebuild the snapshot."""
    return evidence.refresh(session, current_user)


@router.get("/status", response_model=RefreshRun | None)
def status(session: SessionDep) -> RefreshRun | None:
    return evidence.last_run(session)


@router.get("/providers", response_model=list[ProviderOption])
def providers() -> list[ProviderOption]:
    return sources.provider_options()
