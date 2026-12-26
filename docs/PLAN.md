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
   docker compose exec backend pyright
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
- [x] Deterministic suggestion rules in `domain/`, each citing the facts that triggered it, plus the UI section

## M8: UI foundation (D-29)
- [x] Save flow per revised D-4: Save always enabled once changed; preview runs on Save; review only for warnings, wider impact or blocking; "Show changes" on demand
- [x] App shell: navigation grouped into Home / Report / Manage, Settings page (Teams + Jira drivers), one date format, simpler evidence status, Rebuild moved out of the main nav
- [x] Page template: `PageHeader` (title, purpose line, primary action) + toolbar (search, filters) on every page; tables full width, forms readable width (editor pages get theirs with the M9 editor layout)
- [x] Shared pieces: search box, status badge (colour + text), empty states, `formatDate`
- [x] Record detail pages (platform, service, product): risk, installations, Jira facts, assessment, Edit button; report rows, findings and inventory link to them (backend view in `domain/report.py`)
- [x] Home page: headline numbers, Where to focus (prioritised) with Needs attention as its full list, so a finding is never shown twice
- [x] Plain-language pass on labels (e.g. "Runway" → "Support ends" everywhere, "Component profile" → "Software set", "Recorded phase" → "Support status if not tracked")

## M9: Catalog & editors
- [x] Catalog: search + type filter, list badges (source, usage, refresh problems), side-panel editor, type first, plain-language source fields, endoflife.date lookup by name, "Check source" preview, manual dates only when chosen
- [x] Service editor: sections (Details, Instances, Software, Assessment), sticky Save bar, shared-profile choice only when a shared set is changed, IDs and rarely used fields under Advanced
- [x] Platform editor: same structure; clearer layers / OS layer
- [x] Helm chart table: readable versions, explain Unknown (ambiguous) versions, bulk unlink

## M10: Design system & navigation (D-30, `docs/DESIGN.md`)
- [x] Tokens: theme variables per DESIGN.md §2 (paired semantic colours, IBM Plex fonts, spacing/radius/shadow/motion scales, focus ring); remove hard-coded colours; dark-mode-ready names
- [x] Status component: one badge (colour + shape + word) used by every table, card and detail page
- [x] Navigation: Report | Manage switch, per-area sidebar, footer with evidence status / Refresh / Settings, ⌘K search with create actions
- [x] Summary cards on Home and Overview (real counts, what's behind them, share bar, click to filter)
- [x] Tables: filter chips with active filters + Clear all, column visibility and density, sticky header, sortable columns, "Select all N matching", row actions as icon buttons or ⋯ menu
- [x] States: skeleton loading, three empty-state kinds, 404/502 result pages, evidence refresh notifications drawer
- [x] Create flows: step bar for catalog product, platform and service (Create now, Back/Next keep values, Review = D-4 preview, steps become tabs after save, session drafts, duplicate check on step 1)
- [x] Catalog editor moves from the side panel to the main section, with Previous/Next and back link keeping view state; compact source picker (select + description)
- [x] Copy pass: no middle dots or em dashes as separators, no redundant subtitles, headings name the task
- [ ] Review checklist (DESIGN.md §10) run on every page; screenshots light theme (checklist run from code and tests; screenshots pending: no browser in the M10 session; moved to M12)

## M11: Report pages
- [x] Service matrix: no horizontal scrolling (services × status, or a Services-tab view)
- [x] Completed work: work-mix bar with counts, drivers that fit, hide records with no tickets by default
- [x] Inventory: search, status column, labelled actions, readable categories
- [x] Jira: import page only (drivers move to Settings), proper file picker, plainer wording

## M12: Review, type safety & Helm catalog help
- [ ] Review checklist (DESIGN.md §10) on every page in a browser with light-theme screenshots (carried from M10), including the M11 pages, the Version column tags (D-31) and the favicon (still open after M12: no browser tools in the session; also cover the Not in catalog section and the Deprecated chart tag)
- [x] Python static type checking in compose (pyright, ty or pyrefly), strict on `backend/src/tps/domain/` first, `assert_never` for exhaustive `match`; add the command to the wrap-up list
- [x] Artifact Hub release source `artifacthub:<repo>/<chart>` (D-33): versions, dates, deprecated flag, OCI charts; works in Check source and Refresh evidence
- [x] Add to catalog from Discover (D-32): Not in catalog group, suggestions from Artifact Hub declared images, endoflife.date / GitHub source guesses, default selection, duplicate name check, Add N to catalog via preview → save
- [x] GitHub releases-feed fallback when the API quota is exhausted (D-33), noted in the refresh run
- [x] Copy: remove the middle-dot separator from the Discover status notes
