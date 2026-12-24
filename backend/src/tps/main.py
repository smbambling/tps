from fastapi import APIRouter, FastAPI

app = FastAPI(title="TPS")

api_v1 = APIRouter(prefix="/api/v1")
app.include_router(api_v1)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
