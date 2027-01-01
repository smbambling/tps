from datetime import date, datetime
from typing import Literal

from pydantic import Field

from .common import ImageSource, JiraWorkType, LifecycleStatus, StrictModel
from .inventory import SoftwareProductDraft


class LifecycleEvidence(StrictModel):
    """One version line's lifecycle dates. The phase is derived on the assessment date
    (`domain/lifecycle.py`); `phase` is set only when a source states it without dates."""

    product_id: str
    version_line: str
    released_on: date | None = None
    maintenance_from: date | None = None  # endoflife eoas / RGS EOM
    support_end_date: date | None = None  # endoflife eol / RGS EOL
    extended_end_date: date | None = None  # endoflife eoes (counts only if purchased)
    phase: LifecycleStatus | None = None
    is_supported: bool | None = None
    provider_name: str  # display label, e.g. "endoflife.date"
    is_fallback: bool = False  # Kubernetes-upstream fallback (K3s/RKE2 only)
    source_url: str | None = None
    retrieved_at: datetime
    # Provenance for the hover when the evidence is derived (D-44 newest-line policy).
    note: str | None = None


class ReleaseEvidence(StrictModel):
    """One upstream release. Currency is compared in `domain/currency.py`."""

    product_id: str
    version: str
    released_on: date | None = None
    prerelease: bool = False
    provider_name: str
    source_url: str | None = None
    retrieved_at: datetime
    # Artifact Hub: the publisher marks the whole chart deprecated (a fact, D-33).
    chart_deprecated: bool = False


class ImageTag(StrictModel):
    """One tag a registry lists for an image repository (D-72): its push date and the
    digest it points to now. Which tag is newer is decided in `domain/`."""

    name: str
    pushed_on: date | None = None
    digest: str | None = None


class OfficialEntry(StrictModel):
    """D-85: one entry of the Docker official-images list: its `Tags` and `SharedTags`
    together, and the architectures it builds (`windows-amd64` marks a Windows entry)."""

    tags: list[str] = Field(default_factory=list[str])
    architectures: list[str] = Field(default_factory=list[str])


class ImageTagsEvidence(StrictModel):
    """D-72: the tags last fetched for an image product, for each tag line in use (kept when
    a later refresh fails). The installed tags are among them, with their current digests."""

    product_id: str
    provider_name: str  # "Docker Hub", "Quay", or the host (`ghcr.io`) for the registry API
    tags: list[ImageTag] = Field(default_factory=list[ImageTag])
    # The name filters queried (`domain/image_tags.query_filter`): a tag line not among
    # them was not fetched, so its tags are not checked rather than "no newer tag".
    filters: list[str] = Field(default_factory=list[str])
    # M51b: why the tags can't be compared though the registry answered ("needs a login",
    # more tags than TPS lists): the image's tags are not checked.
    not_checked: str | None = None
    # M51b: the tags the Docker official-images list still builds (None: not an official
    # image, or the list couldn't be read). An installed tag missing is "No longer rebuilt".
    official_tags: list[str] | None = None
    # D-85: the same list's entries, each with its tags together (a build's full tag, so
    # its distro). None: stored before M73, or not an official image.
    official_entries: list[OfficialEntry] | None = None
    source_url: str | None = None
    retrieved_at: datetime


class ImageConfigVariable(StrictModel):
    """D-84: one `ARG` or `ENV` named `<NAME>_VERSION` in an image's build steps."""

    name: str  # `BIND9_VERSION`
    value: str  # `9.18.50`
    instruction: Literal["ARG", "ENV"]


DistroSource = Literal["official_images", "build_steps"]


class ImageDistro(StrictModel):
    """D-85: the distro an image tag ships, as a source states it."""

    name: str  # "Debian", "Alpine Linux", "Ubuntu"
    version: str  # "13", "3.24", "24.04"
    slug: str  # the endoflife.date product: `debian`, `alpine-linux`, `ubuntu`
    source: DistroSource
    detail: str  # what was read: `3.12-slim-trixie`, `alpine-minirootfs-3.24.1`


class ImageConfigEvidence(StrictModel):
    """D-84: what an image tag's build steps say it ships, read from its config (amd64),
    once per digest. Kept when a later reading fails."""

    product_id: str
    tag: str
    digest: str  # the tag's digest the reading was taken from (as the tags evidence lists it)
    platform: str | None = None  # `linux/amd64`
    variables: list[ImageConfigVariable] = Field(default_factory=list[ImageConfigVariable])
    # D-85: the distro the build steps name. `distro_checked` False: stored before M73, so
    # not yet read for the distro; True with no distro: nothing readable at this digest.
    distro: ImageDistro | None = None
    distro_checked: bool = False
    provider_name: str  # "Docker Hub" or the registry host
    source_url: str | None = None
    retrieved_at: datetime


class ChartImagesEvidence(StrictModel):
    """Images Artifact Hub declares for a chart product's newest stable chart version (D-34).
    Chart-owned components compare with these, not with their upstream releases."""

    product_id: str  # the chart product
    chart_version: str
    images: list[str] = Field(default_factory=list)
    provider_name: str
    source_url: str | None = None
    retrieved_at: datetime


class SourceResult(StrictModel):
    """Outcome of one catalog source during a refresh. A failure keeps prior evidence.
    Kind `chart` is the newest chart version's declared images (D-34); `tags` an image
    product's registry tags (D-72); `config` what its overwritten tags ship (D-84)."""

    source: str  # the source reference, e.g. "endoflife:rhel"
    kind: Literal["lifecycle", "release", "chart", "tags", "config"]
    product_ids: list[str]
    ok: bool
    item_count: int = Field(ge=0, default=0)
    message: str | None = None
    advisory: str | None = None  # e.g. endoflife.date also lists this product
    note: str | None = None  # how it was read, e.g. the GitHub releases feed (D-33)
    # D-85: the tags whose distro was not read this time (the budget, a rate limit), and
    # why; never a failure: they are read at a later refresh.
    distro_not_checked: list[str] = Field(default_factory=list[str])
    distro_not_checked_reason: str | None = None
    # M71: when this source was last read, set on a result kept from an earlier run when a
    # refresh of selected products left its products out; None means the run's own time.
    refreshed_at: datetime | None = None


class RefreshRequest(StrictModel):
    """M71: refresh only these catalog products; leave it out to refresh the whole catalog."""

    product_ids: list[str] | None = Field(default=None, min_length=1)


class RefreshRun(StrictModel):
    run_id: str
    started_at: datetime
    finished_at: datetime
    created_by: str
    # M71: the products this run refreshed; None when it refreshed the whole catalog.
    product_ids: list[str] | None = None
    results: list[SourceResult] = Field(default_factory=list)
    failed_count: int = Field(ge=0, default=0)
    advisory_count: int = Field(ge=0, default=0)


class JiraTicket(StrictModel):
    """One Jira issue, stored individually and upserted by key (D-10)."""

    key: str
    issue_type: str | None = None
    status: str | None = None
    resolved_at: datetime | None = None
    components: list[str] = Field(default_factory=list)
    assignee: str | None = None
    implementors: list[str] = Field(default_factory=list)
    work_type: JiraWorkType | None = None
    drivers: list[str] = Field(default_factory=list)


class JiraWorkSummary(StrictModel):
    """Facts only (D-14): counts and participants, never staffing or effort."""

    boundary_type: Literal["service", "instance", "platform"]
    boundary_id: str
    ticket_count: int = Field(ge=0)
    feature_count: int = Field(ge=0)
    maintenance_count: int = Field(ge=0)
    unplanned_count: int = Field(ge=0)
    unspecified_count: int = Field(ge=0)
    shared_ticket_count: int = Field(ge=0, default=0)
    participants: list[str] = Field(default_factory=list)
    driver_counts: dict[str, int] = Field(default_factory=dict)

    @property
    def participant_count(self) -> int:
        return len(self.participants)


class ProviderOption(StrictModel):
    """A selectable evidence provider for the catalog editor (from `domain/sources.SPECS`)."""

    provider: str
    label: str
    kinds: list[Literal["lifecycle", "release"]]
    takes_key: bool
    key_hint: str
    description: str = ""
    key_label: str = ""
    # D-35: which package types it serves, and which product fields it fills by itself.
    package_types: list[str] = Field(default_factory=list)
    fills: list[str] = Field(default_factory=list)
    # A source whose releases also come with its support dates ("Same as support dates").
    also_release: bool = False


class EndoflifeMatch(StrictModel):
    name: str
    label: str


class CheckedLine(StrictModel):
    version_line: str
    support_end_date: date | None = None
    extended_end_date: date | None = None
    phase: LifecycleStatus | None = None


class SourceCheck(StrictModel):
    """What one source returns right now ("Check source"); nothing is stored."""

    ok: bool
    source: str
    kind: Literal["lifecycle", "release"]
    message: str | None = None
    line_count: int = 0
    lines: list[CheckedLine] = Field(default_factory=list)
    release_count: int = 0
    newest_releases: list[str] = Field(default_factory=list)
    # Product fields the source provides (D-35), e.g. Artifact Hub's chart repository.
    fills: dict[str, str] = Field(default_factory=dict)


class SourceCandidate(StrictModel):
    """One suggested source from Find sources (D-34); the user confirms it."""

    provider: str
    provider_label: str
    key: str | None = None
    lifecycle_source: str | None = None
    release_source: str | None = None
    title: str  # what it is, e.g. "irrd (PyPI)"
    read_from: str | None = None  # where the versions are read, e.g. "PyPI"
    homepage: str | None = None
    # The source's own page when `homepage` is the project's site (release-monitoring.org).
    source_url: str | None = None
    latest_version: str | None = None
    note: str | None = None  # why it ranks where it does
    fills: dict[str, str] = Field(default_factory=dict)


class FindSourcesRequest(StrictModel):
    draft: SoftwareProductDraft


class FindSourcesResult(StrictModel):
    candidates: list[SourceCandidate] = Field(default_factory=list)
    unavailable: list[str] = Field(default_factory=list)  # sources that couldn't be searched


class SourceCheckRequest(StrictModel):
    draft: SoftwareProductDraft
    kind: Literal["lifecycle", "release"]


class KeptEvidence(StrictModel):
    """D-92 §2: evidence a product kept from before the last refresh that covered it, because
    that source's read failed (its stored items are older than that read)."""

    product_id: str
    display_name: str
    package_type: str
    kind: Literal["lifecycle", "release", "chart", "tags", "config"]
    source: str = Field(description="The source reference, e.g. endoflife:rhel.")
    kept_from: datetime = Field(description="When the kept evidence was read (the oldest).")
    failed_at: datetime = Field(description="When the failed read was made.")
    message: str | None = Field(default=None, description="The provider's message.")


class CatalogEntry(StrictModel):
    """One catalog list row (domain/catalog.py)."""

    product_id: str
    display_name: str
    package_type: str
    lifecycle_source: str | None  # display text
    release_source: str | None
    usage_count: int
    revision: int = 0  # the product's revision, for removal from the list (409 when stale)
    refresh: Literal["ok", "failed", "advisory", "not_refreshed", "no_sources", "from_contents"]
    operating_system: bool = False  # D-67: the catalog's Operating system chip
    refresh_message: str | None = None
    kept_from: datetime | None = Field(
        default=None,
        description="D-92 §2: a failed source kept evidence read then (the oldest kept).",
    )
    chart_deprecated: bool = False  # Artifact Hub marks the chart deprecated (D-33)
    chart_page_url: str | None = None
    # D-87: each section's own columns. Images: where it comes from, its repository and
    # builds recorded (copies of a tag count each, D-86). Charts: where it comes from, the
    # repository and chart name (or the Artifact Hub package) and versions recorded.
    # None (and 0) for software.
    image_source: ImageSource | None = None
    image_repository: str | None = None
    build_count: int = 0
    chart_source: ImageSource | None = None
    chart_reference: str | None = None
    version_count: int = 0
