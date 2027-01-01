from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from tps.db.session import get_session
from tps.schemas.common import PackageType, PlatformCategory
from tps.schemas.images import ComposeRead, ComposeRequest
from tps.schemas.inventory import Platform, Service, SoftwareProduct, Team
from tps.services import images, inventory

router = APIRouter(tags=["inventory"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/teams", response_model=list[Team])
def list_teams(session: SessionDep) -> list[Team]:
    return inventory.list_records(session, "team")


@router.get("/teams/{team_id}", response_model=Team)
def get_team(team_id: str, session: SessionDep) -> Team:
    return inventory.get_record(session, "team", team_id)


@router.get("/products", response_model=list[SoftwareProduct])
def list_products(session: SessionDep) -> list[SoftwareProduct]:
    return inventory.list_records(session, "software_product")


@router.get("/products/{product_id}", response_model=SoftwareProduct)
def get_product(product_id: str, session: SessionDep) -> SoftwareProduct:
    return inventory.get_record(session, "software_product", product_id)


@router.get("/platforms", response_model=list[Platform])
def list_platforms(session: SessionDep) -> list[Platform]:
    return inventory.list_records(session, "platform")


@router.get("/platforms/{platform_id}", response_model=Platform)
def get_platform(platform_id: str, session: SessionDep) -> Platform:
    return inventory.get_record(session, "platform", platform_id)


@router.get("/services", response_model=list[Service])
def list_services(session: SessionDep) -> list[Service]:
    return inventory.list_records(session, "service")


@router.post("/services/compose", response_model=ComposeRead)
def read_compose(req: ComposeRequest, session: SessionDep) -> ComposeRead:
    """Read-only (D-74): each service of a pasted or uploaded compose file as a container to
    tick. Nothing is pulled, built or run, and the text is not kept."""
    return images.read_compose(session, req)


@router.get("/services/{service_id}", response_model=Service)
def get_service(service_id: str, session: SessionDep) -> Service:
    return inventory.get_record(session, "service", service_id)


@router.get("/ids/suggest")
def suggest_id(
    session: SessionDep,
    kind: Literal[
        "platform",
        "instance",
        "profile",
        "service",
        "software_product",
        "team",
        "jira_component",
        "chart_installation",
        "risk_acceptance",
    ],
    name: Annotated[str, Query(min_length=1)],
    category: PlatformCategory | None = None,
    package_type: PackageType | None = None,
) -> dict[str, str]:
    try:
        return {"id": inventory.suggest_id(session, kind, name, category, package_type)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
