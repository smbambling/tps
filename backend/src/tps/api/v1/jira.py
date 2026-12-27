from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.schemas.changesets import ChangePreview, SaveResult
from tps.schemas.jira import (
    JiraDrivers,
    JiraDriversChange,
    JiraGuide,
    JiraImport,
    JiraImportReport,
    JiraProjects,
    JiraProjectsChange,
    JiraStatus,
    JiraUploadBatch,
)
from tps.services import jira

router = APIRouter(prefix="/jira", tags=["jira"])
SessionDep = Annotated[Session, Depends(get_session)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]


@router.post("/imports/preview", response_model=JiraImportReport)
def preview_import(upload: JiraUploadBatch, session: SessionDep) -> JiraImportReport:
    """Parse and report; nothing is written."""
    return jira.preview_import(session, upload)


@router.post("/imports", response_model=JiraImport)
def run_import(upload: JiraUploadBatch, session: SessionDep, current_user: UserDep) -> JiraImport:
    """Upsert tickets by key, then rebuild the snapshot."""
    return jira.run_import(session, upload, current_user)


@router.get("/imports", response_model=list[JiraImport])
def list_imports(session: SessionDep) -> list[JiraImport]:
    return jira.list_imports(session)


@router.get("/status", response_model=JiraStatus)
def status(session: SessionDep) -> JiraStatus:
    return jira.status(session)


@router.get("/drivers", response_model=JiraDrivers)
def get_drivers(session: SessionDep) -> JiraDrivers:
    return jira.drivers(session)


@router.post("/drivers/preview", response_model=ChangePreview)
def preview_drivers(change: JiraDriversChange, session: SessionDep) -> ChangePreview:
    return jira.drivers_preview(session, change)


@router.post("/drivers/save", response_model=SaveResult)
def save_drivers(
    change: JiraDriversChange, session: SessionDep, current_user: UserDep
) -> SaveResult:
    return jira.drivers_save(session, change, current_user)


@router.get("/projects", response_model=JiraProjects)
def get_projects(session: SessionDep) -> JiraProjects:
    return jira.projects(session)


@router.post("/projects/preview", response_model=ChangePreview)
def preview_projects(change: JiraProjectsChange, session: SessionDep) -> ChangePreview:
    return jira.projects_preview(session, change)


@router.post("/projects/save", response_model=SaveResult)
def save_projects(
    change: JiraProjectsChange, session: SessionDep, current_user: UserDep
) -> SaveResult:
    return jira.projects_save(session, change, current_user)


@router.get("/guide", response_model=JiraGuide)
def guide(session: SessionDep, current_user: UserDep) -> JiraGuide:
    """What Jira must have and every query to run, built from TPS data (D-50)."""
    return jira.guide(session, current_user)
