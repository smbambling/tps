# Backend Guidelines (`backend/`)

## Strict Layer Boundaries
- `schemas/`: Canonical Pydantic v2 models (`extra="forbid"`). All internal services and API endpoints communicate via these models.
- `domain/`: Pure Python functions. **Zero imports** from `fastapi`, `sqlalchemy`, `httpx`, or filesystem I/O. Every function must be unit-testable with plain Pydantic instances.
- `providers/` & `importers/`: External data adapters. Must normalize vendor-specific payloads into `LifecycleEvidence`, `ReleaseCurrencyEvidence`, or `JiraWorkSummary` before returning.
- `services/`: Manage SQLAlchemy transactions, revision checks, audit history, and snapshot rebuild triggers.
- `api/v1/`: Thin FastAPI routers. Inject `current_user: CurrentUser = Depends(get_current_user)` on all mutating endpoints.

## Reporting & Offline Guarantee
- `reporting/snapshot_builder.py` evaluates active inventory + evidence using `domain/policy.py` and persists an immutable `ReportSnapshot`.
- `reporting/offline_renderer.py` writes a self-contained `dist/report.html` embedding the snapshot JSON and inline CSS/JS. Opening `dist/report.html` directly from disk must work with zero network requests, Node.js, or running backend.
- If a snapshot rebuild fails after a changeset is applied, preserve the previous valid snapshot and attach a `build_warnings` entry rather than rolling back a valid user save.
