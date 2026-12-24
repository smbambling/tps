# Backend (`backend/`)

## Layers
- **`schemas/`**: Pydantic v2 models (`extra="forbid"`). APIs and services exchange only these models.
- **`domain/`**: pure functions.
  - No imports from `fastapi`, `sqlalchemy`, or `httpx`, and no I/O.
  - Unit-test them with plain model instances.
- **`providers/`, `importers/`**: external adapters.
  - Normalize all vendor data into evidence schemas before returning it.
- **`services/`**: own transactions, revision checks, audit fields, and triggering snapshot rebuilds.
- **`api/v1/`**: thin routers.
  - Every mutating endpoint takes `current_user = Depends(get_current_user)`.

## Snapshot
- `reporting/snapshot_builder.py` evaluates inventory plus evidence using `domain/` and stores a `ReportSnapshot`.
- If a rebuild fails after a valid save:
  - Keep the previous snapshot.
  - Add a `build_warnings` entry.
  - Never roll back the user's save.

## Database
- Use SQLAlchemy 2.0 ORM constructs only; no raw SQL strings in application code.
- Postgres-specific types (e.g. `JSONB`) are allowed.
