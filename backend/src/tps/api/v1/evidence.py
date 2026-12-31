from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.domain import sources
from tps.providers.base import ProviderError
from tps.schemas.evidence import (
    EndoflifeMatch,
    FindSourcesRequest,
    FindSourcesResult,
    ProviderOption,
    RefreshRequest,
    RefreshRun,
    SourceCheck,
    SourceCheckRequest,
)
from tps.services import evidence

router = APIRouter(prefix="/evidence", tags=["evidence"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/refresh", response_model=RefreshRun)
def refresh(
    session: SessionDep,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    body: RefreshRequest | None = None,
) -> RefreshRun:
    """Manual only (O-2): fetch every configured source, then rebuild the snapshot. M71: a
    body naming `product_ids` refreshes only those products (422 for one not in the catalog)."""
    return evidence.refresh(session, current_user, body.product_ids if body else None)


@router.get("/status", response_model=RefreshRun | None)
def status(session: SessionDep) -> RefreshRun | None:
    return evidence.last_run(session)


@router.get("/providers", response_model=list[ProviderOption])
def providers() -> list[ProviderOption]:
    return sources.provider_options()


@router.get("/endoflife/search", response_model=list[EndoflifeMatch])
def endoflife_search(q: Annotated[str, Query(max_length=100)] = "") -> list[EndoflifeMatch]:
    """endoflife.date products matching a name, for the catalog editor."""
    try:
        return evidence.search_endoflife(q)
    except ProviderError as exc:
        raise HTTPException(502, f"endoflife.date product list unavailable: {exc}") from exc


@router.post("/check", response_model=SourceCheck)
def check(body: SourceCheckRequest) -> SourceCheck:
    """Fetch one source of an (unsaved) product now and summarise it; nothing is stored."""
    return evidence.check_source(body.draft, body.kind)


@router.post("/find-sources", response_model=FindSourcesResult)
def find_sources(body: FindSourcesRequest) -> FindSourcesResult:
    """Suggest sources for an (unsaved) product, ranked (D-34); nothing is set or stored."""
    return evidence.find_source_candidates(body.draft)
