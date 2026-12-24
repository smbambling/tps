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


class Page(StrictModel):
    page: int
    page_size: int
    total: int


class PlatformsView(StrictModel):
    meta: SnapshotMeta
    platform_rollup: ReportRollup
    installation_rollup: ReportRollup
    needs_attention: list[AttentionItem]
    where_to_focus: list[FocusItem]
    page: Page
    rows: list[EvaluatedPlatform]


class ServicesView(StrictModel):
    meta: SnapshotMeta
    service_rollup: ReportRollup
    installation_rollup: ReportRollup
    needs_attention: list[AttentionItem]
    where_to_focus: list[FocusItem]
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
    installation_count: int
    most_at_risk: EvaluatedInstallation
    installations: list[SoftwareUsage]


class SoftwareView(StrictModel):
    meta: SnapshotMeta
    installation_rollup: ReportRollup
    needs_attention: list[AttentionItem]
    page: Page
    rows: list[SoftwareRow]


class MatrixColumn(StrictModel):
    product_id: str
    display_name: str


class MatrixInstance(StrictModel):
    instance_id: str
    display_name: str
    hosting_platform_id: str
    hosting_platform_name: str
    environments: list[str]
    component_profile_id: str
    profile_shared_with: list[str]
    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand
    has_confirmed_update: bool
    cells: dict[str, EvaluatedInstallation]  # product_id → most-at-risk installation


class MatrixService(StrictModel):
    service_id: str
    display_name: str
    team_id: str
    team_name: str
    instances: list[MatrixInstance]


class ServiceMatrix(StrictModel):
    meta: SnapshotMeta
    columns: list[MatrixColumn]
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


class CompletedWorkView(StrictModel):
    meta: SnapshotMeta
    work_type: WorkFilter
    sort: CompletedWorkSort
    rows: list[CompletedWorkRow]
