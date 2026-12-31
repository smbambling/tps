"""D-70: contents proposed from a known base image's tag."""

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from tps.schemas.common import BaseImageRole, ImageSource, StrictModel
from tps.schemas.evidence import DistroSource
from tps.schemas.inventory import BuildRef, SetContainer


class ContentInside(StrictModel):
    """One content already recorded inside the base image (from the unsaved draft)."""

    installation_id: str
    product_id: str
    recorded_version: str | None = None
    is_os_layer: bool = False


class ImageContentsRequest(StrictModel):
    product_id: str  # the container image catalog product
    # The editor's draft repository, so a new or edited image is read before it is saved;
    # omitted, the saved product's repository is used.
    repository: str | None = None
    tag: str
    contents: list[ContentInside] = Field(default_factory=list[ContentInside])
    # D-84: the draft's build-step variable per content; omitted, the saved product's.
    version_variables: dict[str, str] | None = None
    # D-85: the draft build's recorded digest (a distro reading of another digest is a note).
    digest: str | None = None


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


class ConfigProposal(StrictModel):
    """D-84: a content's version as the tag's build steps state it (`ARG
    BIND9_VERSION=9.18.50`), read on Refresh evidence; ticking sets it (provenance
    `image-config`). `inside`: the recorded version already says it. D-86: `new`, a catalog
    product not yet inside the build, which ticking adds; `not_in_catalog`, a variable that
    matches no catalog product (no `product_id`; `product_name` is the variable's `<NAME>`,
    `bind9`), never ticked: the editor links to add it in the Catalog."""

    product_id: str | None
    product_name: str
    version: str
    variable: str  # `BIND9_VERSION`
    instruction: Literal["ARG", "ENV"]
    reason: str  # "BIND9_VERSION in 9.18's build steps, read 2026-12-31"
    state: Literal["differs", "inside", "new", "not_in_catalog"]
    existing_installation_id: str | None = None
    existing_version: str | None = None
    newer: bool = False  # newer than the recorded version


class DistroProposal(ContentProposal):
    """D-85: the distro the tag ships, read from Docker's official-images list or the
    image's build steps, to tick (provenance `image-config`) when no distro is marked."""

    source: DistroSource
    hover: str  # "Debian 13 from Docker's official-images list (3.12-slim-trixie, …)"


class PinSuggestion(StrictModel):
    """D-84: a more precise tag in the tag's line (`3.12.16-slim` for `3.12-slim`)."""

    tag: str
    reason: str


class ImageRead(StrictModel):
    """D-86: one tag read now from its registry (Read from image), stored nowhere. `digest`:
    the tag's current digest (None when the read failed or the tag is gone); `message`: a
    rate limit or failure, shown in place."""

    digest: str | None = None
    provider_name: str | None = None
    read_at: datetime | None = None
    message: str | None = None


class ImageContentsProposal(StrictModel):
    repository: str | None
    tag: str
    known: bool  # a repository whose tags TPS reads; unknown ones propose nothing
    proposals: list[ContentProposal] = Field(default_factory=list[ContentProposal])
    notes: list[str] = Field(default_factory=list[str])
    # D-84: what the tag's build steps state of its contents, and a tag to pin instead.
    read_from_image: list[ConfigProposal] = Field(default_factory=list[ConfigProposal])
    pin: PinSuggestion | None = None
    # D-85: the distro to tick, or the note when a marked distro differs (or the reading
    # describes another digest than the build's), with its source for the hover.
    distro: DistroProposal | None = None
    distro_note: str | None = None
    distro_note_hover: str | None = None
    # D-86: Read from image's result (None for the stored reading's suggestions).
    image_read: ImageRead | None = None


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
    # D-86: the copy's digest when the image records this tag more than once (a reference
    # names it to pick this copy), else None.
    digest: str | None = None
    label: str = ""  # `9.18 @ sha256:aaa1bbb2ccc3…` for a copy, else the tag
    reference: str  # `python:3.12.16-slim`
    build_date: date | None = None
    contents: list[BuildContentView] = Field(default_factory=list[BuildContentView])
    # The base chain could not be followed: a base the catalog lacks, or a loop.
    chain_problem: str | None = None


# --- D-74: a compose file's services as containers (M60) ---


class ComposeRequest(StrictModel):
    text: str = Field(max_length=262144)  # 256 KB
    containers: list[SetContainer] = Field(default_factory=list[SetContainer])  # the draft's


# new: tick to add; inside: the draft's container runs this build; differs: the draft's
# container of that name runs another build (ticking updates it); not_in_catalog: add the
# image on the Catalog page first; tag_not_build: add the tag on the image's Builds tab first;
# built_here: `build` with no `image`, pick a custom build; unread: no image TPS can read.
ComposeState = Literal[
    "new", "inside", "differs", "not_in_catalog", "tag_not_build", "built_here", "unread"
]


class ComposeService(StrictModel):
    name: str  # the services key, the container's name
    written: str | None  # `image` as written in the file
    image: str | None  # after `${VAR}` defaults
    repository: str | None  # `docker.io/library/postgres`
    pull_name: str | None  # `postgres`, for the Catalog link
    tag: str | None
    digest: str | None
    registry: str | None  # a mirror the image goes through
    product_id: str | None
    product_name: str | None
    state: ComposeState
    existing: BuildRef | None = None  # the draft's container of this name
    note: str | None = None


class ComposeRead(StrictModel):
    services: list[ComposeService] = Field(default_factory=list[ComposeService])
    notes: list[str] = Field(default_factory=list[str])
