# Production image (the dev image is Dockerfile.dev). Dependencies and code are baked in;
# configuration comes from environment variables (O-3), DATABASE_URL first.
FROM python:3.14-slim AS build

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app
# Dependency layer: locked runtime dependencies only (no dev group).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
# The project itself, installed as a package (not editable).
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.14-slim

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN useradd --system --uid 10001 --no-create-home tps
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
# Alembic reads its scripts from here (`alembic upgrade head`, run before the app starts).
COPY alembic.ini ./
COPY alembic ./alembic

USER 10001
EXPOSE 8000
CMD ["uvicorn", "tps.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
