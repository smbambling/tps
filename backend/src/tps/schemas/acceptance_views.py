"""Risk acceptance pages' responses (D-96): each carries the snapshot's meta."""

from pydantic import Field

from .acceptances import (
    AcceptableFinding,
    AcceptanceFinding,
    AcceptanceState,
    AcceptanceStateCount,
    AcceptanceSummary,
    HistoryView,
)
from .common import StrictModel
from .report import SnapshotMeta


class AcceptableFindings(StrictModel):
    """`GET /acceptances/findings`: each asked record's findings an acceptance can cover."""

    meta: SnapshotMeta
    findings: list[AcceptableFinding]
    unknown: list[str] = Field(description='Asked records not in the snapshot ("platform:x").')


class AcceptanceDetail(AcceptanceSummary):
    """`GET /acceptances/{id}`: Details, Findings and History."""

    meta: SnapshotMeta
    findings: list[AcceptanceFinding]
    history: list[HistoryView] = Field(description="Earlier versions, newest first.")


class AcceptanceList(StrictModel):
    """`GET /acceptances`: the Manage page (search, State, team)."""

    meta: SnapshotMeta
    q: str
    state: AcceptanceState | None
    team_id: str | None
    total: int = Field(description="Acceptances for the team before the search and State.")
    states: list[AcceptanceStateCount] = Field(description="Counts after the search, per state.")
    items: list[AcceptanceSummary]
