from datetime import date, datetime
from typing import Literal, Optional
from .common import ComparisonScope, StrictModel


class LifecycleEvidence(StrictModel):
    product_id: str
    version_line: str
    is_supported: Optional[bool] = None
    eol_date: Optional[date] = None
    provider_name: str
    source_url: Optional[str] = None
    retrieved_at: datetime


class ReleaseCurrencyEvidence(StrictModel):
    product_id: str
    recorded_version: str
    comparison_scope: ComparisonScope
    latest_version: Optional[str] = None
    update_available: Optional[bool] = None
    provider_name: str
    source_url: Optional[str] = None
    retrieved_at: datetime


class JiraWorkSummary(StrictModel):
    boundary_type: Literal["service", "platform"]
    boundary_id: str
    reporting_period: str
    feature_count: int = Field(ge=0)
    maintenance_count: int = Field(ge=0)
    unplanned_count: int = Field(ge=0)
    unique_participants: list[str] = Field(default_factory=list)
    is_shared_attribution: bool = False
    retrieved_at: datetime
