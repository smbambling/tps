"""Report view responses. Every value is computed by `domain/`; the UI only renders."""

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from .common import (
    FindingCode,
    FocusFactCode,
    FocusRule,
    JiraWorkType,
    LifecycleStatus,
    StrictModel,
    SummaryStatus,
    SupportEndRule,
    SupportEndsBand,
    WorkFilter,
)
from .snapshot import (
    BuildWarning,
    EvaluatedInstallation,
    EvaluatedPlatform,
    EvaluatedService,
    ReportRollup,
    SnapshotTeam,
    UpdateItem,
)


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
    instance_ids: list[str] = Field(default_factory=list)  # Services tab
    instance_names: list[str] = Field(default_factory=list)  # display names, same order
    installation_count: int = 1  # Software tab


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
    default_visible: bool  # shown without "Show other rules" (D-28)
    facts: list[FocusFact]
    findings: list[Finding] = Field(default_factory=list)


class FocusItem(StrictModel):
    """ "Where to focus" (D-18, D-28): one entry per record, suggestions in rule order."""

    item_type: Literal["platform", "service"]
    item_id: str
    display_name: str
    suggestions: list[FocusSuggestion]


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


class Page(StrictModel):
    page: int
    page_size: int
    total: int


class PlatformsView(StrictModel):
    meta: SnapshotMeta
    summary: list[SummaryCard]
    status: SummaryStatus | None = None
    platform_rollup: ReportRollup
    installation_rollup: ReportRollup
    needs_attention_count: int = Field(description="Findings on Home for this team and kind.")
    focus_count: int = Field(description="Default focus suggestions on Home (D-41).")
    page: Page
    rows: list[EvaluatedPlatform]


class ServicesView(StrictModel):
    meta: SnapshotMeta
    summary: list[SummaryCard]
    status: SummaryStatus | None = None
    service_rollup: ReportRollup
    installation_rollup: ReportRollup
    needs_attention_count: int = Field(description="Findings on Home for this team and kind.")
    focus_count: int = Field(description="Default focus suggestions on Home (D-41).")
    page: Page
    rows: list[EvaluatedService]


class SoftwareUsage(StrictModel):
    owner_type: Literal["platform", "instance"]
    owner_id: str
    owner_display_name: str
    service_id: str | None = None
    service_display_name: str | None = None
    team_id: str
    installation: EvaluatedInstallation


class SoftwareRow(StrictModel):
    product_id: str
    display_name: str
    package_type: str
    has_source: bool = Field(description="The catalog names a lifecycle or release source.")
    chart_deprecated: bool = Field(
        default=False, description="Artifact Hub marks the chart deprecated (D-33)."
    )
    chart_page_url: str | None = None
    newest_line_policy_url: str | None = Field(
        default=None, description="Supported: newest release line only (D-44), its policy."
    )
    installation_count: int
    most_at_risk: EvaluatedInstallation
    installations: list[SoftwareUsage]


class SoftwareView(StrictModel):
    meta: SnapshotMeta
    summary: list[SummaryCard]
    status: SummaryStatus | None = None
    installation_rollup: ReportRollup
    needs_attention_count: int = Field(description="Findings on Home for this team, all kinds.")
    focus_count: int = Field(description="Default focus suggestions on Home, all kinds.")
    page: Page
    rows: list[SoftwareRow]


class MatrixInstance(StrictModel):
    instance_id: str
    display_name: str
    hosting_platform_id: str
    hosting_platform_name: str
    environment: str | None = None
    component_profile_id: str
    profile_shared_with: list[str]
    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand
    has_confirmed_update: bool
    rollup: ReportRollup  # support-ends bands and updates of the instance's installations
    updates: list[UpdateItem] = Field(default_factory=list[UpdateItem])  # D-37 hover list
    # The most-at-risk installation of each product, in sort-key order.
    software: list[EvaluatedInstallation]


class MatrixService(StrictModel):
    service_id: str
    display_name: str
    team_id: str
    team_name: str
    instances: list[MatrixInstance]


class ServiceMatrix(StrictModel):
    meta: SnapshotMeta
    services: list[MatrixService]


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


class HomeView(StrictModel):
    """Home (D-29, D-41): headline numbers, then Where to focus across platforms and
    services (one ordering, paged), then Needs attention as the full list of findings.
    The only page with these two lists; `kind` narrows the whole page."""

    meta: SnapshotMeta
    kind: Literal["platform", "service"] | None = None
    summary: list[SummaryCard]
    platform_rollup: ReportRollup
    service_rollup: ReportRollup
    installation_rollup: ReportRollup
    focus_all: bool = Field(description='"Show other rules": every rule, not only defaults.')
    focus_count: int = Field(description="Suggestions on view across all focus pages.")
    focus_page: Page = Field(description="Paging over records in Where to focus.")
    where_to_focus: list[FocusItem]
    needs_attention_count: int = Field(description="Findings across all records.")
    needs_attention: list[AttentionItem]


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


class ServiceDetail(StrictModel):
    meta: SnapshotMeta
    service: EvaluatedService
    findings: list[Finding]
    focus: list[FocusSuggestion]
    work: CompletedWorkRow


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
    sort: CompletedWorkSort
    rows: list[CompletedWorkRow]
