"""D-70: contents proposed from a known base image's tag."""

from datetime import date
from typing import Literal

from pydantic import Field

from tps.schemas.common import BaseImageRole, ImageSource, StrictModel


class ContentInside(StrictModel):
    """One content already recorded inside the base image (from the unsaved draft)."""

    installation_id: str
    product_id: str
    recorded_version: str | None = None
    is_os_layer: bool = False


class ImageContentsRequest(StrictModel):
    product_id: str  # the container image catalog product
    tag: str
    contents: list[ContentInside] = Field(default_factory=list[ContentInside])


ProposalState = Literal["new", "inside", "differs", "not_in_catalog"]


class ContentProposal(StrictModel):
    name: str  # "Debian"
    version: str  # "13"
    distro: bool
    reason: str  # "trixie is Debian 13"
    product_id: str | None  # the matched catalog software product
    product_name: str | None
    # new: tick to add; inside: already recorded; differs: recorded with another version
    # (ticking sets this one); not_in_catalog: add the product on the Catalog page first.
    state: ProposalState
    existing_installation_id: str | None = None
    existing_version: str | None = None
    lifecycle_source: str  # the endoflife.date source a new catalog product would use


class ImageContentsProposal(StrictModel):
    repository: str | None
    tag: str
    known: bool  # a repository whose tags TPS reads; unknown ones propose nothing
    proposals: list[ContentProposal] = Field(default_factory=list[ContentProposal])
    notes: list[str] = Field(default_factory=list[str])


class DraftBaseImage(StrictModel):
    """D-71: one base image already in the unsaved draft."""

    installation_id: str
    product_id: str
    tag: str = ""
    role: BaseImageRole = BaseImageRole.FINAL
    stage_name: str | None = None


class DockerfileRequest(StrictModel):
    text: str = Field(max_length=262144)  # 256 KB
    base_images: list[DraftBaseImage] = Field(default_factory=list[DraftBaseImage])


DockerfileKind = Literal["image", "scratch", "stage", "unresolved"]
# new: tick to add; inside: already in the draft; differs: in the draft with another image,
# tag or role (ticking updates it); not_in_catalog: add the image on the Catalog page first;
# no_image: scratch, an earlier stage or a line TPS can't read.
DockerfileState = Literal["new", "inside", "differs", "not_in_catalog", "no_image"]


class DockerfileReference(StrictModel):
    line: int
    written: str  # the FROM instruction as written
    stage_index: int
    stage_name: str | None
    kind: DockerfileKind
    reference: str | None  # `python:3.12.16-slim-bookworm` after ARG defaults
    repository: str | None  # `docker.io/library/python`
    pull_name: str | None  # `python`, for the Catalog link
    tag: str | None
    digest: str | None
    registry: str | None  # a mirror the reference goes through (`harbor.example.com/library`)
    role: BaseImageRole | None
    product_id: str | None
    product_name: str | None
    state: DockerfileState
    existing_installation_id: str | None = None
    existing_tag: str | None = None
    note: str | None = None


class DockerfileRead(StrictModel):
    references: list[DockerfileReference] = Field(default_factory=list[DockerfileReference])
    notes: list[str] = Field(default_factory=list[str])


# --- D-73: the catalog's image builds ---


class BuildContentView(StrictModel):
    """One product inside a build: from its base chain or added by the build itself."""

    product_id: str
    product_name: str
    version: str | None
    distro: bool
    origin: Literal["base", "added"]
    from_build: str  # `python:3.12.16-slim`, the build in the chain that records it


class CatalogBuild(StrictModel):
    """A saved build with its full contents through the base chain (read-only)."""

    product_id: str
    image_name: str  # `python`
    source: ImageSource
    tag: str
    reference: str  # `python:3.12.16-slim`
    build_date: date | None = None
    contents: list[BuildContentView] = Field(default_factory=list[BuildContentView])
    # The base chain could not be followed: a base the catalog lacks, or a loop.
    chain_problem: str | None = None
