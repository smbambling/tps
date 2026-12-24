from datetime import date, datetime
from typing import Literal

from pydantic import Field

from .common import JiraWorkType, LifecycleStatus, StrictModel


class LifecycleEvidence(StrictModel):
    """One version line's lifecycle dates. The phase is derived on the assessment date
    (`domain/lifecycle.py`); `phase` is set only when a source states it without dates."""

    product_id: str
    version_line: str
    released_on: date | None = None
    maintenance_from: date | None = None  # endoflife eoas / RGS EOM
    support_end_date: date | None = None  # endoflife eol / RGS EOL
    extended_end_date: date | None = None  # endoflife eoes (counts only if purchased)
    phase: LifecycleStatus | None = None
    is_supported: bool | None = None
    provider_name: str  # display label, e.g. "endoflife.date"
    is_fallback: bool = False  # Kubernetes-upstream fallback (K3s/RKE2 only)
    source_url: str | None = None
    retrieved_at: datetime


class ReleaseEvidence(StrictModel):
    """One upstream release. Currency is compared in `domain/currency.py`."""

    product_id: str
    version: str
    released_on: date | None = None
    prerelease: bool = False
    provider_name: str
    source_url: str | None = None
    retrieved_at: datetime


class SourceResult(StrictModel):
    """Outcome of one catalog source during a refresh. A failure keeps prior evidence."""

    source: str  # the source reference, e.g. "endoflife:rhel"
    kind: Literal["lifecycle", "release"]
    product_ids: list[str]
    ok: bool
    item_count: int = Field(ge=0, default=0)
    message: str | None = None
    advisory: str | None = None  # e.g. endoflife.date also lists this product


class RefreshRun(StrictModel):
    run_id: str
    started_at: datetime
    finished_at: datetime
    created_by: str
    results: list[SourceResult] = Field(default_factory=list)
    failed_count: int = Field(ge=0, default=0)
    advisory_count: int = Field(ge=0, default=0)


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


class ProviderOption(StrictModel):
    """A selectable evidence provider for the catalog editor (from `domain/sources.SPECS`)."""

    provider: str
    label: str
    kinds: list[Literal["lifecycle", "release"]]
    takes_key: bool
    key_hint: str
