"""Risk acceptance (D-96): a team's decision to accept one or more findings until a date.

A decision, not evidence: it never changes a finding, band, rule, order or count. States,
placement and counts are computed in `domain/acceptances.py` when read, never stored.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import ConfigDict, Field

from .common import FindingCode, StrictModel, SupportEndsBand

RecordKind = Literal["platform", "service"]  # as `report.RecordKind` (D-73)
AcceptanceState = Literal["active", "ended", "closed"]
# Support findings (support ended, EOL, ends soon, Extended) or a Likely unsupported line.
FindingType = Literal["support", "likely_unsupported"]
# What a covered finding read when it was ticked: a finding code, or `likely_unsupported`.
AcceptedAs = FindingCode | Literal["likely_unsupported"]


class FindingKey(StrictModel):
    """A covered finding: record, finding type and the product's release line ("CentOS 7 on
    irrd.sea"), never the finding code, so Ends soon turning Support ended stays covered."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)

    record_kind: RecordKind
    record_id: str = Field(min_length=1, max_length=200)
    finding_type: FindingType
    product_id: str = Field(min_length=1, max_length=200)
    line: str = Field(default="", max_length=200, description='"7"; blank without a version.')


class RiskAcceptanceDraft(StrictModel):
    """The `/changes/preview` payload for target `risk_acceptance`."""

    acceptance_id: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=4000)
    accepted_until: date
    findings: list[FindingKey] = Field(max_length=500)


class StoredFinding(StrictModel):
    """A covered finding as saved: its key, what it read then, and its names then (shown
    once the finding or its record is gone)."""

    key: FindingKey
    accepted_as: AcceptedAs
    record_name: str
    label: str = Field(description='"CentOS 7.9": product and version as the chips name it.')


class HistoryEntry(StrictModel):
    """One earlier version of an acceptance, kept by the save that replaced it."""

    revision: int
    accepted_until: date
    reason: str
    findings: list[StoredFinding]
    saved_by: str
    saved_at: datetime


class StoredAcceptance(StrictModel):
    acceptance_id: str
    name: str
    reason: str
    accepted_until: date
    revision: int
    created_by: str
    created_at: datetime
    updated_by: str
    updated_at: datetime
    findings: list[StoredFinding]
    history: list[HistoryEntry] = Field(default_factory=list)


class AcceptableFinding(StrictModel):
    """A finding in the snapshot that an acceptance can cover (the create steps' checkboxes)."""

    key: FindingKey
    code: AcceptedAs
    record_name: str
    team_id: str | None
    label: str = Field(description='"CentOS 7.9".')
    text: str = Field(description="The finding's sentence, as the chips' hover reads it.")
    support_ends_band: SupportEndsBand | None
    support_end_date: date | None
    accepted_by: list[str] = Field(
        default_factory=list, description="Acceptances (not Closed) already covering it, by name."
    )


class AcceptanceFinding(StrictModel):
    """A covered finding on the editor's Findings tab."""

    key: FindingKey
    record_name: str
    label: str
    present: bool = Field(description="False: No longer needed (the finding is gone).")
    code: AcceptedAs | None = Field(description="What it reads now; None once gone.")
    accepted_as: AcceptedAs
    text: str = Field(
        description='"CentOS 7.9 on IRRD-SEA: Support ended (2024-06-30)", or "… No longer needed".'
    )
    accepted_while: str | None = Field(
        description='"accepted while Ends soon" when it reads differently now.'
    )


class HistoryView(StrictModel):
    revision: int
    accepted_until: date
    reason: str
    findings: list[str] = Field(description="Each covered finding's label with its record.")
    saved_by: str
    saved_at: datetime


class AcceptanceSummary(StrictModel):
    acceptance_id: str
    name: str
    reason: str
    accepted_until: date
    state: AcceptanceState
    text: str = Field(description='"Accepted until 2027-06-30", "Acceptance ended …", "Closed".')
    finding_count: int = Field(description="Covered findings, present or not.")
    present_count: int = Field(description="Covered findings still in the snapshot.")
    no_longer_needed_count: int
    record_count: int = Field(description="Records with a covered finding still present.")
    team_ids: list[str] = Field(
        description="Teams of the covered records, as the snapshot has them."
    )
    renewals: int = Field(description="Saves that moved the end date later.")
    first_accepted: date
    created_by: str
    updated_by: str
    updated_at: datetime
    revision: int


class AcceptanceStateCount(StrictModel):
    state: AcceptanceState
    count: int


class RowAcceptance(StrictModel):
    """Where to focus: an acceptance covering a finding on the row (D-96); display only."""

    acceptance_id: str
    name: str
    reason: str
    accepted_until: date
    state: Literal["active", "ended"]
    text: str = Field(description='"Accepted until 2027-06-30" or "Acceptance ended 2027-06-30".')
    created_by: str
    updated_by: str
    renewals: int
    first_accepted: date
    record_ids: list[str] = Field(description="The row's records it covers (a fold's members).")
    covered: list[str] = Field(
        description='This row\'s covered findings: "CentOS 7.9 (accepted while Ends soon)".'
    )
    others: list[str] = Field(description="Its other covered findings still present, elsewhere.")


class AcceptedColumn(StrictModel):
    key: str = Field(description='`ended`, "2027-Q1", or `later`.')
    label: str = Field(description='"Ended", "Q1", "Q1 2028", "2028+".')


class AcceptedRiskRow(StrictModel):
    acceptance_id: str
    name: str
    accepted_until: date
    state: Literal["active", "ended"]
    column_key: str
    text: str
    present_count: int
    record_count: int


class AcceptedRiskPanel(StrictModel):
    """Priorities' Accepted risk panel: Ended, the Support roadmap's four quarters (D-94),
    then later; one row per acceptance not Closed, placed by its end date."""

    columns: list[AcceptedColumn]
    rows: list[AcceptedRiskRow] = Field(description="Ended first, then by end date, then name.")
    active_count: int
    ended_count: int
