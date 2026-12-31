from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from tps.db.session import get_session
from tps.schemas.images import (
    CatalogBuild,
    DockerfileRead,
    DockerfileRequest,
    ImageContentsProposal,
    ImageContentsRequest,
)
from tps.services import images

router = APIRouter(prefix="/images", tags=["images"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/contents", response_model=ImageContentsProposal)
def contents(req: ImageContentsRequest, session: SessionDep) -> ImageContentsProposal:
    """Read-only (D-70): what a known base image's tag says is inside it, each a
    suggestion the user ticks; unknown repositories propose nothing."""
    return images.propose(session, req)


@router.post("/read", response_model=ImageContentsProposal)
def read_from_image(req: ImageContentsRequest, session: SessionDep) -> ImageContentsProposal:
    """Read-only (D-86): read one external build's tag now (its current digest, then its
    build steps) and return the same suggestions to tick. Nothing is stored; a rate limit
    or failure comes back as `image_read.message`."""
    return images.read_from_image(session, req)


@router.post("/dockerfile", response_model=DockerfileRead)
def read_dockerfile(req: DockerfileRequest, session: SessionDep) -> DockerfileRead:
    """Read-only (D-71): each FROM line of a pasted or uploaded Dockerfile as a base image
    reference to tick. Nothing is built or pulled, and the text is not kept."""
    return images.read_dockerfile(session, req)


@router.get("/builds", response_model=list[CatalogBuild])
def list_builds(session: SessionDep) -> list[CatalogBuild]:
    """Read-only (D-73): every catalog build with its contents, from the base or added."""
    return images.list_builds(session)
