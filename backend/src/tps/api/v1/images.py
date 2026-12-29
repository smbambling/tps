from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from tps.db.session import get_session
from tps.schemas.images import ImageContentsProposal, ImageContentsRequest
from tps.services import images

router = APIRouter(prefix="/images", tags=["images"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/contents", response_model=ImageContentsProposal)
def contents(req: ImageContentsRequest, session: SessionDep) -> ImageContentsProposal:
    """Read-only (D-70): what a known base image's tag says is inside it, each a
    suggestion the user ticks; unknown repositories propose nothing."""
    return images.propose(session, req)
