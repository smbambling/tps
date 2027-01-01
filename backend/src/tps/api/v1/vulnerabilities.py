from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_session
from tps.schemas.vulnerabilities import (
    CpeCandidates,
    VulnerabilitiesView,
    VulnerabilityRefreshRequest,
    VulnerabilityRun,
)
from tps.services import vulnerabilities

router = APIRouter(prefix="/vulnerabilities", tags=["vulnerabilities"])
SessionDep = Annotated[Session, Depends(get_session)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]


@router.get("", response_model=VulnerabilitiesView)
def view(
    session: SessionDep,
    current_user: UserDep,
    q: Annotated[str | None, Query(max_length=200)] = None,
    exploited: bool = False,
    critical: bool = False,
    outside: bool = False,
    where: Annotated[str | None, Query(max_length=300)] = None,
) -> VulnerabilitiesView:
    """D-89: one row per mapped product in scope, Not checked, the last run (with its
    progress while it runs), the window and the floor. D-90: each CVE's state per
    installation; `outside` adds the CVEs outside NVD's range. D-91 §5: `where`
    (`service:<id>`, `platform:<id>`, `hosts:<service id>`) narrows to one record's
    installations (422 for an unknown record)."""
    return vulnerabilities.view(
        session,
        current_user,
        q=q,
        exploited=exploited,
        critical=critical,
        outside=outside,
        where=where,
    )


@router.post("/refresh", response_model=VulnerabilityRun)
def refresh(
    session: SessionDep,
    current_user: UserDep,
    body: VulnerabilityRefreshRequest | None = None,
) -> VulnerabilityRun:
    """By hand only: read NVD for every mapped product in scope, or `product_ids` (422 for
    an empty list or a product out of scope; 409 while a run is going)."""
    ids = body.product_ids if body else None
    return vulnerabilities.refresh(session, current_user, ids)


@router.get("/cpe-candidates", response_model=CpeCandidates)
def cpe_candidates(
    session: SessionDep,
    product_id: Annotated[str, Query(max_length=200)],
    name: Annotated[str | None, Query(max_length=200)] = None,
) -> CpeCandidates:
    """Find: NVD's CPE dictionary searched by the product's name (or `name`, for a product
    being created); candidates to pick, nothing is set."""
    return vulnerabilities.cpe_candidates(session, product_id, name)
