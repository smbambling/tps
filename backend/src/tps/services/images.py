"""D-70: contents proposed from a base image's tag. Read-only."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from tps.db.models import SoftwareProductRow
from tps.domain import image_contents
from tps.schemas.common import PackageType
from tps.schemas.images import ImageContentsProposal, ImageContentsRequest
from tps.services.inventory import catalog_products


def propose(session: Session, req: ImageContentsRequest) -> ImageContentsProposal:
    repository = session.scalar(
        select(SoftwareProductRow.image_repository).where(
            SoftwareProductRow.product_id == req.product_id,
            SoftwareProductRow.package_type == PackageType.IMAGE,
        )
    )
    return image_contents.propose(repository, req.tag, catalog_products(session), req.contents)
