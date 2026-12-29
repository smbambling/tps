"""D-70: contents proposed from a known base image's tag."""

from typing import Literal

from pydantic import Field

from tps.schemas.common import StrictModel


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
