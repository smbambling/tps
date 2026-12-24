from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from tps.api.v1 import changes, inventory, report
from tps.services.errors import ServiceError

app = FastAPI(title="TPS")

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(inventory.router)
api_v1.include_router(changes.router)
api_v1.include_router(report.router)
app.include_router(api_v1)


@app.exception_handler(ServiceError)
def service_error(_: Request, exc: ServiceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail()})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
