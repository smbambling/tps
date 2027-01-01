from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from tps.api.v1 import (
    acceptances,
    catalog,
    changes,
    evidence,
    helm,
    images,
    inventory,
    jira,
    report,
    settings,
    vulnerabilities,
)
from tps.services.errors import ServiceError

app = FastAPI(title="TPS")

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(inventory.router)
api_v1.include_router(changes.router)
api_v1.include_router(report.router)
api_v1.include_router(evidence.router)
api_v1.include_router(jira.router)
api_v1.include_router(helm.router)
api_v1.include_router(images.router)
api_v1.include_router(catalog.router)
api_v1.include_router(settings.router)
api_v1.include_router(vulnerabilities.router)
api_v1.include_router(acceptances.router)
app.include_router(api_v1)


@app.exception_handler(ServiceError)
def service_error(_: Request, exc: ServiceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail()})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
