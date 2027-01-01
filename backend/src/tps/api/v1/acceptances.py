"""Risk acceptances (D-96): reads. Edits go through `/changes/preview` and `/changes/save`
with target `risk_acceptance`."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.reporting import snapshot_builder
from tps.schemas.acceptance_views import AcceptableFindings, AcceptanceDetail, AcceptanceList
from tps.schemas.acceptances import AcceptanceState
from tps.schemas.snapshot import ReportSnapshot
from tps.services import acceptances

router = APIRouter(prefix="/acceptances", tags=["acceptances"])
SessionDep = Annotated[Session, Depends(get_session)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]


def _snapshot(session: SessionDep, user: UserDep) -> ReportSnapshot:
    # Reads may build a missing or out-of-date snapshot (a derived cache).
    return snapshot_builder.current(session, user)


SnapshotDep = Annotated[ReportSnapshot, Depends(_snapshot)]


@router.get("", response_model=AcceptanceList)
def list_acceptances(
    session: SessionDep,
    snap: SnapshotDep,
    q: Annotated[str, Query(max_length=200)] = "",
    state: AcceptanceState | None = None,
    team_id: str | None = None,
) -> AcceptanceList:
    """The Manage page: search (name, reason, records, findings), State, team (the
    acceptances covering any of its records)."""
    return acceptances.listing(session, snap, q=q, state=state, team_id=team_id)


@router.get("/findings", response_model=AcceptableFindings)
def acceptable_findings(
    session: SessionDep,
    snap: SnapshotDep,
    record: Annotated[list[str], Query(min_length=1, max_length=200)],
) -> AcceptableFindings:
    """The findings the asked records can accept (the create steps): `record=platform:x`,
    repeated for a folded row's members."""
    asked: list[tuple[str, str]] = []
    for r in record:
        kind, _, rid = r.partition(":")
        if kind not in ("platform", "service") or not rid:
            raise HTTPException(status_code=422, detail=f"Not a record: {r!r}")
        asked.append((kind, rid))
    return acceptances.findings_for(session, snap, asked)


@router.get("/{acceptance_id}", response_model=AcceptanceDetail)
def get_acceptance(acceptance_id: str, session: SessionDep, snap: SnapshotDep) -> AcceptanceDetail:
    return acceptances.detail(session, snap, acceptance_id)
