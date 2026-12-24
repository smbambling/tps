from datetime import date, datetime

from pydantic import Field

from .common import (
    CurrencyBand,
    LifecycleStatus,
    StrictModel,
    SupportEndRule,
    SupportEndsBand,
)
from .evidence import JiraWorkSummary
from .inventory import OperationalAssessment

# (lifecycle urgency, OS layer first, earliest support end, has update first, name)
SortKey = tuple[int, int, date, int, str]


class EvaluatedInstallation(StrictModel):
    installation_id: str
    product_id: str
    product_display_name: str
    recorded_version: str | None
    provenance: str
    evidence_validity: str
    owner_chart_installation_id: str | None
    is_os_layer: bool
    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand
    support_end_date: date | None
    support_end_rule: SupportEndRule | None
    currency_band: CurrencyBand
    latest_version: str | None
    sort_key: SortKey


class EvaluatedPlatform(StrictModel):
    platform_id: str
    display_name: str
    category: str
    platform_model: str
    team_name: str
    lifecycle_status: LifecycleStatus
    support_ends_band: SupportEndsBand
    earliest_support_end_date: date | None
    has_confirmed_update: bool
    unknown_evidence_count: int
    installations: list[EvaluatedInstallation]
    assessment: OperationalAssessment
    jira_summary: JiraWorkSummary | None
    sort_key: SortKey


class ReportRollup(StrictModel):
    red_count: int = 0
    amber_count: int = 0
    green_count: int = 0
    gray_count: int = 0
    confirmed_update_count: int = 0


class ReportSnapshot(StrictModel):
    snapshot_id: str
    assessment_date: date
    generated_at: datetime
    build_warnings: list[str] = Field(default_factory=list)
    platform_rollup: ReportRollup
    installation_rollup: ReportRollup
    platforms: list[EvaluatedPlatform]
