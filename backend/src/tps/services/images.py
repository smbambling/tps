"""D-70: contents proposed from a base image's tag; D-71: the base images a Dockerfile names.
Read-only."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from tps.db.models import EvidenceRecordRow, SoftwareProductRow
from tps.domain import builds, compose, dockerfile, image_config, image_contents, image_names
from tps.schemas.common import PackageType
from tps.schemas.evidence import ImageConfigEvidence, ImageTagsEvidence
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
    saved = session.execute(
        select(SoftwareProductRow.image_repository, SoftwareProductRow.version_variables).where(
            SoftwareProductRow.product_id == req.product_id,
            SoftwareProductRow.package_type == PackageType.IMAGE,
        )
    ).first()
    repository = req.repository or (saved[0] if saved else None)
    catalog = catalog_products(session)
    out = image_contents.propose(repository, req.tag, catalog, req.contents)
    # D-84: what the tag's build steps state (read on Refresh evidence) and a tag to pin.
    tag = req.tag.strip()
    stored = {
        r.kind: r.payload
        for r in session.scalars(
            select(EvidenceRecordRow).where(
                EvidenceRecordRow.product_id == req.product_id,
                EvidenceRecordRow.kind.in_(("tags", "config")),
            )
        )
        if r.kind == "tags" or r.payload.get("tag") == tag
    }
    reading = ImageConfigEvidence.model_validate(stored["config"]) if "config" in stored else None
    tags = ImageTagsEvidence.model_validate(stored["tags"]) if "tags" in stored else None
    named = (
        req.version_variables if req.version_variables is not None else (saved[1] if saved else {})
    )
    distro, note, hover = image_config.editor_distro(
        tag, tags, reading, req.digest, req.contents, catalog
    )
    return out.model_copy(
        update={
            "distro": distro,
            "distro_note": note,
            "distro_note_hover": hover,
            "read_from_image": image_config.editor_proposals(
                tag,
                reading,
                req.contents,
                {c.product_id: (c.display_name, c.sources) for c in catalog},
                named,
            ),
            "pin": image_config.pin_suggestion(
                tag, [c.recorded_version for c in req.contents], tags
            ),
        }
    )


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
