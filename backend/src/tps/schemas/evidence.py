from datetime import date, datetime
from typing import Literal

from pydantic import Field

from .common import ComparisonScope, JiraWorkType, LifecycleStatus, StrictModel


class LifecycleEvidence(StrictModel):
    product_id: str
    version_line: str
    phase: LifecycleStatus | None = None
    is_supported: bool | None = None
    support_end_date: date | None = None
    provider_name: str
    source_url: str | None = None
    retrieved_at: datetime


class ReleaseCurrencyEvidence(StrictModel):
    product_id: str
    recorded_version: str
    comparison_scope: ComparisonScope
    latest_version: str | None = None
    update_available: bool | None = None
    provider_name: str
    source_url: str | None = None
    retrieved_at: datetime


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
