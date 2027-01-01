# Technology Portfolio & Strategy (TPS)

## Purpose
- Assesses technology risk and operational strain across platforms, services, and software.
- Combines lifecycle and release evidence, explicit team-level assessments, and deduplicated Jira tickets.
- Adds a small rule-based "Where to focus" section.
- Shows facts only: ticket counts, work-type mix, participant counts. It never turns tickets into staffing, capacity, or effort numbers.

## Docs (read the relevant one before starting a task)
- `docs/SPEC.md`: required behavior.
- `docs/GLOSSARY.md`: domain terms.
- `docs/DECISIONS.md`: settled choices and open questions. Don't build anything that depends on an open item.
- `docs/JIRA.md`: Jira fields, JQL, and CSV format.
- `docs/PLAN.md`: milestones and progress. Update the checkboxes when you finish work.
- `docs/DESIGN.md`: the UI design direction (tokens, layout, create/edit flows, banned patterns, review checklist). Read it before any UI work.
- `docs/DEPLOY.md`: Kubernetes deployment (the Helm chart in `deploy/helm/tps/`, the database Secret, CloudNativePG, upgrades). Read it before chart or image work.

## Stack
- **Backend:** Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, managed with `uv` (`backend/`).
- **Frontend:** React, TypeScript, Vite, Tailwind, shadcn/ui (`frontend/`).
- **Database:** PostgreSQL 17 only.
- **Development:** everything runs in `docker compose`. Don't assume Python or Node exist on the host.

## Commands (all through compose)
- Start: `docker compose up`
- Production images (the ones the Helm chart runs, own database, http://localhost:8080): `docker compose --profile prod up --build`; stop them with `docker compose --profile prod stop db-prod migrate-prod backend-prod frontend-prod` (`--profile prod down` stops the dev stack too)
- Backend tests (targeted): `docker compose exec backend pytest -q -x --tb=short <path>`
- Frontend tests: `docker compose exec frontend npm test -- <path>`
- Backend typecheck: `docker compose exec backend pyright` (strict on `domain/`)
- Migrations: `docker compose exec backend alembic upgrade head`
- Dev data: `scripts/db_restore.sh` loads `data/dev_seed.sql`; `scripts/db_dump.sh` regenerates it.
- Helm chart checks (lint, template, kubeconform, in containers): `scripts/helm_check.sh`

## Working rules
- Run only the tests relevant to the change, in quiet mode. The user runs the full suite at milestones.
- Work one milestone per session. Plan first, then implement.
- Keep replies brief: report outcomes in a few lines, don't echo file contents or long summaries.

## Architecture rules
1. **Policy lives in one place:**
   - All band rules, ranking, rollups, and "Where to focus" rules belong in `backend/src/tps/domain/`.
   - The frontend renders values the backend computed and never repeats that math.
2. **Edits:**
   - Every edit flows: preview (field diffs + impact warnings) → save, with a revision check.
   - A stale revision returns `409`.
   - Saving rebuilds the report snapshot.
3. **Identity:**
   - Identity comes only from `backend/src/tps/auth.py:get_current_user` (a fixed local user in v1; real logins come later).
   - Set `created_by` / `updated_by` on every write.
   - Read-only roles come later, so keep mutating endpoints identifiable.
4. **Avoid legacy bloat:** no numeric `risk_score`, no 120/180-day thresholds, no release-lag escalation.
5. **Don't hand-edit:** `backend/alembic/versions/*` (generate these with autogenerate), and `data/dev_seed.sql` (regenerate it with the dump script).
