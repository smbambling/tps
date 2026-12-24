# Technology Portfolio & Strategy (TPS)

## Purpose
Assesses technology risk, operational strain, and improvement priorities across platforms, services, and software by combining lifecycle/release evidence, explicit operational assessments, and deduplicated Jira work data. Highlights support runway, knowledge concentration, coverage gaps, and maintenance-versus-delivery tradeoffs—strictly distinguishing recorded participation from assessed proficiency and never treating ticket volume as labor, capacity, or required staffing.


## Tech Stack & Deployment
- **Backend:** Python 3.14 (`requires-python = ">=3.13"`), FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic (`backend/`).
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, shadcn/ui (`frontend/`).
- **Database:** SQLite (`sqlite:///./local.db`) for local development; PostgreSQL 17 container (`DATABASE_URL`) in production.
- **Containers:** Decoupled app container (`Dockerfile`) + separate Postgres container (`docker-compose.yml`).

## Essential Commands
- Backend dev server: `cd backend && uvicorn tps.main:app --reload`
- Frontend dev server: `cd frontend && npm run dev`
- Backend test suite: `cd backend && pytest`
- Frontend test suite: `cd frontend && npm test`
- Rebuild local SQLite seed: `cd backend && python scripts/seed_dev_db.py`
- Run DB migrations: `cd backend && alembic upgrade head`

## Non-Negotiable Architecture Rules
1. **Four-Tier Boundary:** Keep Authored Inventory (`schemas/inventory.py`), Imported Evidence (`schemas/evidence.py`), Draft Changesets (`schemas/changesets.py`), and Derived Snapshots (`schemas/snapshot.py`) strictly separated in schemas, DB tables, and write paths.
2. **No Legacy Compatibility Bloat:** Do not reintroduce numeric `risk_score`, dual `chart_versions` maps, or single-instance root service fields. Legacy YAML migration belongs exclusively in `backend/scripts/import_legacy_yaml.py`.
3. **Centralized Policy:** All `Red`/`Amber`/`Green`/`Gray` deadline rules, ranking, and rollups live exclusively in `backend/src/tps/domain/policy.py`. Never duplicate date or risk math in TypeScript.
4. **Reviewed Mutations Only:** All inventory edits must pass through `DraftChangeset -> Validate -> FieldDiff & ImpactWarning Preview -> Revision Check -> Atomic Apply -> Snapshot Rebuild`.
5. **Auth Readiness:** Resolve user identity exclusively via `backend/src/tps/auth.py:get_current_user` and populate `created_by`/`updated_by` on every write.
6. **Files to Avoid Editing Manually:** `backend/alembic/versions/*`, `data/dev_seed.db`, and generated output in `dist/`.
