from datetime import date, datetime
from typing import Optional
from .common import RunwayBand, StrictModel
from .evidence import JiraWorkSummary
from .inventory import OperationalAssessment


class EvaluatedInstallation(StrictModel):
    installation_id: str
    product_id: str
    product_display_name: str
    recorded_version: Optional[str]
    provenance: str
    evidence_validity: str
    owner_chart_installation_id: Optional[str]
    runway_band: RunwayBand
    eol_date: Optional[date]
    update_available: Optional[bool]
    latest_version: Optional[str]
    sort_key: tuple[int, int, str, int]


class EvaluatedPlatform(StrictModel):
    platform_id: str
    display_name: str
    platform_model: str
    team_name: str
    worst_runway_band: RunwayBand
    earliest_eol_date: Optional[date]
    has_confirmed_update: bool
    unknown_evidence_count: int
    installations: list[EvaluatedInstallation]
    assessment: OperationalAssessment
    jira_summary: Optional[JiraWorkSummary]
    sort_key: tuple[int, int, str, int]


class ReportRollup(StrictModel):
    red_count: int
    amber_count: int
    green_count: int
    gray_unknown_count: int


class ReportSnapshot(StrictModel):
    snapshot_id: str
    assessment_date: date
    generated_at: datetime
    build_warnings: list[str] = Field(default_factory=list)
    platform_rollup: ReportRollup
    installation_rollup: ReportRollup
    platforms: list[EvaluatedPlatform]
