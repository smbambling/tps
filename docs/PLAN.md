# Build Plan

Rules for working through this plan:
- One milestone per session; start each with plan mode.
- Check off items as they're done.
- At the end of each milestone, the user runs the full test suite.

## Milestone wrap-up (run at the end of every milestone)
1. Check the change with data, then save the dev data:
   ```
   docker compose up -d
   open http://localhost:5173
   scripts/db_dump.sh
   ```
2. Full test suite, typecheck and lint (report only failures):
   ```
   docker compose exec backend pytest
   docker compose exec backend ruff check src ../tests/backend
   docker compose exec backend ruff format --check src ../tests/backend
   docker compose exec frontend npm test
   docker compose exec frontend npx tsc -b
   docker compose exec frontend npm run lint
   ```
3. Commit the milestone:
   ```
   git add -A
   git commit -m "adding Mn milestone commits"
   ```
4. Start a new session with: `Start Mn+1 from docs/PLAN.md`

## M0: Dev environment
- [x] `git init`, then commit the baseline
- [x] `docker-compose.yml` with three services: `db` (postgres:17), `backend` (python:3.14 + uv, source mounted, uvicorn --reload), `frontend` (node LTS, Vite dev server)
- [x] `backend/Dockerfile.dev`, `uv.lock`, `ruff` config, pytest `addopts = -q --tb=short`
- [x] Minimal `tps.main:app` with a `/health` endpoint; `auth.py:get_current_user` returning a fixed local user
- [x] Scaffold the Vite + React + TS + Tailwind + shadcn frontend
- [x] `scripts/db_dump.sh` / `db_restore.sh` (plain SQL, data only)

## M1: Schemas & policy (pure Python, test-first)
- [x] Rewrite the schemas to match D-5, D-7, D-8, D-10, D-11 (fixes the missing `Field` imports)
- [x] Propose per-dimension assessment scales (O-4) and get user approval
- [x] `domain/policy.py`, with tests from table-driven cases in SPEC §5:
  - lifecycle status
  - support-ends band
  - currency band
  - K3s/RKE2 earliest-date rule
  - sort keys for installations and platforms
  - rollups
- [x] `domain/ids.py`: generate IDs from names, with category suffixes
- [x] `domain/jira.py`: deduplicate per ticket, attribution to shared vs instance

## M2: Database & inventory API
- [x] SQLAlchemy models + first Alembic migration
- [x] CRUD services with a revision check (409), audit fields, and safe removal rules
- [x] Preview endpoint (field diffs + impact warnings) and save endpoint; shared-profile choice

## M3: Snapshot & report API
- [x] `snapshot_builder`, with a failed rebuild keeping the previous snapshot plus a warning
- [x] Endpoints for Overview (Platforms / Services / Software + Needs attention), Service matrix, and Completed work

## M4: Frontend
- [x] App shell, nav with the rebuild control at lower left, `usePreservedViewState`
- [x] Overview tabs, Service matrix, Completed work (search, sort, filters)
- [x] Editors: platform, service + instance picker, duplicate, teams, catalog, review/save, removal, 409 reload

## M5: Evidence providers
- [x] endoflife.date, Rancher Government, K3s/RKE2 channels, GitHub/GitLab releases, Helm repo index
- [x] Manual lifecycle evidence, Kubernetes-upstream fallback, extended-support opt-in (D-25)
- [x] "Refresh evidence" button (manual only)

## M6: Jira & Helm
- [x] Jira CSV upload (per `docs/JIRA.md`), upsert by key, report of unattributable rows, editable Drivers list that warns on unknown values
- [x] Helm exact-chart discovery, imports, provenance, staleness, explicit adoption UI

## M7: "Where to focus"
- [ ] Deterministic suggestion rules in `domain/`, each citing the facts that triggered it, plus the UI section
