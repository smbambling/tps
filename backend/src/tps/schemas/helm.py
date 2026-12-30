"""Helm exact-chart discovery and explicit adoption (SPEC §3, D-27)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from .common import StrictModel, VersionProvenance
from .inventory import SoftwareProductDraft

MAX_DOC_CHARS = 5_000_000
MAX_ARCHIVE_BYTES = 20 * 1024 * 1024  # D-25: same limit as a downloaded archive
MAX_ARCHIVE_CHARS = (MAX_ARCHIVE_BYTES + 2) // 3 * 4  # base64


class ChartImage(StrictModel):
    """A container image named by chart values or an imported manifest."""

    path: str  # values path (e.g. `controller.image`) or `Kind/name/container`
    repository: str
    tag: str | None = None
    digest: str | None = None
    provenance: VersionProvenance


class DiscoveredChart(StrictModel):
    """One chart in the archive: the root chart or a packaged subchart."""

    name: str
    alias: str | None = None
    path: str  # "" for the root chart, e.g. `charts/postgresql`
    version: str | None = None
    app_version: str | None = None
    condition: str | None = None
    enabled: bool = True
    source_links: list[str] = Field(default_factory=list)  # Chart.yaml sources and home
    images: list[ChartImage] = Field(default_factory=list)
    subcharts: list[DiscoveredChart] = Field(default_factory=list)


CandidateSource = Literal["chart", "subchart", "image", "manifest"]
CandidateStatus = Literal[
    "matched", "ambiguous", "unmatched", "manual-override", "build-not-in-catalog", "not-image"
]


class HelmCandidate(StrictModel):
    candidate_id: str
    source: CandidateSource
    path: str
    name: str
    discovered_version: str | None  # what the chart says, even when ambiguous
    version: str | None  # what adopting records; None (Unknown) when ambiguous
    provenance: VersionProvenance
    product_ids: list[str] = Field(default_factory=list)  # catalog matches
    status: CandidateStatus
    note: str | None = None
    # D-76: the build the chart runs for this image now (the service's own, else the
    # catalog version's default), matched by the image's name in the chart.
    existing_version: str | None = None
    repository: str | None = None  # the image repository, for image and manifest candidates
    # M56 (D-73): the candidate names a catalog image product; adopting records its build
    # (the tag). False: the tag is not a build in the catalog yet (listed apart).
    build_in_catalog: bool | None = None


class HelmDiscoverRequest(StrictModel):
    draft: dict[str, Any]  # the editor's ServiceDraft (may be unsaved)
    profile_id: str  # the software set that holds the chart (D-42)
    chart_installation_id: str
    values_yaml: str | None = Field(default=None, max_length=MAX_DOC_CHARS)
    manifest_yaml: str | None = Field(default=None, max_length=MAX_DOC_CHARS)
    # D-44 point 5: an uploaded chart archive (`helm pull` output), read instead of
    # downloading; parsed in memory and discarded.
    archive_base64: str | None = Field(default=None, max_length=MAX_ARCHIVE_CHARS)
    archive_name: str | None = Field(default=None, max_length=300)
    # D-44 point 9: bypass the kept read and read the archive again.
    read_again: bool = False


class ChartTarget(StrictModel):
    """One chart installation in the editor's draft."""

    draft: dict[str, Any]
    profile_id: str
    chart_installation_id: str


ChartReadOrigin = Literal["download", "upload"]


class ChartRead(StrictModel):
    """Where Discover's result came from (D-44 point 9)."""

    origin: ChartReadOrigin
    source: str  # archive URL or uploaded file name
    read_at: datetime
    digest: str
    kept: bool  # the kept copy was used; no archive was read this time
    note: str | None = None  # e.g. why the kept copy was used without checking the index


SuggestedSource = Literal["endoflife", "chart-links", "image-path", "none"]


class CatalogSuggestion(StrictModel):
    """A catalog product suggested for candidates that match no product (D-32). Nothing is
    created until the user confirms it through preview → save."""

    suggestion_id: str
    candidate_ids: list[str]
    found: str  # what Discover found, e.g. quay.io/prometheus/prometheus
    draft: SoftwareProductDraft
    source: SuggestedSource
    source_note: str
    declared: bool | None  # Artifact Hub declares this image; None when it doesn't list the chart
    selected: bool  # the default tick
    selection_note: str | None = None  # why it starts unticked
    similar_product_ids: list[str] = Field(default_factory=list)
    similar_note: str | None = None  # e.g. "Did you mean Prometheus Operator?"
    # D-34: an Anitya project on a clear repository match, offered unticked.
    anitya_source: str | None = None
    anitya_note: str | None = None


class ArtifactHubChart(StrictModel):
    """What Artifact Hub declares for one chart version (D-33). Never an installed version."""

    key: str  # repository/chart
    version: str
    page_url: str
    deprecated: bool = False
    images: list[str] = Field(default_factory=list)  # e.g. quay.io/prometheus/prometheus:v3.1
    source_links: list[str] = Field(default_factory=list)


class HelmDiscovery(StrictModel):
    chart_installation_id: str
    chart_name: str
    chart_version: str
    app_version: str | None
    archive_url: str
    chart_context: str
    candidates: list[HelmCandidate]
    warnings: list[str] = Field(default_factory=list)
    artifacthub: ArtifactHubChart | None = None
    artifacthub_note: str | None = None  # why there is no Artifact Hub data
    suggestions: list[CatalogSuggestion] = Field(default_factory=list)
    read: ChartRead | None = None


class AdoptSelection(StrictModel):
    candidate: HelmCandidate
    product_id: str
    version_override: str | None = None  # a typed version makes it a manual override
    # D-44 point 5: replace a version entered by hand with the discovered one.
    use_discovered: bool = False


class HelmAdoptRequest(StrictModel):
    draft: dict[str, Any]
    profile_id: str  # the software set that holds the chart (D-42)
    chart_installation_id: str
    selections: list[AdoptSelection] = Field(default_factory=list)


class HelmAdoptResult(StrictModel):
    """Unsaved drafts (D-76): the service's (its chart's own builds) and, when the chart's
    catalog version gains or changes images, the chart product's. Each is saved through its
    own preview → save; the product's with `product_base_revision`."""

    draft: dict[str, Any]
    review_paths: list[str] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)  # e.g. manual overrides kept
    product: dict[str, Any] | None = None
    product_base_revision: int | None = None
    product_review_paths: list[str] = Field(default_factory=list)


# --- A catalog chart version's images, suggested from the chart (D-76, M62) ---

SuggestedImageSource = Literal["chart", "artifacthub"]
SuggestedImageStatus = Literal[
    "ready", "recorded", "build-not-in-catalog", "no-image", "ambiguous", "no-tag"
]


class ChartVersionImagesRequest(StrictModel):
    """A chart product's draft (may be unsaved) and one of its versions."""

    product: dict[str, Any]
    version: str = Field(min_length=1, max_length=100)
    # D-44 point 9: bypass the kept read and read the archive again.
    read_again: bool = False


class SuggestedChartImage(StrictModel):
    """An image the chart (or Artifact Hub) names for one version, matched to a catalog
    image build. Only `ready` rows can be ticked; nothing is recorded until the user saves."""

    suggestion_id: str
    name: str  # the image's key in the chart (`prometheus`)
    source: SuggestedImageSource
    path: str | None  # the values path in the chart archive; None for Artifact Hub
    repository: str
    tag: str | None
    subchart: str | None
    provenance: VersionProvenance
    product_id: str | None  # the catalog image it matches, when exactly one
    status: SuggestedImageStatus
    selected: bool
    note: str | None = None


class ChartVersionImages(StrictModel):
    version: str
    read: ChartRead | None
    read_note: str | None = None  # why the chart archive was not read
    artifacthub_url: str | None = None
    artifacthub_note: str | None = None
    suggestions: list[SuggestedChartImage] = Field(default_factory=list)
