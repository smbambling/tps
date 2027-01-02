"""Report view responses. Every value is computed by `domain/`; the UI only renders."""

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from .acceptances import AcceptedRiskPanel, RowAcceptance
from .common import (
    BusinessCriticality,
    CustomerFacing,
    DocumentationCoverage,
    FindingCode,
    FocusFactCode,
    FocusRule,
    JiraWorkType,
    LifecycleStatus,
    MatrixBand,
    ObservabilityCoverage,
    PackageType,
    PlatformCategory,
    SinglePointOfFailure,
    StaffProficiency,
    StrictModel,
    SummaryStatus,
    SupportEndRule,
    SupportEndsBand,
    UpdateLine,
    WorkFilter,
)
from .evidence import KeptEvidence
from .snapshot import (
    BuildWarning,
    EvaluatedInstallation,
    EvaluatedPlatform,
    EvaluatedService,
    ReportRollup,
    SnapshotTeam,
)
from .vulnerabilities import CveCounts


class SnapshotMeta(StrictModel):
    snapshot_id: str
    assessment_date: date
    generated_at: datetime
    evidence_refreshed_at: datetime | None
    build_warnings: list[BuildWarning]
    teams: list[SnapshotTeam]


class Finding(StrictModel):
    code: FindingCode
    installation_id: str
    product_id: str
    product_display_name: str
    recorded_version: str | None
    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand
    support_end_date: date | None
    support_end_rule: SupportEndRule | None
    update_to: str | None = Field(default=None, description="The confirmed update (D-39).")
    update_basis: Literal["upstream", "chart"] = "upstream"
    chart_version: str | None = None
    instance_ids: list[str] = Field(default_factory=list)  # Services tab
    instance_names: list[str] = Field(default_factory=list)  # display names, same order
    installation_count: int = 1  # Software tab
    # M52 (D-72): the image it is inside (`postgres:14.3-bullseye`) and the upgrade target
    # through that image; never the product on its own.
    image_reference: str | None = None
    image_target: str | None = Field(
        default=None,
        description='"postgres 14.18-bullseye brings 14.18", "tags not checked", …',
    )
    # D-96: the lifecycle line the version matched ("7"), a risk acceptance's key.
    lifecycle_line: str | None = None


# D-73 (replacing D-66): platforms and services; a container image is never a record.
RecordKind = Literal["platform", "service"]


class AttentionItem(StrictModel):
    item_type: Literal["platform", "service", "software"]
    item_id: str
    display_name: str
    findings: list[Finding]


class FocusFact(StrictModel):
    code: FocusFactCode
    value: str  # display text, formatted by domain/focus.py


class FocusSuggestion(StrictModel):
    rule: FocusRule
    facts: list[FocusFact]
    findings: list[Finding] = Field(default_factory=list)
    lines: list[str] = Field(
        default_factory=list[str],
        description="The Likely unsupported versions the rule cites (D-60), one sentence each: "
        '"IRRd 4.2.7: no 4.2 release in 14 months, newest 4.5".',
    )


class FocusItem(StrictModel):
    """ "Where to focus" (D-18, D-28): one entry per record, suggestions in rule order."""

    item_type: RecordKind
    item_id: str
    display_name: str
    business_criticality: BusinessCriticality
    documentation_coverage: DocumentationCoverage = Field(
        default=DocumentationCoverage.NOT_ASSESSED,
        description="The record's Documentation (D-63), on every Where to focus row.",
    )
    suggestions: list[FocusSuggestion]


class FocusChip(StrictModel):
    """One finding as a short chip on a Where to focus row (D-51)."""

    installation_id: str
    label: str = Field(description='Product and version line, e.g. "CentOS 7.9".')
    support_ends_band: SupportEndsBand
    support_end_date: date | None
    text: str = Field(
        description='The full sentence for the hover: "CentOS 7.9: Support ended (2024-06-30)".'
    )


class FocusWhy(StrictModel):
    """A count of one kind of finding on a Where to focus row (D-53): "2 past end"."""

    code: FindingCode
    support_ends_band: SupportEndsBand
    count: int
    text: str = Field(description='The count and its words, e.g. "2 past end".')
    versions: list[str] = Field(description="The chips' hover sentences, for the cell's hover.")


class FocusLikely(StrictModel):
    """The Likely unsupported versions a row's rules cite (D-60): "1 likely unsupported version"."""

    count: int
    text: str = Field(description='The count and its words, e.g. "2 likely unsupported versions".')
    versions: list[str] = Field(description="One sentence per version, for the cell's hover.")


class FocusMember(StrictModel):
    """One platform of a folded Where to focus row (D-57), with its own oldest end."""

    item_id: str
    display_name: str
    oldest_end_date: date | None
    oldest_months: int | None
    oldest_past: bool


class FocusRow(StrictModel):
    """One record in Where to focus (D-51), under its first rule; or several platforms with
    the same rule, criticality and column values folded into one row (D-57)."""

    item_type: RecordKind
    item_id: str
    display_name: str
    business_criticality: BusinessCriticality
    rule: FocusRule = Field(description="The first rule in rule order: the row's group.")
    chips: list[FocusChip] = Field(description="Most severe first, then earliest end.")
    oldest_end_date: date | None = Field(description="Earliest support end among the chips.")
    oldest_months: int | None = Field(description="Full months past or until that date.")
    oldest_past: bool = Field(description="True when the oldest end is before the assessment date.")
    why: list[FocusWhy] = Field(
        description="Support: the rules' findings counted by kind (D-53), most severe first."
    )
    likely_unsupported: FocusLikely | None = Field(
        description="Support, after the counts (D-60): the Likely unsupported versions a rule "
        "cites; None when none is cited."
    )
    documentation: str = Field(
        description='Documentation (D-63): the record\'s assessed level on every row ("Basic", '
        '"Not assessed"); no rule uses it.'
    )
    documentation_thin: bool = Field(
        description="Documentation None or Basic (D-63): the warning tone."
    )
    observability: str | None = Field(
        description='Observability (D-60): "None" or "Basic (up/down)" only when a rule cites '
        "it; None otherwise."
    )
    assessment_short: str = Field(
        description='The narrow Assessment cell (D-63): "Basic obs., Basic docs"; Observability '
        "only when a rule cites it, Documentation always."
    )
    fold_label: str | None = Field(
        default=None,
        description="A folded row's title (D-57): the versions its platforms share, as the chips "
        'name them ("CentOS 7.9, Docker 26.1"), or their names for a rule with no findings; '
        "None for one record.",
    )
    members: list[FocusMember] = Field(
        default_factory=list[FocusMember],
        description="A folded row's platforms in report order, the first one named by the row "
        "(D-57); empty for one record.",
    )
    cves: CveCounts | None = Field(
        default=None,
        description="D-91 §4: CVEs In NVD's range on the record's own software (a folded row's "
        "first platform: folded platforms share versions); None without stored reads.",
    )
    acceptances: list[RowAcceptance] = Field(
        default_factory=list[RowAcceptance],
        description="D-96: risk acceptances (not Closed) covering a finding on the row; they "
        "never change its place, rule, group or counts.",
    )


class FocusGroup(StrictModel):
    """Records whose first rule is `rule`; `record_count` counts every page."""

    rule: FocusRule
    record_count: int
    rows: list[FocusRow]


class SummaryPart(StrictModel):
    """How many of a card's records are of one kind (Home mixes platforms and services)."""

    kind: Literal["platform", "service", "software"]
    count: int


class SummaryCard(StrictModel):
    """One summary card (D-30): a status, how many records have it, the first few names
    behind it (in report order), and the total for its share bar."""

    status: SummaryStatus
    count: int
    total: int
    names: list[str]
    more: int
    parts: list[SummaryPart]
    # D-80: the Updates available card's breakdown (None on the other cards). The parts
    # overlap: a record with both counts in each and once in `count`.
    same_line_count: int | None = None
    newer_line_count: int | None = None


class Page(StrictModel):
    page: int
    page_size: int
    total: int


class SoftwareFilter(StrictModel):
    """The list pages' Software filter (D-53): records whose own software includes the
    product, optionally at one version line (major.minor)."""

    product_id: str
    product_display_name: str
    version: str | None = None


class PlatformsView(StrictModel):
    meta: SnapshotMeta
    summary: list[SummaryCard]
    status: SummaryStatus | None = None
    criticality: BusinessCriticality | None = None
    software: SoftwareFilter | None = None
    upgrades: bool = Field(
        default=False, description="Upgrades due only (D-54): records with upgrade work."
    )
    category: PlatformCategory | None = Field(
        default=None, description="Platforms of this category only (D-65)."
    )
    category_counts: dict[PlatformCategory, int] = Field(
        default_factory=dict[PlatformCategory, int],
        description="Platforms per category for every filter but Category, in category "
        "order; an unused category is left out (the Category chips).",
    )
    updates: UpdateLine | None = Field(
        default=None, description="Updates in the installed line or a newer line only (D-80)."
    )
    platform_rollup: ReportRollup
    installation_rollup: ReportRollup
    focus_count: int = Field(description="Records with a default Where to focus suggestion (D-51).")
    page: Page
    rows: list[EvaluatedPlatform]


class ServiceSoftwareCounts(StrictModel):
    """Support-ends bands of the software, each product once at its most-at-risk
    installation (the Software column on Overview Services, D-45)."""

    service: ReportRollup
    instances: dict[str, ReportRollup]


class ServicesView(StrictModel):
    meta: SnapshotMeta
    summary: list[SummaryCard]
    status: SummaryStatus | None = None
    criticality: BusinessCriticality | None = None
    software: SoftwareFilter | None = None
    upgrades: bool = Field(
        default=False, description="Upgrades due only (D-54): records with upgrade work."
    )
    updates: UpdateLine | None = Field(
        default=None, description="Updates in the installed line or a newer line only (D-80)."
    )
    customer_facing: CustomerFacing | None = Field(
        default=None, description="Services marked this way only (D-53's field); rows only."
    )
    customer_facing_counts: dict[CustomerFacing, int] = Field(
        default_factory=dict[CustomerFacing, int],
        description="Services per Customer-facing value for every filter but it (Yes, No, "
        "Not assessed; unused left out): the Customer-facing chips.",
    )
    service_rollup: ReportRollup
    installation_rollup: ReportRollup
    focus_count: int = Field(description="Records with a default Where to focus suggestion (D-51).")
    page: Page
    rows: list[EvaluatedService]
    software_counts: dict[str, ServiceSoftwareCounts] = Field(
        default_factory=dict,
        description="Per service on this page: support-ends bands of its software (D-45).",
    )


class ImageContent(StrictModel):
    """D-81: a product inside an image a usage runs (its Software expanded row)."""

    installation_id: str
    product_id: str
    name: str
    version: str | None
    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand
    is_os_layer: bool = False


class SoftwareUsage(StrictModel):
    owner_type: Literal["platform", "instance"]
    owner_id: str
    owner_display_name: str
    service_id: str | None = None
    service_display_name: str | None = None
    team_id: str
    installation: EvaluatedInstallation
    contents: list[ImageContent] = Field(
        default_factory=list[ImageContent],
        description="An image's usage (D-81): the products inside it, in order; a custom "
        "build's base and added contents as one list. Empty for any other usage.",
    )


class SoftwareRow(StrictModel):
    product_id: str
    display_name: str
    package_type: str
    kind_group: PackageType = Field(
        default=PackageType.SOFTWARE,
        description="The Software page section (D-81): Software, Helm charts, Container images.",
    )
    has_source: bool = Field(description="The catalog names a lifecycle or release source.")
    chart_deprecated: bool = Field(
        default=False, description="Artifact Hub marks the chart deprecated (D-33)."
    )
    chart_page_url: str | None = None
    newest_line_policy_url: str | None = Field(
        default=None, description="Supported: newest release line only (D-44), its policy."
    )
    operating_system: bool = Field(default=False, description="An operating system (D-67).")
    installation_count: int
    most_at_risk: EvaluatedInstallation
    installations: list[SoftwareUsage]


class SoftwareView(StrictModel):
    meta: SnapshotMeta
    summary: list[SummaryCard]
    status: SummaryStatus | None = None
    upgrades: bool = Field(
        default=False,
        description="Upgrades due only (D-53): installations that need upgrade work.",
    )
    updates: UpdateLine | None = Field(
        default=None, description="Updates in the installed line or a newer line only (D-80)."
    )
    kind: PackageType | None = Field(default=None, description="Products of this kind only (D-80).")
    kind_counts: dict[PackageType, int] = Field(
        default_factory=dict[PackageType, int],
        description="Products per section for every filter but Kind, in section order; an "
        "empty section is left out (D-81: section headings and the Kind chips).",
    )
    installation_rollup: ReportRollup
    focus_count: int = Field(description="Records with a default Where to focus suggestion (D-51).")
    page: Page
    rows: list[SoftwareRow]


class WorkMixEntry(StrictModel):
    work_type: JiraWorkType | Literal["unspecified"]
    count: int
    percent: int


class CompletedWorkRow(StrictModel):
    """Facts only (D-14): never staffing, capacity or effort."""

    record_type: Literal["service", "instance", "platform"]
    record_id: str
    display_name: str
    team_id: str
    ticket_count: int
    shared_ticket_count: int
    work_mix: list[WorkMixEntry]
    participant_count: int
    participants: list[str]
    driver_counts: dict[str, int]
    instances: list[CompletedWorkRow] = Field(default_factory=list)


CompletedWorkSort = Literal["most_tickets", "fewest_tickets", "name"]


# --- Home, the leadership view (D-46): counts and dates only, every one from domain/home.py.


class HomeStatusCount(StrictModel):
    """Records (platforms and services) with one summary status; an update also counts
    under its band, as on the Overview cards (D-30)."""

    status: SummaryStatus
    count: int
    platform_count: int
    service_count: int


class HomeSummary(StrictModel):
    statuses: list[HomeStatusCount]  # EOL, Ends soon, Updates, Unknown
    record_count: int
    platform_count: int
    service_count: int
    installation_count: int  # each installation once (a shared software set once)
    dated_installation_count: int  # of those, with a support end date


class RecordRef(StrictModel):
    kind: RecordKind
    record_id: str
    display_name: str


class WorkMonth(StrictModel):
    month: date  # first day of the month
    ticket_count: int
    work_mix: list[WorkMixEntry]


class WorkQuarter(StrictModel):
    """Three consecutive months of the window, with the unplanned share of its tickets."""

    first_month: date
    last_month: date
    ticket_count: int
    unplanned_count: int
    unplanned_percent: int


class WorkByMonth(StrictModel):
    """Completed work by month (D-46; on Completed work since D-53): tickets resolved in
    the last 12 calendar months, each counted once."""

    first_month: date
    last_month: date
    ticket_count: int
    months: list[WorkMonth]
    quarters: list[WorkQuarter]


class RoadmapVersion(StrictModel):
    """One product version (major.minor, else as recorded) in a Support roadmap cell."""

    product_id: str
    product_display_name: str
    version: str | None
    support_ends_band: SupportEndsBand
    support_end_date: date | None
    months_past_end: int | None = Field(
        default=None, description="Full calendar months from the end date to the assessment."
    )
    record_count: int = Field(
        description="Platforms of the row running it (platform rows), or the service's "
        "instances (service rows)."
    )


class RoadmapQuarter(StrictModel):
    key: str = Field(description='Stable column key (D-62): "2027-Q1".')
    label: str = Field(description='"Q1" in the year the timeline starts in, else "Q1 2028".')
    first_day: date
    last_day: date


class RoadmapRow(StrictModel):
    """One Support roadmap row (D-53, D-54): a service (its own software), or the platforms
    grouped by their OS layer or orchestration product (their own software only). Support
    ends ahead only; past-end software is in Upgrades due."""

    kind: Literal["service", "os", "orchestration", "other"]
    key: str = Field(description="Service ID, product ID, or `other` (Other platforms).")
    label: str
    business_criticality: BusinessCriticality | None = Field(
        default=None, description="Service rows only."
    )
    records: list[RecordRef] = Field(description="The row's records (platform rows: platforms).")
    no_date_count: int = Field(
        description="Service rows: versions with no support date. Platform rows: platforms."
    )
    quarters: list[list[RoadmapVersion]] = Field(
        description="Per quarter of `SupportRoadmap.quarters`: versions ending in it, by date."
    )
    later: list[RoadmapVersion] = Field(
        description="Versions ending after the fourth quarter (none when not shown)."
    )


RoadmapSort = Literal["default", "soonest"]
LATER_KEY = "later"  # the Support roadmap's last column (D-62)


class RoadmapChip(StrictModel):
    """One quarter chip (D-62): every column of the timeline, picked or not."""

    key: str = Field(description='"2027-Q1", or `later`.')
    label: str = Field(description='"Q1", "Q1 2028", "2028+".')
    picked: bool


class SupportRoadmap(StrictModel):
    """Support roadmap (D-53, D-54, D-62, D-94): which support ends fall in the assessment
    date's calendar quarter, the next three and later; rows with no support end ahead are
    left out. Narrowed to the picked quarters (none picked: every column). Dates and counts."""

    chips: list[RoadmapChip] = Field(
        description="Every column in order, for the quarter chips (none picked: All)."
    )
    sort: RoadmapSort = Field(description="`soonest`: each group by its earliest shown end.")
    quarters: list[RoadmapQuarter] = Field(
        description="The picked calendar quarters of four starting with the assessment date's "
        "own quarter (D-94), which holds the ends from the assessment date to its end."
    )
    later_shown: bool = Field(description="The later column is picked (or nothing is).")
    later_label: str = Field(description='"2028+".')
    services: list[RoadmapRow] = Field(description="Each service, in the report's risk order.")
    platforms: list[RoadmapRow] = Field(
        description="OS layer groups, orchestration groups, then Other platforms."
    )
    platform_count: int = Field(description="Platforms in any row.")
    service_count: int = Field(description="Services with a row.")


class GlanceTile(StrictModel):
    """One Roadmap at a glance tile: records (platforms and services, each once)."""

    kind: Literal["past_end", "quarter", "later"]
    key: str | None = Field(
        description='The Support roadmap column it opens (D-62): "2027-Q2", `later`; none '
        "for Past end."
    )
    label: str = Field(description='"Past end", "Q1", "2028+".')
    record_count: int
    platform_count: int
    service_count: int
    versions: list[RoadmapVersion] = Field(
        description="The versions behind it (record_count: records running each), by date."
    )


class ExposureVersion(StrictModel):
    """A product version in a Customer-facing exposure cell's hover (D-53)."""

    name: str = Field(description='Product and version line, e.g. "PostgreSQL 9.0".')
    support_ends_band: SupportEndsBand
    support_end_date: date | None
    text: str = Field(
        description='The hover sentence: "PostgreSQL 9.0 ended 2015-10-08", "Debian 11 in '
        'postgres:14.3-bullseye ended 2026-08-31", "nginx 1.20, no date".'
    )


class ExposureHost(StrictModel):
    """A platform a customer-facing service's instances run on, with its own status."""

    platform_id: str
    display_name: str
    support_ends_band: SupportEndsBand = Field(description="The platform's own band.")
    past_end: list[ExposureVersion] = Field(
        description="The platform's own software past its support end, oldest end first."
    )


class ExposureRow(StrictModel):
    """One customer-facing service (D-53): its own software and its hosts' status side by
    side, never combined; host software never counts against the service."""

    service_id: str
    display_name: str
    business_criticality: BusinessCriticality
    support_ends_band: SupportEndsBand = Field(description="The service's own band.")
    support_shown_band: SupportEndsBand = Field(
        description="D-100: the band Service software's Support shows: the service's own, with "
        "No end yet read as Supported (an active line is no risk to the service)."
    )
    support_shown_count: int = Field(
        description="D-100: its products in that band (No end yet counted with Supported)."
    )
    software: ReportRollup = Field(
        description="The service's own software, each product once at its most-at-risk "
        "installation."
    )
    versions: list[ExposureVersion] = Field(
        description="Those products, most at risk first (the hover)."
    )
    hosts: list[ExposureHost] = Field(description="Each hosting platform once, by name.")
    host_past_end_count: int = Field(description='Hosts with software past end: "2" of "2 of 2".')
    own_cves: CveCounts | None = Field(
        default=None, description="D-91 §3: CVEs In NVD's range on the service's own software."
    )
    host_cves: CveCounts | None = Field(
        default=None, description="D-91 §3: CVEs In NVD's range on its hosts' own software."
    )


class CustomerFacingExposure(StrictModel):
    """Customer-facing exposure (Yes, D-53) or Internal-facing exposure (No, D-91 §2)."""

    rows: list[ExposureRow] = Field(
        description="Services marked Yes (or No), by criticality then their own status."
    )
    service_count: int = Field(description="Services in the view (the team's when filtered).")
    not_assessed_count: int = Field(description="Of those, Customer-facing Not assessed.")


class RiskCell(StrictModel):
    """Records of one criticality in one support-ends band (D-53)."""

    band: SupportEndsBand
    matrix_band: MatrixBand | None = Field(
        description="D-98: the cell's shade on the risk matrix; none in the Not assessed row."
    )
    count: int
    platform_count: int
    service_count: int


class RiskRow(StrictModel):
    business_criticality: BusinessCriticality
    cells: list[RiskCell] = Field(
        description="D-98: No end yet, Supported, Unknown, Ends soon, EOL (risk rising to the right)."
    )
    count: int


class TeamRecordRef(StrictModel):
    """A record named in By team (Unassigned's records, D-53)."""

    kind: RecordKind
    record_id: str
    display_name: str


class TeamRow(StrictModel):
    """One By team row (D-53): the team's records by their own support-ends band, and its
    tickets of the latest three-month group (a ticket once per team it is attributed to)."""

    team_id: str
    display_name: str
    record_count: int
    platform_count: int
    service_count: int
    eol_count: int = Field(description="Records whose own support-ends band is EOL.")
    ends_soon_count: int = Field(description="Records whose own support-ends band is Ends soon.")
    work: WorkQuarter = Field(description="The latest three-month group's tickets for the team.")
    records: list[TeamRecordRef] = Field(
        description="Unassigned only: its records, by name; empty for a team."
    )


class UnplannedWork(StrictModel):
    """Summary's Unplanned work tile (D-53): the latest three-month group and the one
    before, each ticket once."""

    latest: WorkQuarter
    previous: WorkQuarter


class ReadDates(StrictModel):
    """D-92 §1, §3: when Summary's sources were last read, and a failed rebuild."""

    evidence: datetime | None = Field(description="The latest evidence refresh.")
    vulnerabilities: datetime | None = Field(description="The latest Refresh vulnerabilities.")
    jira: datetime | None = Field(description="The latest Jira import.")
    rebuild_failed: bool = Field(
        default=False, description="The last rebuild failed; the previous snapshot is shown."
    )
    rebuild_warning: str | None = Field(default=None, description="The latest build warning.")


class HomeView(StrictModel):
    """Summary (D-53, D-55): Roadmap at a glance, Unplanned work, By team, Risk by
    criticality and Customer-facing exposure; `summary` holds the record counts."""

    meta: SnapshotMeta
    summary: HomeSummary
    risk_by_criticality: list[RiskRow] = Field(
        description="Critical, High, Moderate, Low, then Not assessed; records by band."
    )
    glance: list[GlanceTile] = Field(
        description="Past end, the roadmap's four quarters, then later (D-53)."
    )
    unplanned: UnplannedWork
    by_team: list[TeamRow] = Field(
        description="Teams with records, most EOL then Ends soon records first, Unassigned last."
    )
    customer_facing: CustomerFacingExposure
    internal_facing: CustomerFacingExposure = Field(
        description="D-91 §2: services with Customer-facing No, the same columns and order."
    )
    read_dates: ReadDates = Field(
        default_factory=lambda: ReadDates(evidence=None, vulnerabilities=None, jira=None)
    )


class DataGaps(StrictModel):
    """Priorities' data gaps line (D-53): Missing data's counts for the team."""

    support_dates: int = Field(description="Product versions with no support end date.")
    criticality: int = Field(description="Records with business criticality Not assessed.")
    other_dimensions: int = Field(description="High/Critical records with other gaps.")
    jira_component: int = Field(description="Records with no Jira component.")
    base_image_distro: int = Field(default=0, description="Builds run with no known distro.")
    total: int
    vulnerabilities_not_checked: int = Field(
        default=0,
        description="D-91 §4: products the team's records run with no CPE set (not in `total`: "
        "they link to the Vulnerabilities page's Not checked, not to Missing data).",
    )


FocusKind = Literal["all", "platform", "service"]  # D-54, D-73


class PrioritiesView(StrictModel):
    """Priorities (D-53, D-54, D-56): the data gaps line, the Support roadmap and Where to
    focus (first 5 records, or every record paged at 10, 25 or 50 with `focus_expanded`, narrowed by
    `focus_kind`; upgrade work below High is its last group)."""

    meta: SnapshotMeta
    record_count: int = Field(description="The team's platforms and services.")
    gaps: DataGaps
    focus_expanded: bool = Field(
        description='"Show all N": every record, paged at `focus_page.page_size` (D-99).'
    )
    focus_page_sizes: list[int] = Field(
        default_factory=list, description="D-99: the Rows per page choices once expanded."
    )
    focus_kind: FocusKind = Field(description="Kind (D-54): platforms or services only.")
    focus_q: str = Field(description="Search (D-61): name or software, before folding.")
    focus_rule: FocusRule | None = Field(description="Rule chip (D-61): one first rule's group.")
    focus_exploited: bool = Field(
        default=False,
        description="Exploited in range (D-91 §4): only records with a KEV CVE In NVD's range "
        "on their own software.",
    )
    focus_exploited_count: int = Field(
        default=0,
        description="Records the chip would leave: those on view before it with a KEV CVE In "
        "NVD's range on their own software.",
    )
    focus_count: int = Field(description="Records on view across all focus pages (D-51).")
    focus_row_count: int = Field(
        description="Rows on view across all focus pages: folded platforms count once (D-57)."
    )
    focus_page: Page = Field(description="Paging over rows in Where to focus (D-57).")
    focus_groups: list[FocusGroup] = Field(description="This page's records by first rule.")
    roadmap: SupportRoadmap
    accepted_risk: AcceptedRiskPanel | None = Field(
        default=None, description="D-96: the Accepted risk panel; None when not asked for."
    )
    upgrade_platform_count: int = Field(
        description="Platforms with upgrade work (the list's Upgrades due filter), any rule."
    )
    upgrade_service_count: int = Field(
        description="Services with upgrade work (the list's Upgrades due filter), any rule."
    )


# --- Record detail pages (D-29): one record with everything already computed. ---


class HostedInstance(StrictModel):
    """A service instance on a platform. Listed for context; never inherited (SPEC §4)."""

    service_id: str
    service_display_name: str
    instance_id: str
    instance_display_name: str
    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand


class PlatformDetail(StrictModel):
    meta: SnapshotMeta
    platform: EvaluatedPlatform
    findings: list[Finding]
    focus: list[FocusSuggestion]
    work: CompletedWorkRow
    hosted: list[HostedInstance]


class ObomHost(StrictModel):
    """A host platform of the service's instances, with its own software, for the
    operational bill of materials (D-50). Listed for completeness only: risk is never
    inherited, so these rows count in none of the service's rollups, findings, Where to
    focus or Missing data."""

    platform_id: str
    display_name: str
    category: str
    installations: list[EvaluatedInstallation]


class ServiceDetail(StrictModel):
    meta: SnapshotMeta
    service: EvaluatedService
    findings: list[Finding]
    focus: list[FocusSuggestion]
    work: CompletedWorkRow
    hosts: list[ObomHost]  # each host platform once, in the order instances name them


class ProductDetail(StrictModel):
    meta: SnapshotMeta
    product: SoftwareRow
    findings: list[Finding]


class RecordStatus(StrictModel):
    """A platform's or service's own risk, for the Inventory status column."""

    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand
    earliest_support_end_date: date | None
    has_confirmed_update: bool


class RecordStatuses(StrictModel):
    meta: SnapshotMeta
    platforms: dict[str, RecordStatus]
    services: dict[str, RecordStatus]


class CompletedWorkView(StrictModel):
    meta: SnapshotMeta
    work_type: WorkFilter
    kind: FocusKind = Field(default="all", description="Kind: narrows the table only.")
    sort: CompletedWorkSort
    by_month: WorkByMonth = Field(
        description="Completed work by month for the team (D-53); search and work type aside."
    )
    rows: list[CompletedWorkRow]


# --- Missing data (D-48): what is missing, each item linking to where it is fixed. ---


class MissingDatesVersion(StrictModel):
    """One product version (as Support ends groups it) whose installations have no
    support end date, and the records it runs on."""

    product_id: str
    product_display_name: str
    version: str | None
    has_source: bool = Field(description="The catalog names a lifecycle or release source.")
    installation_count: int  # each installation once (a shared software set once)
    records: list[RecordRef]


class MissingAssessment(StrictModel):
    kind: Literal["platform", "service"]
    record_id: str
    display_name: str
    team_name: str
    business_criticality: BusinessCriticality
    not_assessed: list[str] = Field(description='Dimension names, e.g. "Observability".')


class MissingJira(StrictModel):
    kind: Literal["platform", "service"]
    record_id: str
    display_name: str
    team_name: str


class MissingGroupCount(StrictModel):
    count: int = Field(description="Items shown (after the search).")
    total: int = Field(description="Items missing before the search.")


class MissingSupportDates(MissingGroupCount):
    installation_count: int = Field(description="Installations shown with no support date.")
    installation_total: int = Field(description='All installations: "M" in "N of M".')
    versions: list[MissingDatesVersion]


class MissingAssessments(MissingGroupCount):
    records: list[MissingAssessment]


class MissingJiraComponents(MissingGroupCount):
    records: list[MissingJira]


class MissingCustomerFacing(MissingGroupCount):
    """Services with Customer-facing Not assessed (D-53); rows as MissingJira's."""

    records: list[MissingJira]


class MissingBaseImage(StrictModel):
    """D-73: a build a service runs whose contents have none marked as the distro (a
    floating `-slim` tag), once per software set; fixed on the image's Builds in the Catalog."""

    record_id: str  # the service
    display_name: str  # the service's name
    team_name: str
    instance_names: list[str] = Field(default_factory=list[str])  # in page order
    product_id: str  # the image, for the Catalog link
    tag: str  # the build's tag
    reference: str  # `python:3.12-slim`
    container: str | None = None  # D-74: the set's container running it; None: a chart's


class MissingBaseImages(MissingGroupCount):
    records: list[MissingBaseImage]


class MissingKeptEvidence(StrictModel):
    """D-92 §2: evidence not updated by the last refresh that covered its product."""

    count: int
    total: int
    items: list[KeptEvidence]


class MissingDataView(StrictModel):
    meta: SnapshotMeta
    q: str | None = None
    support_dates: MissingSupportDates
    criticality: MissingAssessments = Field(description="Business criticality Not assessed.")
    other_dimensions: MissingAssessments = Field(
        description="High or Critical records with other dimensions Not assessed."
    )
    jira_component: MissingJiraComponents
    customer_facing: MissingCustomerFacing = Field(
        description="Services with Customer-facing Not assessed."
    )
    base_image_distro: MissingBaseImages = Field(
        description="Builds services run with no content marked as the distro (D-73)."
    )
    evidence_kept: MissingKeptEvidence = Field(
        default_factory=lambda: MissingKeptEvidence(count=0, total=0, items=[])
    )


# --- Assessments (D-82): every record's ratings and how much is still Not assessed. ---

AssessmentRating = Literal["observability", "documentation", "proficiency", "spof"]
AssessmentSort = Literal["default", "assessed"]


class CoverageCell(StrictModel):
    level: str = Field(description="The rating's level (its enum value), Not assessed last.")
    count: int


class CoverageRow(StrictModel):
    """One rating's records per level, for every filter but the rating-and-level one."""

    rating: AssessmentRating
    cells: list[CoverageCell]


class AssessmentRow(StrictModel):
    record_type: Literal["platform", "service"]
    record_id: str
    display_name: str
    team_id: str
    team_name: str
    business_criticality: BusinessCriticality
    observability: ObservabilityCoverage
    documentation: DocumentationCoverage
    proficiency: StaffProficiency
    spof: SinglePointOfFailure
    observability_thin: bool = Field(description="None or Basic (D-60): the warning tone.")
    documentation_thin: bool = Field(description="None or Basic (D-63): the warning tone.")
    assessed_at: date | None = Field(description='None: "Never".')


class AssessmentsView(StrictModel):
    """Assessments (D-82): Coverage counts and the Records table, read-only. Counts only:
    no combined score, no team rollup of proficiency (D-14)."""

    meta: SnapshotMeta
    kind: FocusKind
    q: str
    criticality: BusinessCriticality | None
    rating: AssessmentRating | None
    level: str | None
    sort: AssessmentSort
    record_count: int = Field(description="Records for the filters before rating and level.")
    coverage: list[CoverageRow]
    page: Page
    rows: list[AssessmentRow]
