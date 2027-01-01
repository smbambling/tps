"""Stored report snapshot: inventory evaluated against evidence on one assessment date."""

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from .common import (
    CurrencyBand,
    CustomerFacing,
    ImageSource,
    ImageUpdate,
    JiraWorkType,
    LifecycleStatus,
    LineDecisionStep,
    ReleaseLineTier,
    StrictModel,
    SupportEndRule,
    SupportEndsBand,
    WorkFilter,
)
from .evidence import JiraWorkSummary
from .inventory import OperationalAssessment

# (lifecycle urgency, OS layer first, earliest support end, has update first, name)
SortKey = tuple[int, int, date, int, str]

# "base_image": a build use on the Software page and product page only (D-66 note),
# built from `EvaluatedBaseImage`; never stored in `installations`, never counted.
InstallationKind = Literal["software", "runtime_dependency", "chart", "base_image"]


class ReleaseLineActivity(StrictModel):
    """How active the installed release line still is, when no lifecycle evidence exists
    (D-36). A fact: it never changes Lifecycle, Support ends, currency or findings."""

    line: str  # e.g. "4.2"
    last_release: str  # newest dated stable release in the line
    last_release_on: date
    months_since: int  # full calendar months to the assessment date
    newest_line: str | None = None  # a newer stable line, e.g. "4.5"
    newest_release: str | None = None
    newest_release_on: date | None = None
    tier: ReleaseLineTier | None = None
    chip: str | None = None  # "4.2 line: no release in 9 months", set with a tier
    note: str | None = None  # the hover text, set with a tier


class UpdateItem(StrictModel):
    """One confirmed update in a rollup's "N updates" list (D-37)."""

    installation_id: str
    product_display_name: str
    recorded_version: str | None
    update_to: str | None
    update_basis: Literal["upstream", "chart"] = "upstream"
    chart_version: str | None = None
    newer_line_release: str | None = None  # the parentheses (D-39)
    # D-72: an image's contents have newer versions but its tags were not checked: the
    # image counts once, with no tag to name (`update_to` None).
    unconfirmed: bool = False
    # D-73 (M55): a custom build's base with a newer tag or build: the image to rebuild on it
    # (`arin-irrd4`), so the line reads "python 3.12.16-slim → 3.12.17-slim, rebuild arin-irrd4".
    rebuild_of: str | None = None
    # D-80: a newer release in the installed line, a newer line; either or both. An item
    # with only a newer line has no arrow (`update_to` None) and reads `8.10 (10.3)`.
    same_line: bool = False
    newer_line: bool = False
    # D-84: what a re-pull of the same tag ships (`bind9 9.18.50`), read from its build
    # steps; the line reads "bind9 9.18: re-pull, ships bind9 9.18.50". No arrow.
    ships: str | None = None


class EvaluatedInstallation(StrictModel):
    installation_id: str
    kind: InstallationKind = "software"
    parent_installation_id: str | None = None  # set for runtime dependencies
    product_id: str
    product_display_name: str
    recorded_version: str | None
    version_complete: bool = True  # K3s/RKE2 distribution revision present (advisory)
    provenance: str
    evidence_validity: str
    owner_chart_installation_id: str | None
    is_os_layer: bool
    # D-73: a product inside a build a service runs: the build's reference row.
    image_installation_id: str | None = None
    lifecycle_status: LifecycleStatus
    lifecycle_provider: str | None = None
    # Derived lifecycle provenance for the hover (D-44 newest-line policy).
    lifecycle_note: str | None = None
    support_ends_band: SupportEndsBand
    support_end_date: date | None
    support_end_rule: SupportEndRule | None
    currency_band: CurrencyBand
    release_provider: str | None = None
    update_to: str | None = None  # set only when an update is confirmed (`15.2 → 15.20`)
    # D-49: the update target's release page from the stored evidence, else its releases
    # page, else None. Required (no default) so a snapshot stored before it is rebuilt.
    update_to_url: str | None
    # D-39: both releases are kept; `line_maintained` decides which one is `update_to`.
    release_line: str | None = None  # e.g. "4.2" (no ".x", D-37)
    latest_in_line: str | None = None  # newer stable release in the line
    newest_stable: str | None = None  # newer stable release overall
    # The grey parentheses: newest stable overall when newer and not the arrow target.
    newer_line_release: str | None = None
    line_maintained: bool | None = None  # None: chart-owned or Gray (no decision shown)
    update_step: LineDecisionStep | None = None  # the deciding step, for the hover
    update_reason: str | None = None  # "3 of 4 older lines got patches after their successor…"
    # D-34: a chart-owned component compares with its chart's newest version, not upstream.
    update_basis: Literal["upstream", "chart"] = "upstream"
    chart_version: str | None = None  # the newest stable chart version compared with
    chart_pin: Literal["values", "manual"] | None = None
    currency_note: str | None = None  # plain sentence for the hover
    releases_url: str | None = None  # no chart comparison: where releases are published
    release_line_activity: ReleaseLineActivity | None = None  # D-36, display only
    # D-96: the lifecycle evidence's version line the version matched ("7" for CentOS 7.9),
    # a covered finding's release line; None without lifecycle evidence. Required (no
    # default) so a snapshot stored before M84 is rebuilt.
    lifecycle_line: str | None
    # D-72: a content's newer version comes with its image (never counted on its own).
    image_update: ImageUpdate | None = None
    # D-72: a base image row (Software page) whose tags were not checked while a content
    # has a newer version: counted once in Updates available, unconfirmed.
    update_unconfirmed: bool = False
    tags_not_checked: str | None = None  # D-72: a base image row's reason, for its hover
    # D-84: a build row's re-pull of the same tag ships this (`bind9 9.18.50`); no arrow.
    ships: str | None = None
    # D-90 §2: a content's version read from its overwritten tag's image (`9.18.50`), the
    # version vulnerabilities compare; display and vulnerabilities only.
    read_version: str | None = None
    # D-85: a build row's differing-distro note and its source, for the hover. A note only.
    distro_note: str | None = None
    distro_note_hover: str | None = None
    # M52 (D-72, amends D-54): a content's image (`postgres:14.3-bullseye`) and, when it
    # has a finding, its upgrade target through that image ("postgres 14.18-bullseye
    # brings 14.18"), from `images.content_target`.
    image_reference: str | None = None
    image_target: str | None = None
    # D-73: a content of a catalog build a service runs: from the base chain or added by
    # the build, and the build that records it (`python:3.12.16-slim`).
    build_origin: Literal["base", "added"] | None = None
    from_build: str | None = None
    # M55: `image_update` comes through the build's base (its newer tag or build), not the
    # image's newer build.
    through_base: bool = False
    # D-79: why Support ends reads No end yet ("endoflife.date lists no end date for
    # 1.30."); D-78: a custom chart's row says its support rolls up from its images.
    support_note: str | None = None
    # D-78: a custom chart's Lifecycle and Support ends are its images' rollup, shown only:
    # never a finding, a card, an Unknown or an installation-rollup band (its images'
    # contents already count).
    support_from_images: bool = False
    # D-81: an image's Software row (`images.as_installation`): the content that sets its
    # support band ("Python 3.12.16"), from `EvaluatedBaseImage.support_from`.
    support_from: str | None = None
    # D-80: a newer release in the installed line, a newer line (`currency.update_lines`);
    # either counts as an update, once. Required, so a snapshot stored before M66 is rebuilt.
    same_line_update: bool
    newer_line_update: bool
    sort_key: SortKey


class BuildBase(StrictModel):
    """D-73 (M55): the base build under a custom build an instance runs, with its own
    currency: an external base's registry tags (D-72), a custom base's newer builds in the
    catalog. The build's contents from the base upgrade through it ("rebuild arin-irrd4 on
    python 3.12.17-slim"); counted once, and not at all when the image's newer build already
    runs that base (`comes_with`)."""

    installation_id: str  # `<the build's reference row>#base`
    product_id: str
    image_name: str  # `python`
    reference: str  # `python:3.12.16-slim`
    tag: str
    image_source: ImageSource
    lifecycle_status: LifecycleStatus  # the contents from the base, most urgent
    support_ends_band: SupportEndsBand
    support_end_date: date | None
    # D-81: the content from the base that sets the band ("Python 3.12.16").
    support_from: str | None = None
    currency_band: CurrencyBand = CurrencyBand.GRAY
    tag_provider: str | None = None
    tags_url: str | None = None  # a registry's tags page; None for a custom base
    update_to: str | None = None
    newer_line_tag: str | None = None
    tags_not_checked: str | None = None
    update_unconfirmed: bool = False
    ships: str | None = None  # D-84: what a re-pull of the base's tag ships
    distro_note: str | None = None  # D-85: the base's tag ships another distro (a note)
    distro_note_hover: str | None = None
    line_version: str | None = None  # D-84: the content version its tag stands for
    rebuilt: bool = False
    no_longer_rebuilt: bool = False
    currency_note: str | None = None
    rebuild: str | None = None  # "rebuild arin-irrd4 on python 3.12.17-slim"
    comes_with: str | None = None  # the image's newer build already on it (`2026.12.1`)
    counted: bool = False  # counts in Updates available on its own
    # D-80 (`build_upgrades.update_lines`): none when the image's newer build runs it.
    same_line_update: bool = False
    newer_line_update: bool = False


class EvaluatedBaseImage(StrictModel):
    """D-73: the build a service instance runs, or a build its chart deploys, as a reference
    row over its contents. Not an installation: its
    support end is the earliest of its contents' (`domain/images.py`) and it never counts as
    a finding, so nothing counts twice."""

    installation_id: str
    product_id: str
    product_display_name: str
    repository: str | None
    tag: str
    digest: str | None = None
    # D-86: the image records this tag more than once: `9.18 @ sha256:aaa1bbb2ccc3…`, shown
    # in place of the tag; else None.
    build_label: str | None = None
    reference: str  # `python:3.12.16-slim`
    full_reference: str  # `docker.io/library/python:3.12.16-slim@sha256:…`
    content_ids: list[str]  # the installations inside it, in `installations`
    distro_installation_id: str | None = None
    distro_known: bool  # False: Missing data's "Base image distro unknown"
    lifecycle_status: LifecycleStatus  # the contents' most urgent
    support_ends_band: SupportEndsBand  # the contents' worst
    support_end_date: date | None  # the date of the content that sets the band
    # D-81: that content's name and version ("Python 3.12.16"; Unknown: the first content
    # with no date), shown muted after the rollup's badge (`build_upgrades.support_from`).
    # Required, so a snapshot stored before M67 is rebuilt.
    support_from: str | None
    # D-72: the tag's version currency (`domain/currency.image_currency`). Never a finding.
    currency_band: CurrencyBand = CurrencyBand.GRAY
    tag_provider: str | None = None  # "Docker Hub", "Quay"
    tags_url: str | None = None  # the registry's tags page
    update_to: str | None = None  # the newest tag in the same line (`15.21-trixie`)
    update_to_pushed_on: date | None = None
    newer_line_tag: str | None = None  # the parentheses: the newest line's newest tag
    newer_line_pushed_on: date | None = None
    tags_not_checked: str | None = None  # why, for the hover ("ghcr.io needs a login …")
    update_unconfirmed: bool = False  # tags not checked and a content has a newer version
    # D-84: what a re-pull of the same tag ships, read from its build steps (`bind9
    # 9.18.50`), and the content version a less precise tag stands for (its line).
    ships: str | None = None
    line_version: str | None = None
    # D-90 §2: each content's version read from the overwritten tag's build steps (newer
    # than the one recorded), by content installation ID: the version vulnerabilities use.
    # Required, so a snapshot stored before M78 is rebuilt.
    read_versions: dict[str, str]
    # D-85: "You recorded Debian 12; the tag now ships Debian 13." and its source. A note.
    distro_note: str | None = None
    distro_note_hover: str | None = None
    rebuilt: bool = False  # the tag's current digest differs from the recorded one
    # M51b: the Docker official-images list no longer builds this tag. A note only.
    no_longer_rebuilt: bool = False
    currency_note: str | None = None  # plain sentence for the hover
    # D-73: a catalog build a service instance runs (not a typed reference row), and its
    # image's source; a custom image's tags are never asked of a registry.
    build: bool = False
    image_source: ImageSource | None = None
    base: BuildBase | None = None  # D-73 (M55): a custom build's base, with its currency
    # D-73 (M56): a build a Helm chart deploys: its chart, its provenance (chart default,
    # values, entered by hand) and, when the chart is the reference (D-34), the chart's
    # newest version and the pin the hover names. Stale when the chart changed (D-27).
    owner_chart_installation_id: str | None = None
    provenance: str | None = None
    stale: bool = False
    # D-74: the container of the instance's software set that runs this build (`irrd`);
    # None for a build a chart deploys.
    container: str | None = None
    # D-76: the image's name in the chart version (`nginx`), and whether the service runs
    # its own build of it (an override) rather than the version's default.
    chart_image: str | None = None
    chart_override: bool = False
    update_basis: Literal["upstream", "chart"] = "upstream"
    chart_version: str | None = None
    chart_pin: Literal["values", "manual"] | None = None
    # D-78: a custom chart's image whose newer tag (or build) the chart's own update already
    # brings: the chart version (`1.0.5`); the image's update then doesn't count on its own.
    chart_comes_with: str | None = None
    # D-80 (`images.update_lines`): none when the chart's own update brings it (D-78).
    same_line_update: bool = False
    newer_line_update: bool = False


class RiskSummary(StrictModel):
    """Rollup of an owner's own installations (domain/evaluate.summarize_risk)."""

    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand
    # The date of the installation that sets the band (D-37); None when the band is Gray.
    earliest_support_end_date: date | None
    has_confirmed_update: bool
    # D-37: installations with a confirmed update (Amber currency), counted by the backend.
    update_count: int = 0
    updates: list[UpdateItem] = Field(default_factory=list[UpdateItem])
    unknown_evidence_count: int
    sort_key: SortKey


class EvaluatedPlatform(RiskSummary):
    platform_id: str
    display_name: str
    category: str
    platform_model: str
    expandable: bool  # layered platforms expand into layers; integrated suites don't
    team_id: str
    team_name: str
    jira_component: str | None
    installations: list[EvaluatedInstallation]
    assessment: OperationalAssessment


class EvaluatedContainer(StrictModel):
    """D-74: a container an instance runs: its name, the catalog build it runs
    (`arin-irrd4:2026.11.3`), its own or its set's default, the build's reference row in
    `base_images`, and why its contents could not all be read (a build or base missing)."""

    name: str
    reference: str
    own: bool = False
    base_image_id: str
    problem: str | None = None


class EvaluatedInstance(RiskSummary):
    instance_id: str
    display_name: str
    hosting_platform_id: str
    hosting_platform_name: str
    environment: str | None = None  # D-43
    component_profile_id: str
    profile_shared_with: list[str]  # other instances using the same profile
    installations: list[EvaluatedInstallation]
    # D-73: the build it runs and its chart's builds; their contents are in `installations`.
    base_images: list[EvaluatedBaseImage] = Field(default_factory=list[EvaluatedBaseImage])
    # D-74: the containers it runs, in its set's order, each with the build it runs.
    containers: list[EvaluatedContainer] = Field(default_factory=list[EvaluatedContainer])
    # D-74: instances with one software group share a set and run the same builds, so one
    # list of rows stands for them all (the service page, Services' expanded rows).
    software_group: str = ""


class EvaluatedService(RiskSummary):
    service_id: str
    display_name: str
    team_id: str
    team_name: str
    jira_component: str | None
    customer_facing: CustomerFacing = CustomerFacing.NOT_ASSESSED  # D-53
    instances: list[EvaluatedInstance]
    assessment: OperationalAssessment


class SnapshotTeam(StrictModel):
    team_id: str
    display_name: str


class SnapshotProduct(StrictModel):
    product_id: str
    display_name: str
    package_type: str
    has_source: bool = False  # the catalog names a lifecycle or release source
    # Artifact Hub marks the chart deprecated (D-33); a fact, never a band.
    chart_deprecated: bool = False
    chart_page_url: str | None = None
    # D-44 point 8: "Supported: newest release line only", with the project's policy link.
    newest_line_policy_url: str | None = None
    orchestration: bool = False  # D-53: the Support roadmap groups platforms by it
    operating_system: bool = False  # D-67: the Software page marks it


class ReportRollup(StrictModel):
    red_count: int = 0
    amber_count: int = 0
    green_count: int = 0
    gray_count: int = 0
    open_count: int = 0  # D-79: No end yet
    confirmed_update_count: int = 0


class BuildWarning(StrictModel):
    at: datetime
    message: str


class SnapshotTicket(StrictModel):
    """One deduplicated, attributed Jira ticket, for Home's counts by month (D-46).
    Facts only: no participants, never effort."""

    key: str
    resolved_on: date | None
    work_type: JiraWorkType | None
    service_ids: list[str]
    platform_ids: list[str]


class ReportSnapshot(StrictModel):
    snapshot_id: str
    assessment_date: date
    generated_at: datetime
    evidence_refreshed_at: datetime | None = None
    build_warnings: list[BuildWarning] = Field(default_factory=list)
    teams: list[SnapshotTeam] = Field(default_factory=list)
    products: list[SnapshotProduct] = Field(default_factory=list)
    platforms: list[EvaluatedPlatform] = Field(default_factory=list)
    services: list[EvaluatedService] = Field(default_factory=list)
    work_summaries: dict[WorkFilter, list[JiraWorkSummary]] = Field(default_factory=dict)
    # Required, so a snapshot stored before M25 fails validation and is rebuilt.
    tickets: list[SnapshotTicket]
