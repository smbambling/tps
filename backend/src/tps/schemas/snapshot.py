"""Stored report snapshot: inventory evaluated against evidence on one assessment date."""

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from .common import (
    CurrencyBand,
    LifecycleStatus,
    StrictModel,
    SupportEndRule,
    SupportEndsBand,
    WorkFilter,
)
from .evidence import JiraWorkSummary
from .inventory import OperationalAssessment

# (lifecycle urgency, OS layer first, earliest support end, has update first, name)
SortKey = tuple[int, int, date, int, str]

InstallationKind = Literal["software", "runtime_dependency", "chart"]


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
    lifecycle_status: LifecycleStatus
    lifecycle_provider: str | None = None
    support_ends_band: SupportEndsBand
    support_end_date: date | None
    support_end_rule: SupportEndRule | None
    currency_band: CurrencyBand
    release_provider: str | None = None
    update_to: str | None = None  # set only when an update is confirmed (`15.2 → 15.20`)
    # Both scopes for display (D-31); the band still follows the product's update check.
    release_line: str | None = None  # e.g. "7.x"
    latest_in_line: str | None = None  # newer stable release in the line
    newest_stable: str | None = None  # newer stable release overall
    sort_key: SortKey


class RiskSummary(StrictModel):
    """Rollup of an owner's own installations (domain/evaluate.summarize_risk)."""

    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand
    earliest_support_end_date: date | None
    has_confirmed_update: bool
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


class EvaluatedInstance(RiskSummary):
    instance_id: str
    display_name: str
    hosting_platform_id: str
    hosting_platform_name: str
    environments: list[str]
    component_profile_id: str
    profile_shared_with: list[str]  # other instances using the same profile
    installations: list[EvaluatedInstallation]


class EvaluatedService(RiskSummary):
    service_id: str
    display_name: str
    team_id: str
    team_name: str
    jira_component: str | None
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


class ReportRollup(StrictModel):
    red_count: int = 0
    amber_count: int = 0
    green_count: int = 0
    gray_count: int = 0
    confirmed_update_count: int = 0


class BuildWarning(StrictModel):
    at: datetime
    message: str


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
