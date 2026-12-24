from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.domain import report
from tps.reporting import snapshot_builder
from tps.schemas.common import LABELS, WorkFilter
from tps.schemas.report import (
    CompletedWorkSort,
    CompletedWorkView,
    PlatformsView,
    ServiceMatrix,
    ServicesView,
    SnapshotMeta,
    SoftwareView,
)
from tps.schemas.snapshot import ReportSnapshot

router = APIRouter(tags=["report"])
SessionDep = Annotated[Session, Depends(get_session)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]
TeamQ = Annotated[str | None, Query()]
PageQ = Annotated[int, Query(ge=1)]
PageSizeQ = Annotated[int, Query(ge=1, le=200)]


def _snapshot(session: SessionDep, user: UserDep) -> ReportSnapshot:
    # Reads may build a missing or out-of-date snapshot (a derived cache).
    return snapshot_builder.current(session, user)


SnapshotDep = Annotated[ReportSnapshot, Depends(_snapshot)]


@router.get("/report/status", response_model=SnapshotMeta)
def status(snap: SnapshotDep) -> SnapshotMeta:
    return report.meta(snap)


@router.post("/report/rebuild", response_model=SnapshotMeta)
def rebuild(session: SessionDep, current_user: UserDep) -> SnapshotMeta:
    snapshot_builder.rebuild(session, current_user)
    return report.meta(snapshot_builder.current(session, current_user))


@router.get("/report/overview/platforms", response_model=PlatformsView)
def overview_platforms(
    snap: SnapshotDep,
    team_id: TeamQ = None,
    page: PageQ = 1,
    page_size: PageSizeQ = report.DEFAULT_PAGE_SIZE,
) -> PlatformsView:
    return report.platforms_view(snap, team_id=team_id, page=page, page_size=page_size)


@router.get("/report/overview/services", response_model=ServicesView)
def overview_services(
    snap: SnapshotDep,
    team_id: TeamQ = None,
    page: PageQ = 1,
    page_size: PageSizeQ = report.DEFAULT_PAGE_SIZE,
) -> ServicesView:
    return report.services_view(snap, team_id=team_id, page=page, page_size=page_size)


@router.get("/report/overview/software", response_model=SoftwareView)
def overview_software(
    snap: SnapshotDep,
    team_id: TeamQ = None,
    page: PageQ = 1,
    page_size: PageSizeQ = report.DEFAULT_PAGE_SIZE,
) -> SoftwareView:
    return report.software_view(snap, team_id=team_id, page=page, page_size=page_size)


@router.get("/report/service-matrix", response_model=ServiceMatrix)
def service_matrix(snap: SnapshotDep, team_id: TeamQ = None) -> ServiceMatrix:
    return report.service_matrix(snap, team_id=team_id)


@router.get("/report/completed-work", response_model=CompletedWorkView)
def completed_work(
    snap: SnapshotDep,
    q: Annotated[str, Query(max_length=200)] = "",
    sort: CompletedWorkSort = "most_tickets",
    work_type: WorkFilter = WorkFilter.ALL,
    team_id: TeamQ = None,
) -> CompletedWorkView:
    return report.completed_work(snap, q=q, sort=sort, work_type=work_type, team_id=team_id)


@router.get("/labels")
def labels() -> dict[str, dict[str, str]]:
    return {enum.__name__: dict(values) for enum, values in LABELS.items()}
