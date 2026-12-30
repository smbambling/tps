from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.schemas.helm import (
    ChartRead,
    ChartTarget,
    ChartVersionImages,
    ChartVersionImagesRequest,
    HelmAdoptRequest,
    HelmAdoptResult,
    HelmDiscoverRequest,
    HelmDiscovery,
)
from tps.services import helm

router = APIRouter(prefix="/helm", tags=["helm"])
SessionDep = Annotated[Session, Depends(get_session)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]


@router.post("/discover", response_model=HelmDiscovery)
def discover(req: HelmDiscoverRequest, session: SessionDep, user: UserDep) -> HelmDiscovery:
    """The exact chart (kept read, upload or download) plus optional imported documents →
    candidates. Writes only the kept chart read (D-44 point 9)."""
    return helm.discover(session, req, user)


@router.post("/kept-read", response_model=ChartRead | None)
def kept_read(req: ChartTarget, session: SessionDep) -> ChartRead | None:
    """Read-only: whether Discover has read this chart version before."""
    return helm.kept_read(session, req)


@router.post("/adopt", response_model=HelmAdoptResult)
def adopt(req: HelmAdoptRequest, session: SessionDep) -> HelmAdoptResult:
    """Read-only: returns an unsaved draft; saving goes through preview → save."""
    return helm.adopt(session, req)


@router.post("/version-images", response_model=ChartVersionImages)
def version_images(
    req: ChartVersionImagesRequest, session: SessionDep, user: UserDep
) -> ChartVersionImages:
    """D-76 (M62): an external chart version's images, suggested for its catalog record.
    Writes only the kept chart read (D-44 point 9); the catalog saves through preview → save."""
    return helm.version_images(session, req, user)
