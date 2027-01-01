from fastapi import APIRouter

from tps.api.v1.report import SessionDep, SnapshotDep
from tps.domain import catalog
from tps.schemas.evidence import CatalogEntry
from tps.services import evidence, inventory

router = APIRouter(tags=["catalog"])


@router.get("/catalog/summary", response_model=list[CatalogEntry])
def summary(session: SessionDep, snap: SnapshotDep) -> list[CatalogEntry]:
    """Catalog list rows: sources, usage and the last refresh outcome per product."""
    products = inventory.list_records(session, "software_product")
    run = evidence.last_run(session)
    return catalog.summary(products, snap, run, evidence.kept(session, run, products))
