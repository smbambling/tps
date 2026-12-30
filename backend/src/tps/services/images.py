"""D-70: contents proposed from a base image's tag; D-71: the base images a Dockerfile names.
Read-only."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from tps.db.models import SoftwareProductRow
from tps.domain import builds, compose, dockerfile, image_contents, image_names
from tps.schemas.common import PackageType
from tps.schemas.images import (
    CatalogBuild,
    ComposeRead,
    ComposeRequest,
    DockerfileRead,
    DockerfileRequest,
    ImageContentsProposal,
    ImageContentsRequest,
)
from tps.services import inventory
from tps.services.inventory import catalog_products


def propose(session: Session, req: ImageContentsRequest) -> ImageContentsProposal:
    repository = req.repository or session.scalar(
        select(SoftwareProductRow.image_repository).where(
            SoftwareProductRow.product_id == req.product_id,
            SoftwareProductRow.package_type == PackageType.IMAGE,
        )
    )
    return image_contents.propose(repository, req.tag, catalog_products(session), req.contents)


def catalog_images(session: Session) -> list[dockerfile.CatalogImage]:
    """D-71: the catalog's container images with their full repositories."""
    out: list[dockerfile.CatalogImage] = []
    for pid, name, repo in session.execute(
        select(
            SoftwareProductRow.product_id,
            SoftwareProductRow.display_name,
            SoftwareProductRow.image_repository,
        )
        .where(SoftwareProductRow.package_type == PackageType.IMAGE)
        .order_by(SoftwareProductRow.product_id)
    ):
        if not repo:
            continue
        try:
            full = image_names.parse(repo).repository
        except image_names.InvalidImageName:
            continue
        out.append(dockerfile.CatalogImage(pid, name, full))
    return out


def read_dockerfile(session: Session, req: DockerfileRequest) -> DockerfileRead:
    return dockerfile.read(req.text, catalog_images(session), req.base_images)


def list_builds(session: Session) -> list[CatalogBuild]:
    """D-73: every saved image build with its full contents through the base chain."""
    return builds.views(inventory.list_records(session, "software_product"))


def read_compose(session: Session, req: ComposeRequest) -> ComposeRead:
    """D-74: a compose file's services against the catalog's images and the draft."""
    return compose.read(
        req.text, inventory.list_records(session, "software_product"), req.containers
    )
