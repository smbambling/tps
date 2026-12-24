from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from tps.db.session import get_session
from tps.schemas.helm import HelmAdoptRequest, HelmAdoptResult, HelmDiscoverRequest, HelmDiscovery
from tps.services import helm

router = APIRouter(prefix="/helm", tags=["helm"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/discover", response_model=HelmDiscovery)
def discover(req: HelmDiscoverRequest, session: SessionDep) -> HelmDiscovery:
    """Read-only: the exact chart archive plus optional imported documents → candidates."""
    return helm.discover(session, req)


@router.post("/adopt", response_model=HelmAdoptResult)
def adopt(req: HelmAdoptRequest, session: SessionDep) -> HelmAdoptResult:
    """Read-only: returns an unsaved draft; saving goes through preview → save."""
    return helm.adopt(session, req)
