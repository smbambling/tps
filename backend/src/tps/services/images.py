"""D-70: contents proposed from a base image's tag; D-71: the base images a Dockerfile names;
D-86: Read from image, one tag read now. Read-only."""

import asyncio
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from tps.db.models import EvidenceRecordRow, SoftwareProductRow
from tps.domain import builds, compose, dockerfile, image_config, image_contents, image_names
from tps.providers import registry
from tps.providers.base import ProviderError, RateLimited
from tps.schemas.common import EvidenceProvider, PackageType, label
from tps.schemas.evidence import ImageConfigEvidence, ImageTagsEvidence
from tps.schemas.images import (
    CatalogBuild,
    ComposeRead,
    ComposeRequest,
    DockerfileRead,
    DockerfileRequest,
    ImageContentsProposal,
    ImageContentsRequest,
    ImageRead,
)
from tps.schemas.inventory import SoftwareProductDraft
from tps.services import evidence, inventory
from tps.services.inventory import catalog_products


def _saved(session: Session, product_id: str) -> tuple[str | None, dict[str, str]] | None:
    row = session.execute(
        select(SoftwareProductRow.image_repository, SoftwareProductRow.version_variables).where(
            SoftwareProductRow.product_id == product_id,
            SoftwareProductRow.package_type == PackageType.IMAGE,
        )
    ).first()
    return (row[0], dict(row[1] or {})) if row else None


def propose(
    session: Session,
    req: ImageContentsRequest,
    reading: ImageConfigEvidence | None = None,
    read: ImageRead | None = None,
) -> ImageContentsProposal:
    """D-70's tag suggestions, D-84's build-step versions (the stored reading, or D-86's
    `reading` just read), D-85's distro and the tag to pin."""
    saved = _saved(session, req.product_id)
    repository = _repository(req.repository) or (saved[0] if saved else None)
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
    if read is None and "config" in stored:
        reading = ImageConfigEvidence.model_validate(stored["config"])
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
            "image_read": read,
        }
    )


_UNTIL = re.compile(r"until (\d\d:\d\d UTC)")


def _repository(text: str | None) -> str | None:
    """The draft's Image field as the preview stores it (`internetsystemsconsortium/bind9`
    → `docker.io/internetsystemsconsortium/bind9`), so an unsaved product reads its real
    registry; text that is no image name is kept for the caller's message."""
    if not text or not text.strip():
        return None
    try:
        return image_names.parse(text).repository
    except image_names.InvalidImageName:
        return text.strip()


def read_from_image(session: Session, req: ImageContentsRequest) -> ImageContentsProposal:
    """D-86: read one external build's tag now (the repository from the draft, saved
    product or not): its current digest, then its build steps; the same suggestions as the
    stored reading's. Read-only: nothing is stored, and a failure is a message."""
    saved = _saved(session, req.product_id)
    repository = _repository(req.repository) or (saved[0] if saved else None)
    tag = req.tag.strip()
    now = datetime.now(UTC)
    draft = SoftwareProductDraft(
        product_id=req.product_id,
        display_name=req.product_id,
        purpose="",
        package_type=PackageType.IMAGE,
        image_repository=repository,
    )
    ref = registry.image_tags_ref(draft)
    if ref is None or not tag:
        what = "the image names no repository" if ref is None else "the build has no tag"
        return propose(session, req, None, ImageRead(message=f"Nothing to read: {what}."))
    hub = ref.provider != EvidenceProvider.REGISTRY
    provider = label(ref.provider) if hub else (ref.key or "").split("/")[0]

    async def fetch() -> tuple[str | None, ImageConfigEvidence | None]:
        async with evidence.make_client() as client:
            return await registry.read_image_now(evidence.make_http(client), draft, ref, tag, now)

    try:
        digest, reading = asyncio.run(fetch())
    except RateLimited as exc:
        m = _UNTIL.search(str(exc))
        after = m[1] if m else "a minute"
        message = f"{provider} refused the read: try again after {after}."
        return propose(session, req, None, ImageRead(provider_name=provider, message=message))
    except ProviderError as exc:
        message = f"{provider} could not be read: {exc}."
        return propose(session, req, None, ImageRead(provider_name=provider, message=message))
    if digest is None:
        message = f"{provider} lists no tag {tag} for this image."
        return propose(session, req, None, ImageRead(provider_name=provider, message=message))
    if reading is None:
        message = f"{provider} lists {tag}, but its build steps could not be read."
        read = ImageRead(digest=digest, provider_name=provider, read_at=now, message=message)
        return propose(session, req, None, read)
    read = ImageRead(digest=digest, provider_name=provider, read_at=now)
    return propose(session, req, reading, read)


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
