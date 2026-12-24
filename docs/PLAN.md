# Build Plan

Rules for working through this plan:
- One milestone per session; start each with plan mode.
- Check off items as they're done.
- At the end of each milestone, the user runs the full test suite.

## M0: Dev environment
- [ ] `git init`, then commit the baseline
- [ ] `docker-compose.yml` with three services: `db` (postgres:17), `backend` (python:3.14 + uv, source mounted, uvicorn --reload), `frontend` (node LTS, Vite dev server)
- [ ] `backend/Dockerfile.dev`, `uv.lock`, `ruff` config, pytest `addopts = -q --tb=short`
- [ ] Minimal `tps.main:app` with a `/health` endpoint; `auth.py:get_current_user` returning a fixed local user
- [ ] Scaffold the Vite + React + TS + Tailwind + shadcn frontend
- [ ] `scripts/db_dump.sh` / `db_restore.sh` (plain SQL, data only)

## M1: Schemas & policy (pure Python, test-first)
- [ ] Rewrite the schemas to match D-5, D-7, D-8, D-10, D-11 (fixes the missing `Field` imports)
- [ ] Propose per-dimension assessment scales (O-4) and get user approval
- [ ] `domain/policy.py`, with tests from table-driven cases in SPEC §5:
  - lifecycle status
  - support-ends band
  - currency band
  - K3s/RKE2 earliest-date rule
  - sort keys for installations and platforms
  - rollups
- [ ] `domain/ids.py`: generate IDs from names, with category suffixes
- [ ] `domain/jira.py`: deduplicate per ticket, attribution to shared vs instance

## M2: Database & inventory API
- [ ] SQLAlchemy models + first Alembic migration
- [ ] CRUD services with a revision check (409), audit fields, and safe removal rules
- [ ] Preview endpoint (field diffs + impact warnings) and save endpoint; shared-profile choice

## M3: Snapshot & report API
- [ ] `snapshot_builder`, with a failed rebuild keeping the previous snapshot plus a warning
- [ ] Endpoints for Overview (Platforms / Services / Software + Needs attention), Service matrix, and Completed work

## M4: Frontend
- [ ] App shell, nav with the rebuild control at lower left, `usePreservedViewState`
- [ ] Overview tabs, Service matrix, Completed work (search, sort, filters)
- [ ] Editors: platform, service + instance picker, duplicate, teams, catalog, review/save, removal, 409 reload

## M5: Evidence providers
- [ ] endoflife.date, Rancher Government, K3s/RKE2 channels, GitHub/GitLab releases, Helm repo index
- [ ] "Refresh evidence" button (manual only)

## M6: Jira & Helm
- [ ] Jira CSV upload (per `docs/JIRA.md`), upsert by key, report of unattributable rows, editable Drivers list that warns on unknown values
- [ ] Helm exact-chart discovery, imports, provenance, staleness, explicit adoption UI

## M7: "Where to focus"
- [ ] Deterministic suggestion rules in `domain/`, each citing the facts that triggered it, plus the UI section
