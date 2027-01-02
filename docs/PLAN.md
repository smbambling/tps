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
- [x] Review checklist (DESIGN.md §10) run on every page; screenshots light theme (checklist run from code and tests; screenshots pending: no browser in the M10 session; moved to M12). Done in M22

## M11: Report pages
- [x] Service matrix: no horizontal scrolling (services × status, or a Services-tab view)
- [x] Completed work: work-mix bar with counts, drivers that fit, hide records with no tickets by default
- [x] Inventory: search, status column, labelled actions, readable categories
- [x] Jira: import page only (drivers move to Settings), proper file picker, plainer wording

## M12: Review, type safety & Helm catalog help
- [x] Review checklist (DESIGN.md §10) on every page in a browser with light-theme screenshots (carried from M10), including the M11 pages, the Version column tags (D-31) and the favicon (still open after M12: no browser tools in the session; also cover the Not in catalog section and the Deprecated chart tag). Done in M22
- [x] Python static type checking in compose (pyright, ty or pyrefly), strict on `backend/src/tps/domain/` first, `assert_never` for exhaustive `match`; add the command to the wrap-up list
- [x] Artifact Hub release source `artifacthub:<repo>/<chart>` (D-33): versions, dates, deprecated flag, OCI charts; works in Check source and Refresh evidence
- [x] Add to catalog from Discover (D-32): Not in catalog group, suggestions from Artifact Hub declared images, endoflife.date / GitHub source guesses, default selection, duplicate name check, Add N to catalog via preview → save
- [x] GitHub releases-feed fallback when the API quota is exhausted (D-33), noted in the refresh run
- [x] Copy: remove the middle-dot separator from the Discover status notes

## M13: Chart-driven updates & finding sources (D-34)
- [x] Chart upgrade signal: at refresh, the newest stable chart version's declared images (Artifact Hub) per chart product; chart-owned components compare with them; band follows the chart; hover names a values pin or manual version; upstream release as the grey tag; unlisted (private) charts Gray "no chart comparison" with a releases link from the component's own source
- [x] Version column, Service matrix Updates count and tooltips updated for the chart wording (D-31 slots kept)
- [x] Anitya release source `anitya:<project-id>`: versions, dates, pre-release; works in Check source and Refresh evidence
- [x] Find sources: endoflife.date, Anitya, Artifact Hub and known-link GitHub/GitLab candidates, ranked by the D-34 order, in the catalog Sources tab and for products with no source; Anitya ID in Not in catalog on a clear repository match
- [x] Only the fields a choice needs (D-35): providers filtered by package type; Artifact Hub fills chart repository URL and name (read-only); "Same as support dates" for New versions; dependent fields (extended support, manual override, Update check) shown only when they apply; same rules in the create steps; dropped values shown in the preview
- [x] Refresh advisories: prefer `artifacthub:` over `helm` where listed; "Anitya also tracks this" for repository sources
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots, carried from M12 (needs browser tools). Done in M22

## M14: Release line activity and rollup display (D-36, D-37)
- [x] Domain: release line activity per installation without lifecycle evidence (line, last stable release and date, months since, newest stable line); Quiet line (6 months) and Likely unsupported (12 months) tiers, only when a newer stable line exists; guards for incomplete history (feed fallback, undated releases), chart-owned components and the catalog opt-out
- [x] Snapshot fields on evaluated installations; Lifecycle, Support ends, currency, findings and summary cards unchanged (tests prove it)
- [x] Catalog: "Old release lines stay maintained without regular releases" opt-out, shown only with a release source (D-35), preview → save
- [x] Where to focus rule "Support unknown, release line likely unsupported" (after rule 1), citing its facts; default-visible for High/Critical, else under Show other rules
- [x] UI: Quiet line chip and Likely unsupported badge (own shape, colour + shape + word) beside an Unknown lifecycle, hover with the facts and "Add support dates to confirm"; Lifecycle tooltip and Where to focus tooltip updated
- [x] Updates rollup (D-37): "N updates" on platform, service and instance rows from a backend count, hover/focus list of each update (chart wording for chart-owned components)
- [x] Release-line tag worded "newest in 4.2: 4.2.9" (refines D-31); leading `v` dropped in displayed versions; Version tooltip updated
- [x] Rollup Support ends date taken from the installation that sets the band; "No date" when the band is Unknown (domain, with tests)
- [x] Tables fit to width (D-38): shrink order, focusable Version hover, "Hidden to fit" in table settings, scrollbar only as the last step
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots (needs browser tools). Done in M22

## M15: Automatic update check per release line (D-39)
- [x] Domain: line maintenance decision per installation in `domain/currency.py` (lifecycle evidence → line's own history with 2+ releases after its successor → product pattern at half or more of older lines → in-line only), thresholds in `domain/policy.py`, reason text; tests for LTS lines, single backports, parallel products, newest-line-only projects and thin history
- [x] Currency band and `update_to` follow the decision; newest-in-line and newest-overall both in the snapshot; chart-owned components unchanged (D-34); Support ends, Lifecycle, findings and D-36 tiers unchanged (tests prove it)
- [x] Remove the catalog Update check: drop `comparison_scope` (migration by autogenerate), D-35 preview lists a stored non-default value as removed, editor and create steps no longer show it
- [x] Version column: `4.2.7 → 4.2.9 (4.5.6)`, `8.10 (10.3)`, `3.17.0 → 3.18.0`, chart `3.17.0 → 3.18.0 (3.19.0)`; hover names the deciding step; "N updates" lists and Service matrix use the same wording
- [x] Fit to width (D-38) step 1 drops the parentheses instead of the tag
- [x] Integrated-suite row with a single product: version without the product name
- [x] Tooltips, SPEC, GLOSSARY and DESIGN updated for the new format and rule
- [x] D-40: an ended or unmaintained line updates to the oldest newer supported (lifecycle) or maintained (history) line, newest overall in parentheses (`4.13.20 → 4.20.55 (5.0.3)`); tests for ended lines, purchased extended support, no supported newer line and history-maintained lines
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots (needs browser tools). Done in M22

## M16: Home holds the attention lists, Overview holds the tables (D-41)
- [x] Backend: `GET /report/home` takes `kind` (platform | service) besides `team_id` and pages Where to focus at 10; tests for each kind and the team filter together
- [x] Backend: Overview views drop `needs_attention` / `where_to_focus` and carry `needs_attention_count` / `focus_count` from `domain/report.py`; tests prove the counts match Home's lists for the same team and kind
- [x] Home: record-kind filter (All / Platforms / Services) beside Team, kept in view state; Where to focus paged, Show other rules kept
- [x] Overview: remove the Needs attention and Where to focus panels from all three tabs; summary cards stay as the status filter
- [x] Overview: one line above the table, "N findings, M focus suggestions on Home", linking with the same team and kind; hidden when both are 0
- [x] Tooltips, SPEC, DESIGN (§5 and page layouts) and GLOSSARY updated; frontend tests for both pages
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots, before and after on the same data (needs browser tools)

## M17: Helm charts belong to the software set (D-42)
- [x] Schema and database: `ComponentProfile.chart_installations` replaces the instance's; `chart_installations.profile_id` (cascade with the set); migrations by autogenerate in two steps with the data conversion between
- [x] Data conversion `tps.maintenance.charts_to_sets`: charts move to their instance's set, sets split where sharing instances had different charts; tests for shared, split and chart-owned software; dev data converted and dump regenerated
- [x] Domain: chart ownership within the set, references and unique chart IDs, evaluation and staleness with the set's charts, duplicate (service copies set charts; instance copy shares them), D-24 "only this instance" forks charts with new IDs; tests
- [x] Helm discovery and adoption by `profile_id`; API tests
- [x] Editor: one Helm charts section per software block; split copies charts with new IDs, Same software as takes the target's charts (the chart dialog goes); review paths under `component_profiles[…]`
- [x] Tooltips, SPEC §3, GLOSSARY and DESIGN updated; frontend tests
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots (needs browser tools)

## M18: Environments from a managed list, one per instance (D-43)
- [x] Schema and database: `ServiceInstance.environment` replaces `environments` (snapshot and report views too); migrations by autogenerate in two steps with the conversion between (first value kept, others reported); dev data converted and dump regenerated
- [x] Domain: environments list rules (normalize, case-insensitive duplicates, removing a used value blocked), `unknown_environment` on service saves, Replace plan; tests
- [x] API: `GET /settings/environments` (list, revision, values in use with their instances and service revisions), list preview/save, Replace preview/save with per-service revision checks (409) and one snapshot rebuild; tests
- [x] Settings: Environments editor (add, rename, reorder, remove), "In use" table with Add to list and Replace with…, preview → save
- [x] Editor: Environment dropdown on the Instances step (Not set, list values, an unlisted current value marked), link to Settings; detail page shows the one environment
- [x] Tooltips, SPEC, GLOSSARY and DESIGN updated; frontend tests
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440, before and after on the same data. Fixes: Settings Environments list columns follow the content width (inputs were 41 px at 768); In use table fits without scrolling (Instances truncates with a focusable tooltip, Add to list is an icon action, "not on the list" turns to an icon at fit step 3, Replace with… no longer collapses to its chevron); editor Instances step inputs and selects keep a minimum width and Software/Duplicate turn to icons at fit step 3 (at 768 the table then scrolls, §4 step 5); Jira drivers list uses the same columns

## M19: Support evidence without a vendor calendar (D-44 points 6–8)
- [x] Schema and database: product support policy "newest release line only" with its policy link (migration by autogenerate); D-35 preview drops it with a lifecycle source or without a release source
- [x] Domain: lifecycle from the newest-line policy in `domain/` (a line ends on its successor's first dated stable release; order manual → policy → provider → fallback; feeds D-39 step 1 and D-40, removes the D-36 tiers); tests for dated, undated and single-line histories
- [x] Domain: D-36 tiers for a chart's own release line and for chart-owned components without lifecycle evidence (chart-owned guard removed; chart arrow unchanged, D-34); Where to focus rule cites the chart or component; tests
- [x] Catalog editor: the policy checkbox and link on the Sources tab (only with a release source and no lifecycle source); product page and hovers name the policy
- [x] Report: chart rows and chart-owned rows show Quiet line / Likely unsupported; tooltips worded from the backend
- [x] Tooltips, SPEC (§3 and lifecycle), GLOSSARY and DESIGN updated; backend and frontend tests
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (PROM1 IAD with kube-prometheus-stack 82.2.0 adopted; Alertmanager with the policy set). Done in M21

## M20: Components of custom charts, chart upload, kept chart reads (D-44 points 1–5, 9)
O-7, O-8 and O-9 are decided in D-44: upstream comparison, custom charts inferred, Confirm save.
- [x] Domain: `chart_as_software` (block new, warn stored) for chart products as software or runtime dependencies; Add component rules (software products only, not already owned by the chart, provenance `manual`); tests
- [x] Domain: `chart_manual_components` on a chart version change, naming each component entered by hand (a warning that needs Confirm save); tests
- [x] Domain: components of custom charts (chart product with no release source) or charts Artifact Hub doesn't list compare with upstream (D-39, D-40) in the independent-software Version format, hover names the reason; D-34 releases link removed for them; tests that a listed chart, including one that declares no single image for a component, keeps D-34
- [x] Schema and database: kept chart reads keyed by repository + chart + version (digest, origin download | upload, read at, parsed result), migration by autogenerate; values and manifests never stored
- [x] Helm discovery: upload of a chart archive (same reader and 20 MB limit, discarded after parsing); stored read used before downloading, replaced when the index digest differs, Read again bypasses it; Use discovered version for components entered by hand; API tests
- [x] Editor: Add component on each chart installation (catalog picker with a link to add a product); Add software and Runtime dependency without Helm charts; Discover dialog: archive upload, "kept copy" line, Read again, Use discovered version, components offered for a version already read
- [x] Discover dialog results table fits at 768 (the Status column is clipped today; DESIGN §4 fit to width). Built: fixed columns, Found and Product truncate with focusable tooltips, Status is one word plus an info icon. Checked in M21
- [x] Tooltips, GLOSSARY and DESIGN updated (SPEC §3 and the chart comparison lines were updated with D-44); backend and frontend tests
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (RRDP with an uploaded chart; nginx entered by hand, then Use discovered version). Checklist run from code and tests only; screenshots taken in M21

## M21: Browser review of M19 and M20
Carries the unchecked browser items from M19 and M20; no new features. Screenshots by headless Chromium (Playwright container on the compose network), light theme, same dev data before and after.
- [x] M19 review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (PROM1 IAD with kube-prometheus-stack 82.2.0 adopted; Alertmanager with the policy set). PASS: Quiet line and the newest-line-only policy read correctly in rows and hovers; at 768 the instance and Where it's used tables reach fit step 3, then scroll (§4 step 5, no optional columns)
- [x] M20 Discover dialog results table fits at 768. Status was 18 px too narrow for Use discovered version plus its icon: Status is now 208 px, Version 128 px, Product 22%
- [x] M20 review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (RRDP with an uploaded chart; nginx entered by hand, then Use discovered version; chart version change → `chart_manual_components` → Confirm save; Discard restores). REVISE, fixed below
- [x] Fixes:
  - Discover on a custom chart with no repository URL rejected its own kept upload (422 on opening and on Discover); the kept read is now used (`services/helm.py`), API test
  - "Uses the kept copy: Read … , kept copy" said kept twice; the line is now "Read … , kept copy"
  - Not in catalog table clipped its Check column at 768: fixed columns, Found, Source and Check truncate with focusable tooltips (shared `page/CellTip`)
  - Preview table (Path | Current | Proposed) pushed Proposed out of view at 768 and 1024: fixed columns, Path truncates from its start
  - Bare `title` hovers replaced by focusable tooltips: Found cell, release-monitoring.org note, Stale badge on chart components, preview values, "Support status if not tracked" header
  - Chart card actions overflowed at 768 (Remove chart outside the card): the row wraps
  - Version hover accessible names doubled periods ("tracked.. Lifecycle")
  - "1 derived components are stale" → "1 derived component is stale"
- [x] Frontend and backend tests for the fixes; DESIGN updated

## M22: Browser review of every page (carried from M10, M12–M15)
The M10–M15 checklists were never run in a browser. M16–M20 reworked most of those pages since, so this reviews every page as it is now, not each milestone's before and after. Same method as M21: headless Chromium, light theme, 768, 1024 and 1440, the same dev data before and after any fix.
- [x] Review checklist (DESIGN.md §10) on every page: Home, Overview tabs, Service matrix, Completed work, platform, service and product detail, Inventory, Catalog list and editor (both tabs), platform and service editors (each tab), create steps (catalog product, platform, service), Jira import, Settings (Teams, Environments, Jira drivers), notifications drawer, 404/502 result pages. REVISE, fixed below; PASS after the fixes
- [x] States on each page: skeleton loading, the three empty states (nothing yet, no matches, failed), long labels, and fit to width (D-38) at 768. At 768 most tables reach step 5 and scroll (Overview, Service matrix, detail tables, Inventory platforms, Catalog); at 1024 only Overview Software still scrolls (67 px, after Installs hides). The platform detail table on iad-okd-primary overflows by 2 px at 768
- [x] Items the earlier milestones name: Version column tags and formats (D-31, D-39, D-40, chart wording D-34), the favicon, Not in catalog and the Deprecated chart tag (M12), Find sources and the D-35 field rules (M13), Quiet line and Likely unsupported, the "N updates" rollup and the Support ends "No date" (M14), the hover naming the deciding step (M15). PASS; no deprecated chart in the dev data (the tag is covered by tests). Chart-owned Prometheus and Alertmanager show the declared image tags as is ("3.17.0-distroless")
- [x] Keyboard path and focus through one create flow and one edit flow (preview → Confirm save → Saved, Discard, 409 "This record changed. Reload it."). REVISE, fixed: focus dropped to the page after Save, Discard and a 409. Still open: focus after Create lands on the page (route change), and Next pressed before the ID suggestion returns says "Fill in ID first" while ID sits under Advanced
- [x] Fixes:
  - Home Needs attention and Where to focus: findings wrapped as columns at 768 ("Support / ended", split dates); now one line of text that wraps like prose, with "on <instance names>" instead of "· <instance IDs>" (new `Finding.instance_names` from `domain/report.py`)
  - Detail pages: findings drop the leading v (`v3.9.1` → `3.9.1`), name instances by display name; "same software as" names instances, not IDs
  - Platform detail Hosted services: the support-ends band was a bare shape next to the lifecycle badge; now "Support ends" with a worded badge
  - Overview Software: "Add source" was a text button per row and pushed the action column out at 1024; now a link icon action
  - Overview and Inventory: a long record name pushed every other column out of view; names truncate at 32ch behind a focusable tooltip (`NameLink`)
  - Catalog list: Used, Last refresh and the ⋯ menu were out of view at 1024; fixed columns, sources truncate with focusable tooltips, Type then Used hide to fit
  - Inventory: no table settings or fit to width (actions out of view at 768); each table now has settings, Team then Category or Instances hide to fit. A failed load showed skeletons forever; now Could not load with Retry. No "0 of 0" while a list hasn't loaded (Catalog too)
  - Fit to width hid two columns when one was enough (the next step ran before the parent removed the first column); it now waits for the column to leave
  - A table at step 5 keeps its scrollbar visible (overlay scrollbars hid it, so cut-off columns looked clipped)
  - Bare `title` hovers replaced by focusable tooltips: Support ends source, Catalog sources and refresh message, Inventory instances, Overview host and shared-set notes, unknown Jira driver buttons, `Truncate`
  - Create step bar left a connector line at the start of its second row at 768 and 1024; connectors show only when the bar fits on one line
  - Settings Teams editor squeezed its form to 77 px inputs at 768; it stacks below the list until 1024
  - Home header grew by a line when the assessment date loaded; the date is a skeleton line while loading
  - Version accessible names kept a leading v ("update available to v1.35.12+k3s1")
  - Save bar: Save is `aria-disabled` while saving, blocked or after a conflict (keeps focus, turns into Confirm save); a 409 focuses Reload; Discard returns focus to Save
- [x] Frontend tests for each fix; backend test for `instance_names`; DESIGN updated
- [x] Notes on O-6 (summary cards on Home and Overview) from the screenshots; the decision stays open. With 8 platforms and 3 services, Home and Overview Platforms open with the same four cards and nearly the same names (Home 9 EOL across both kinds, Platforms 7); at 768 the cards wrap to 2 × 2 and take about 220 px before the first content. On Home the cards are the only overview before two long lists; on Overview they double as the status filter, which "+ Filter" could carry. Home's Ends soon and Unknown cards each name one record. The screenshots don't settle it: keep D-41 until there is more dev data
- [x] Check off the M10, M12, M13, M14 and M15 review items

## M23: Chart components nested under their chart
Requested after M22: show a chart's components indented under the chart row, as runtime dependencies sit under their software.
- [x] Domain: instance rows in `domain/evaluate.py` list independent software (with runtimes), then each chart followed by the components it owns; an owner not in the set stays independent; test
- [x] Report rows: one nesting rule (`lib/installations.ts`) for Overview, Service matrix and the service detail table; chart rows tagged "chart" on Overview too; frontend tests
- [x] DESIGN updated; screenshots at 768 and 1440 (PROM1 IAD, RRDP IAD)

## M24: Overview search and Expand all
Requested after M23: search beside the filter on each Overview tab, and Expand all / Collapse all; a single row still opens on its own chevron.
- [x] Backend: `q` on `/report/overview/{platforms,services,software}` (`domain/report.py matches` + per-tab texts); narrows rows before paging, never the cards or the Home counts; domain and API tests
- [x] Frontend: debounced search box (300 ms) with a "Search: …" chip, Clear all and no-matches state, carried across tabs; Expand all / Collapse all for the page's expandable rows (Services: services and instances); tests
- [x] Instances sharing a software set show once: one Overview Services row naming them with a ×N tag (one expansion key per set), one Overview Software usage row per service set, and one block on the service detail page; shared `groupBySoftwareSet`; tests
- [x] Service matrix retired (D-45): its Software counts move to Overview Services (`ServicesView.software_counts`, service and instance rows); page, endpoint, schemas and tests removed; `/matrix` redirects to Overview Services; SPEC updated
- [x] DESIGN updated
- [x] Screenshots at 768 and 1440 (toolbar wrap with a search chip, Services expanded with a shared set and the Software column, service detail with a shared set). Done in M45

## M25: Leadership Home (D-46)
Requested after M24: replace the whole Home page with the leadership view agreed in the mockup (https://claude.ai/artifact/7vMjDBzUrduRJ9utRNZpCa). Every number is computed in `backend/src/tps/domain/` and sent with `GET /report/home`; the page only renders it. Counts and dates only: no scores, no effort or staffing.
- [x] Domain and schema (`domain/home.py`, `schemas/report.py HomeView`; the snapshot keeps each attributed ticket, `ReportSnapshot.tickets`), team filter as today; the record-kind filter goes (the panels are split by kind):
  - Summary line: records by status (EOL, Ends soon, Updates, Unknown) of N records (platforms, services), and "N of M installations have support dates"
  - Support ends: each ended product version (product, version, where it runs: record name or "N platforms"), its end date and full months past end, oldest first; versions ending in the next 12 months; versions with no support date
  - Completed work by month: the last 12 calendar months to the assessment date, tickets by work type, each ticket once; unplanned share per quarter (count and %)
  - Status by service: top 5 by the report's risk order (`sort_key`): software counts (`software_counts`, each product once at its most-at-risk installation), the EOL versions by name, the oldest end date, products and instances, tickets and unplanned tickets (last 12 months); total count for "Top 5 of N"
  - Platforms most at risk: top 5 by `sort_key`: team, support ends (date and band), software counts with the EOL versions by name, tickets and unplanned tickets; total count
  - Where to focus: the default suggestions, first 5, with the total and a link to the rest (`focus_all` paging stays)
  - Needs attention leaves Home; findings stay in the domain (focus rules cite them; detail pages show them)
- [x] Overview: the way-back line keeps only the focus count ("2 focus suggestions on Home"); `needs_attention_count` leaves the Overview views
- [x] Frontend: new Home (`pages/HomePage.tsx`): summary line (each number links to the matching Overview tab and status filter), the panels and two tables as in the mockup, design tokens and the status set (shape + word; bars carry their counts as text and an accessible name); fit to width at 768 (panels stack, tables per DESIGN §4); skeleton, empty and failed states; the four summary cards leave Home only (Overview keeps them as its status filter)
- [x] Tests: domain (months past end, upcoming window, month buckets with tickets counted once, top 5 order and totals, team filter), API shape, frontend (each panel, links, empty states, no cards on Home)
- [x] Docs: SPEC §4 (Home), DESIGN (Home layout, chart rules: real data only, text beside every bar), DECISIONS D-46 built note; O-6 resolved
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440, the same dev data before and after. REVISE, fixed: Platforms most at risk clipped Support ends and Tickets at 768 (Team now hides below a 36rem container with a "Team hidden to fit" note); Status by service band lines wrapped under their icons at 1024 (one line per band). PASS after the fixes: no horizontal scroll at 768, every bar has its count beside it, status as shape + word, team filter no-matches state checked

## M26: Overview, Platforms, Services and Software pages (D-47)
Requested after M25: the leadership page (D-46) is renamed Overview, and the three Overview tabs become their own sidebar pages. Frontend only; the endpoints and every number stay as they are. No redirects (the app hasn't been shared).
- [x] Navigation: Report sidebar Overview (`/`), Platforms (`/platforms`), Services (`/services`), Software (`/software`), Completed work; the page title, the browser tab and ⌘K say Overview; each item returns to its page's preserved view state
- [x] Pages: split `pages/OverviewPage.tsx` into Platforms, Services and Software pages (shared toolbar and table pieces, no tab bar); `/overview/*` routes and the `/matrix` redirect removed; record pages' back links and "View in report" point to the list page
- [x] View state: the team filter shared across the three list pages (one stored value, `usePreservedViewState`); status, search, paging, sort and open rows per page; the cross-tab carry of search and status (M24) goes
- [x] Links: the Overview summary line opens `/platforms?status=…` or `/services?status=…` with the team; "Top 5 of 8, all on …" links to the list pages; the list pages' way-back line reads "N focus suggestions on Overview"; link helpers (`lib/routes.ts`) updated
- [x] Copy: "Home" → "Overview" in tooltips, empty states and the Where to focus help; nothing else renamed
- [x] Tests: navigation and active sidebar item, shared team filter (set on Platforms, shown on Services and Software, not on Overview), per-page status and search, summary-line and Top-5 links, way-back line; existing Overview tests moved to the three pages
- [x] Docs: SPEC §4 (page names and layout), DESIGN §3 (sidebar and report page layouts, the M24 search/Expand all note), GLOSSARY, `.claude/rules/ui-design-system.md`; DECISIONS D-47 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Overview, each list page with a team filter set, a record page's back link), the same dev data before and after. PASS: no page-level horizontal scroll at 768, 1024 or 1440 (Software's table scrolls inside its box at 768 after the fit-to-width steps, as before); each list page opens with its cards about 48 px higher without the tab bar; the team set on Platforms shows on Services and Software and in the sidebar links; a record page's back link returns to its list with the team; the current sidebar item uses the existing raised style

## M27: Missing data page and Overview headline (D-48)
Requested after M26: the report is only as good as its data, and data entry comes next. One team runs all of operations, so no by-team comparison. Counts only, every one computed in `domain/`; no scores, effort or staffing.
- [x] Domain: `domain/gaps.py` lists what is missing, each item linking to where it is fixed: installations with no support dates (grouped by product version, with where they run; the fix is the product's Sources tab or Find sources); platforms and services with business criticality Not assessed, and High/Critical records with other dimensions Not assessed; platforms and services with no Jira component. Counts per group. Unit tests on dev-shaped data
- [x] API: one read endpoint for the gaps (`GET /report/missing-data`, `q` for search), built from the report snapshot so the counts match the report
- [x] Page: "Missing data" in the Manage sidebar; one section per group (count in the heading, rows with a name link and the fix as an icon action or link); search; empty state "Nothing missing" per section; skeleton, no-matches and failed states (DESIGN §7)
- [x] Overview headline: one line above the summary line, from the backend: the number of records with a default Where to focus suggestion, worded by the top rule ("5 critical records have lifecycle risk"), linking to Where to focus on the same page; hidden when 0. The summary line's "N of M installations have support dates" links to Missing data
- [x] Tests: domain gaps (each group, counts, no double count of a shared software set), endpoint, Missing data page (sections, links, empty and failed states), Overview headline (wording, link, hidden at 0) and the support-dates link
- [x] Docs: SPEC §4 (Overview headline) and a Missing data section, DESIGN §3 (Manage sidebar, page layout), GLOSSARY (Missing data), `.claude/rules/ui-design-system.md`; DECISIONS D-48 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Overview with the headline, Missing data with every section and with one empty), the same dev data before and after (pending: no browser tools in the M27 session; checklist run from code and tests: PASS on Fit, Workflow, States and Accessibility; Layout and Same start need the screenshots). Done in M45

## M28: Short help text, a version help page, upgrade links (D-49)
Requested after M27 for SREs: tooltips are long (the Version tooltip is about 1,500 characters) and the upgrade target can't be copied or followed to its release notes. Counts, dates and versions only, as before.
- [x] Tooltips: every entry in `components/report/tooltips.ts` at most two sentences; an entry with more to say ends with a "How to read versions" (or the relevant section) link to the help page. Accessible names keep the short text
- [x] Help page: "How to read the report" at `/help` (reached from the tooltips and the sidebar footer, not a sidebar item), one section per topic with an anchor: versions and the update arrow, the four statuses, lifecycle phases (Maintenance, Extended), Likely unsupported and Quiet line, software sets, Where to focus rules. Text from the current tooltips and GLOSSARY; it describes the rules, never computes them
- [x] Release notes link (backend): each installation's update target carries the link of that release from the stored evidence (`update_to_url`: GitHub release page, GitLab release, endoflife.date link); sources with no page per release (Anitya, Artifact Hub, RGS) give their releases page, else none. Snapshot schema change, so a stored snapshot is rebuilt. Unit tests per provider
- [x] Version cell: the update target is a link to `update_to_url` when there is one (new tab, external-link icon in the hover); a copy button for the target version on record pages and in expanded installation rows (icon button with tooltip "Copy 4.2.9", "Copied" toast); list rows stay one line with no new controls
- [x] Quiet line: the chip shows on record pages only; list rows and expanded rows on Platforms, Services and Software drop it (Likely unsupported stays everywhere). Its facts stay in the Version hover
- [x] Tests: tooltip length (a test fails on any entry over two sentences), help page anchors and the links into them, `update_to_url` per provider and in the snapshot, version link and copy button (clipboard mocked, accessible name), Quiet line shown on a record page and not on a list page
- [x] Docs: SPEC §4 (presentation: help page, release notes link), DESIGN §4 and §5 (version cell, help page layout, the legend exception), GLOSSARY (help page pointer), `.claude/rules/ui-design-system.md` (tooltip length, help page); DECISIONS D-49 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (a list page with a Version hover open, a record page with the copy button and release link, the help page), the same dev data before and after (pending: no browser on this machine for screenshots; checklist run from code and tests: PASS on Fit, Workflow, States and Accessibility; Layout and Same start need the screenshots). Done in M45

## M29: OBOM, terms, Jira setup and export guidance (D-50)
Requested after M28: explain the site's terms (OBOM first), and make sure Jira is set up and exported the way TPS reads it. Facts only, and TPS still never connects to Jira.
- [ ] Before building the setup check: the user runs one query in Jira DC naming a made-up component (and one made-up driver value) and records the exact error text: does Jira name every missing value or only the first? If only the first, the page says "fix it and run the query again" (pending: no Jira access in M29; the page's wording works either way, see D-50 "Assumed")
- [x] Settings → Jira projects: project keys (planned, interruptible), optional `cf[NNNNN]` per custom field; preview → save with a revision check (409), `updated_by` set
- [x] Backend: JQL built in the domain (`domain/jira_queries.py`, pure): setup check queries (components, work types, drivers, Implementors), the data-quality queries plus "components TPS doesn't know", and one completed-work query per quarter of the 12 months up to the assessment date; the Jira setup facts (components needed per record, fields and values, last seen per project from the issue key's prefix). Unit tests for quoting (names with spaces, quotes, hyphens), field IDs over names, two projects, quarter dates
- [x] Jira import page: Jira setup, Before you export, Export, Upload, each query with a copy button ("Copy query", "Copied" toast); records with no Jira component link to Missing data
- [x] Several CSV files in one upload with one combined preview, errors and warnings named per file, one import
- [x] OBOM: the service view carries each instance's host platform with its own installations (backend); the service page section "Operational bill of materials (OBOM)" lists per instance (once per shared software set, hosts named) the host and its software, then the instance software. Host rows never count in the service's rollups, findings, Where to focus or Missing data (test)
- [x] Help page: "Terms and abbreviations" section, an anchor per term (`#term-…`), OBOM and SBOM included; `<abbr>` with the full name where an abbreviation is a label or header
- [x] Tests: JQL per query type, setup facts, settings 409, multi-file preview, OBOM host rows shown and not counted, every help term in GLOSSARY, term anchors
- [x] Docs: SPEC (Jira page, settings, OBOM), JIRA.md (the queries now come from the Jira page; two projects; components per project), DESIGN (Jira page layout, OBOM section, terms section), GLOSSARY (OBOM, SBOM, Jira projects), `.claude/rules/ui-design-system.md`; DECISIONS D-50 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Jira page, a service page with its OBOM, the terms section), the same dev data before and after (pending: no browser on this machine for screenshots; checklist run from code and tests: PASS on Fit, Workflow, States and Accessibility; Layout and Same start need the screenshots). Done in M45

## Bugfix: installation IDs follow their product
Found 2026-12-28 while reviewing Where to focus: 6 installations and 1 runtime dependency have the ID `alertmanager` on other products (Docker on irrd.iad, irrd.sea, irrd-sjc; OpenShift on iad-, sjc-, cul-ops-okd-primary; Python under IRRd 4.2.9 in `irrd-iad-software`), and the irrd.iad OS layer is `rhel` on CentOS. Small; can run before or alongside M30.
- [x] Runtime dependency (`components/inventory/InstallationsEditor.tsx`): changing a dependency's product renames its `dependency_id` while it is still the default (`isDefaultId` / `freeId` over the installation's other dependency IDs), as the product select of software rows already does; a new dependency also takes a free ID (`python-2`)
- [x] OS layer (`pages/edit/PlatformEditorPage.tsx`): changing the OS product renames its `installation_id` while it is still the default, against the platform's other installation IDs; a new OS layer also takes a free ID
- [x] Warning (D-52, required): `id_names_other_product` in `domain/changes.py`, raised by every platform and service preview (create, edit, Duplicate) when an installation or dependency ID is another catalog product's ID or its free-ID form (`docker-2`) while its own product differs; a warning only, never blocking ("ID alertmanager is used for Docker"); stored mismatches included. Unit tests: fires on `alertmanager` on Docker and `docker-2` on OpenShift, not on `postgresql-2` on PostgreSQL or on `pg-main`; a Duplicate preview of a record with a mismatch shows it
- [x] Frontend: the warning shows in the D-4 review with its path (`installations[alertmanager].installation_id`) and the Confirm save flow; no new UI. Test in `tests/frontend/editFlow.test.tsx`
- [x] Docs: SPEC §2 (inventory editing: the warning), GLOSSARY if a term is added; DECISIONS D-52 built note
- [x] Tests (`tests/frontend/editFlow.test.tsx`): dependency product change renames a default ID and keeps a hand-typed one; OS product change the same; the warning tests are listed with the warning step above
- [x] Fix the dev data through the editor (Advanced, Show installation IDs; the OS layer by None recorded then CentOS 7.9, or by the renamed-ID fix above), then regenerate `data/dev_seed.sql` with `scripts/db_dump.sh`; check no `installation_id` / `dependency_id` names another product (done 2026-12-28 through the same preview → save API the editor uses, no browser here; 7 records saved, rescan clean)

## M30: Where to focus as a compact table (D-51)
Requested after M29: Where to focus is hard to read at a glance (one rule name repeated per record, sentence findings, paging at 5). Display only: rules, thresholds, ranking and "Show other rules" are unchanged; every value is computed in `domain/`.
- [x] Backend: the Where to focus view groups records under their best rule (heading label and record count per group); each row carries criticality, finding chips (label "CentOS 7.9", band, full sentence for the hover; most severe first, then earliest end), the oldest support end with months past or until it, other-rule tags (default-visible only unless Show other rules), and a short facts line for rules with no findings. Count records, not suggestions; page at 10 records. Snapshot or view schema updated; unit tests on dev-shaped data (9 records, CentOS 7.9 on 5 platforms, a record with two rules, Show other rules on and off)
- [x] Frontend: `components/report/WhereToFocus.tsx` as a compact table per rule group: Record, Criticality, Software chips (focusable tooltips with the sentence), Oldest, tags; "N records" in the heading; empty, loading and failed states (DESIGN §7); fit to width (D-38) with a set hide order
- [x] Headline (D-48) and the list pages' "N focus suggestions on Overview" line: check their wording against a record count (rename to "N records to focus on" if the panel no longer says suggestions) (headline unchanged, already records; list pages renamed)
- [x] Tests: grouping and record counts match the headline, chips and hovers (accessible names), paging at 10, Show other rules adds groups and tags
- [x] Docs: SPEC §4 (Where to focus), DESIGN §3 (Overview Where to focus layout), GLOSSARY (Where to focus: records, paging at 10), help page `#where-to-focus` text, `.claude/rules/ui-design-system.md`; DECISIONS D-51 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Overview Where to focus with Show other rules off and on), the same dev data before and after (pending: no browser in the M30 session; checklist run from code and tests: PASS on Fit, Workflow, States and Accessibility; Layout and Same start need the screenshots). Done in M45 (Show other rules was removed in M38, D-58: reviewed as it is now)

## M31: Summary and Priorities pages (D-53)
Requested after M30: Overview splits into Summary and Priorities, and the trend chart moves to Completed work. Mostly existing panels moved; every value is still computed in `domain/`. The roadmap, Upgrades due and the new Summary panels come in M32–M35, so until then Summary keeps Support ends, Status by service and Platforms most at risk.
- [x] Navigation: Report sidebar Summary (`/`), Priorities (`/priorities`), Completed work, then Platforms, Services, Software; page titles, browser tabs and ⌘K say Summary and Priorities; each page keeps its own team filter and view state (`usePreservedViewState`)
- [x] Backend: a Priorities view (`GET /report/priorities`, team filter) with the Where to focus groups (first 5 records, then the D-51 paging at 10) and the data gaps counts for the team (`domain/gaps.py` gains a team filter); `HomeView` loses `focus_groups` and the monthly chart data moves to the Completed work view. Risk by criticality counts (criticality × support-ends band, records) in `domain/home.py`. Unit tests
- [x] Priorities page: data gaps line (hidden at 0, links to Missing data), Where to focus without the Software chips column (Record, Criticality, Why, Oldest), "Show all N"
- [x] Summary page: headline linking to `/priorities#where-to-focus`, summary line, Risk by criticality (each count opens the list filtered by criticality and status; Not assessed row with its note), then the existing panels until M32–M35 replace them
- [x] Completed work: Completed work by month above the table
- [x] Links: the list pages' "N records to focus on" opens Priorities with the team; help page `#where-to-focus` and tooltips say Priorities
- [x] Tests: navigation and active item, per-page team filter, Priorities view (top 5, Show all, gaps per team), Risk by criticality counts and links, chart on Completed work
- [x] Docs: SPEC §4, DESIGN §3, GLOSSARY (Summary, Priorities), help page, `.claude/rules/ui-design-system.md` (report pages, Overview line); DECISIONS D-53 built note (M31 part)
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Summary, Priorities, Completed work with a team filter set), the same dev data before and after (pending: no browser in the M31 session; checklist run from code and tests: PASS on Fit, Workflow, States and Accessibility; Layout and Same start need the screenshots). Done in M45

## M32: Support roadmap and Roadmap at a glance (D-53)
Requested with D-53: where software past its support end sits, and which ends arrive in the next four quarters. Dates and counts only.
- [x] Data: catalog product flag **Orchestration** (model, Alembic autogenerate migration, Software page Details, preview → save with revision check, `updated_by`); set it on OpenShift, Docker and K3s in the dev data through the API, then `scripts/db_dump.sh`
- [x] Domain: `domain/support_roadmap.py` (pure): rows per service and per platform group (OS layer product, orchestration product, "Other platforms"), past-end count and oldest months, support ends placed in calendar quarters from the assessment date, 2028+; the glance counts (records past end, records per quarter). Platform groups use the platforms' own software only. Unit tests on dev-shaped data
- [x] List pages: a **Software** filter on Platforms and Services (product, optionally its version line), applied in the backend list views, shown as a removable filter chip
- [x] Priorities: Support roadmap panel, each row a link to the filtered list
- [x] Summary: Roadmap at a glance tiles, each linking to the Support roadmap; Support ends and Platforms most at risk removed
- [x] Tests: grouping, quarter placement and the 2028+ cut, glance counts match the roadmap, Software filter, links
- [x] Docs: SPEC, DESIGN, GLOSSARY (Support roadmap, Orchestration), help page, `.claude/rules/ui-design-system.md`; DECISIONS built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Priorities roadmap, Summary glance, a list page with a Software filter), the same dev data before and after (pending: no browser in the M32 session; checklist run from code and tests: PASS on Fit, Workflow, States and Accessibility; Layout and Same start need the screenshots). Done in M45

## M33: Upgrades due (D-53)
Requested with D-53: which versions to upgrade, to what, most urgent first. Bands come from existing rules; nothing new is ranked.
- [x] Domain: `domain/upgrades.py` (pure): one row per installed product version with the records it affects, banded (past end, ends within 6 months, Likely unsupported, other confirmed updates) and ordered within a band by support end then criticality; the target and `update_to_url` from the evaluated installations. Unit tests
- [x] API: Upgrades due in the Priorities view (first 5 and the total, team filter); the Software page accepts a filter for the same set
- [x] Priorities: Upgrades due panel (band shapes, target links, "All N upgrades on Software")
- [x] Tests: bands and order, a shared software set counted once, link to the filtered Software page
- [x] Docs: SPEC, DESIGN, help page, `.claude/rules/ui-design-system.md`; DECISIONS built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Priorities with Upgrades due, the Software page it links to), the same dev data before and after (pending: no browser in the M33 session; checklist run from code and tests: PASS on Fit, Workflow, States and Accessibility; Layout and Same start need the screenshots). Done in M45 (the Upgrades due panel was removed in M36, D-56: reviewed as the Other upgrade work group and the lists' Upgrades due filter)

## M34: By team and Unplanned work on Summary (D-53)
Requested with D-53: whether one team carries the risk, and whether operations is mostly reacting. Counts only, no capacity numbers (D-14).
- [x] Domain: per team (Unassigned included) records, records EOL, records Ends soon, unplanned and total tickets of the latest three-month group (a ticket counts once per team it is attributed to); the overall unplanned share of the latest group and the one before. Unit tests
- [x] Summary: Unplanned work tile (links to Completed work) beside Roadmap at a glance; By team panel (rows open Priorities with the team; Unassigned names its records and links to their Details tab)
- [x] Tests: team counts, the per-team ticket rule, links
- [x] Docs: SPEC, DESIGN, help page, tooltips; DECISIONS built note (amends D-48)
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Summary with By team and Unplanned work), the same dev data before and after (pending: no browser in the M34 session; checklist run from code and tests: PASS on Fit, Workflow, States and Accessibility; Layout and Same start need the screenshots). Done in M45

## M35: Customer-facing exposure (D-53)
Requested with D-53: the customer-facing services, with their own status and their hosts' status side by side, never combined.
- [x] Data: service field **Customer-facing** (Yes / No / Not assessed, default Not assessed; model, Alembic autogenerate migration, Details tab, preview → save with revision check, `updated_by`)
- [x] Domain: per customer-facing service its own installations by band and its hosts with software past end ("2 of 2 EOL"); ordered by criticality, then own status; host software never counts against the service. Missing data gains "Customer-facing Not assessed" for services. Unit tests
- [x] Summary: Customer-facing exposure panel (hovers with versions and the oldest end; empty state linking to Services); Status by service removed
- [x] Tests: no inheritance either way, ordering, empty state, Missing data group
- [x] Docs: SPEC, DESIGN, GLOSSARY (Customer-facing), help page, `.claude/rules/ui-design-system.md`; DECISIONS built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Summary with services marked and with none), the same dev data before and after (pending: no browser in the M35 session; checklist run from code and tests: PASS on Fit, Workflow, States and Accessibility; Layout and Same start need the screenshots). Done in M45

## M36: Priorities by record (D-54)
Requested after M35: upgrade work per service and platform instead of per product version, a roadmap that looks ahead only, and Where to focus narrowed by kind. No new data, no migration; every value computed in `domain/`.
- [x] Domain: `domain/support_roadmap.py` drops the past-end part of each row (`past_end`, `past_end_count`, `oldest_months_past_end`) and leaves out rows with no support end ahead; the glance's Past end tile keeps its count. Unit tests (a row whose software is all past end is gone; the quarters unchanged)
- [x] Domain: `domain/upgrades.py` record rows: per platform and per service (its own software only) the most urgent band of past end or EOL, ends within 6 months, Likely unsupported; versions due with their targets; the oldest end; ordered by band, earliest end, then criticality; first 5 and the total per kind. A record with only a confirmed newer release is left out. Unit tests (no inheritance either way, a shared software set counted once, ordering, the left-out case)
- [x] API: `PrioritiesView` gains the two panes and Where to focus's `kind` (all / platform / service, applied before paging); Platforms and Services list views gain an `upgrades` filter (the same bands, echoed for the chip); the Software page's Upgrades due filter unchanged
- [x] Priorities: roadmap without the Past end column; Upgrades due as two panes (Services, then Platforms: Record, Criticality, Status with versions due, Oldest; hovers with versions and upgrade targets; "All N on Services" / Platforms); Where to focus's Kind choice in its heading (view state and URL)
- [x] List pages: Upgrades due filter on Platforms and Services (removable chip, filter-menu entry); Software's Upgrades due filter added to its filter menu
- [x] Summary: the glance's Past end tile opens `/priorities?team_id=…#upgrades-due`
- [x] Tests: roadmap without past end, the panes and their links, the Kind filter (counts, Show all, paging, kept in the URL), list filters, the glance link
- [x] Upgrades due complements Where to focus (D-54 amended mid-M36, user): the panes leave out records with a default Where to focus suggestion ("7 of 9 with upgrade work", "All 9 with upgrade work on Platforms"); Where to focus's Why hover names each version's upgrade target. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY (Upgrades due, Support roadmap), help page (`#support-roadmap`, `#upgrades-due`, `#where-to-focus`), tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-54 built note
- [x] Summary without the headline and summary line (D-55, user, after M36): Roadmap at a glance opens the page. Tests, docs
- [x] Upgrade work joins Where to focus (D-56, user, after M36): rule Other upgrade work, no Upgrades due panel, "Every record with upgrade work" links. Tests, docs
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Priorities with Where to focus's Other upgrade work group and the Kind filter set, a list page with the Upgrades due filter, Summary without the headline and summary line), the same dev data before and after. Done in M45

## M37: Fold identical platform rows in Where to focus (D-57)
Requested after M36: one upgrade job across several hosts reads as one row. No new data, no migration; the fold, its key, counts and paging computed in `domain/`.
- [x] Domain: `domain/focus.py` folds platforms with the same first rule on view, criticality, Why versions (product, version, finding kind) and tag rules into one row (`FocusRow.members`: each member's ID, name and oldest end; the row's oldest end the earliest); never services; applied after Kind and Show other rules; a folded row keeps its first member's place. Unit tests (a fold, each key part breaking it, services never fold, order kept)
- [x] Domain: `domain/priorities.py` cuts the first 5 and pages of 10 by rows; `focus_count` and group counts stay records; add the row count for the footer. Unit tests (a fold never splits across pages, counts are records, the last page clamps)
- [x] API: `PrioritiesView` gains `focus_row_count`; `FocusRow` gains `members` (empty for one record)
- [x] Priorities: a folded row shows the first name link, "and N more" as a focusable hover naming the rest, "N platforms" as its kind line, and an expand chevron opening one child row per member (link, Oldest); the expanded set kept with the view; the footer "Showing 5 of 6 rows (9 of 12 records)", "Show all 12"
- [x] Tests: fold and unfold, the hover and the accessible names, expand kept in view state, footer and paging by rows, Kind Services shows no fold
- [x] Docs: SPEC (Where to focus), DESIGN (Where to focus), GLOSSARY (Where to focus), help page (`#where-to-focus`), tooltips (`whereToFocus`), `.claude/rules/ui-design-system.md`; DECISIONS D-57 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Priorities with folded rows, one expanded, the Kind filter set), the same dev data before and after (pending: no browser in the M37 session; checklist run from code and tests, see the session report). Done in M45

## M38: Where to focus without Show other rules (D-58)
Requested after M37: every rule that says something no other page does is on view; the rest leave Where to focus. No new data, no migration; the rules, counts and order computed in `domain/`.
- [x] Domain: `domain/focus.py` drops Assessment incomplete (`FocusRule.ASSESSMENT_GAP`, its label and fact use), fires Support unknown, release line likely unsupported for High+ only, and removes `DEFAULT_VISIBLE`, `default_visible` and the show-all filter in `shown`; `domain/priorities.py` and `report.home_focus_count` lose `focus_all`. Unit tests (resilience and Jira rows and tags on view, no assessment rule, a below-High quiet line only under Other upgrade work, folds meeting the new tags, rule order kept)
- [x] API: `GET /report/priorities` drops `focus_all` (ignored if sent); `PrioritiesView.focus_all` and `FocusSuggestion.default_visible` removed. Endpoint tests
- [x] Priorities: the checkbox removed; view state, `prioritiesHref` and the query lose `focus_all`; empty state "No record matches a rule."; record pages' Where to focus list unchanged in layout
- [x] Tests: frontend (no checkbox, tags for resilience and Jira by default, empty states, old `focus_all` URLs load), list pages' "N records to focus on" with the new count
- [x] Docs: SPEC (Where to focus, rules), DESIGN (Where to focus), GLOSSARY (Where to focus, Assessment incomplete if listed), help page (`#where-to-focus`: the rule lists), tooltips (`whereToFocus`, `focusCounts`), `.claude/rules/ui-design-system.md`; DECISIONS D-58 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Priorities with resilience and Jira tags, a folded row, the Kind filter set), the same dev data before and after (pending: no browser in the M38 session; checklist run from code and tests, see the session report). Done in M45 (Jira tags were removed in M39, rule tags in M40: reviewed as columns)

## M39: Where to focus without Heavy Jira activity (D-59)
Requested after M38: the Jira rule placed one record, repeated facts as tags, and counted tickets with no time window. No new data, no migration; the rules, counts and order computed in `domain/`.
- [x] Domain: `domain/focus.py` drops Heavy Jira activity (`FocusRule.JIRA_STRAIN`, its label, `MIN_TICKETS`, `UNPLANNED_SHARE_PERCENT`, `THIN_DOCUMENTATION`, the `TICKETS` / `UNPLANNED` / `PARTICIPANTS` / `DOCUMENTATION_COVERAGE` fact codes), `FocusInput.work`, the `work` arguments of `platform_inputs` / `service_inputs` / `platform_focus` / `service_focus` and `all_work`; `domain/report.py` callers follow. Unit tests (rule order of four, a record with many unplanned tickets and no other rule is not in Where to focus, folds no longer split by Jira tags, resilience rows keep their facts)
- [x] API: `FocusRule` without `jira_strain`; endpoint tests (no Jira facts in `focus_groups` or record pages' `focus`)
- [x] Frontend: `FocusRule` type, test helpers and mocks without `jira_strain`; record pages' Where to focus list unchanged in layout. Tests (no Jira tags, a resilience row's facts in the Why cell)
- [x] Docs: SPEC (Where to focus, rules), DESIGN (Where to focus), GLOSSARY (Where to focus), help page (`#where-to-focus`: the rule list), tooltips (`whereToFocus`), `.claude/rules/ui-design-system.md`; DECISIONS D-59 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Priorities without Jira tags, a folded row, the Kind filter set; Summary's headings without band shapes), the same dev data before and after. Done in M45

## M40: Where to focus columns instead of rule tags (D-60)
Requested after M39: the tags named whole rules and hid their facts in the hover. No new data, no migration; every cell computed in `domain/`.
- [x] Domain: `domain/focus.py` builds the Support cell (finding counts, then "N likely unsupported version(s)" from the cited lines, each with its hover), the SPOF and Observability values (only when a rule cites them) for every row; drops `FocusTag`, `FocusRow.tags` and `facts_text`; the fold key uses the columns' values (D-57); the rule label "Support unknown, version likely unsupported" in `schemas/common.py`. Unit tests (a High record with lifecycle findings, a Likely unsupported line, SPOF Yes and Observability Basic fills all three columns; a Low record with SPOF Yes shows "—"; a resilience-first row has an empty Support; folds split on a different SPOF or Observability value; the likely unsupported count's wording and hover)
- [x] API: `FocusRow` without `tags` / `facts_text`, with the new fields; endpoint tests (Priorities rows carry the columns; the new rule label)
- [x] Frontend: Where to focus table with Record, Criticality, Support, SPOF, Observability, Oldest (widths set in DESIGN), header hovers for the new columns, the diamond on the likely unsupported count, the Resilience cell below 36rem; folded and child rows unchanged; types, helpers and mocks. Tests (columns and "—", the hover text, the narrow Resilience cell, no tags)
- [x] Docs: SPEC (Where to focus), DESIGN (Where to focus: columns and widths), GLOSSARY (Where to focus), help page (`#where-to-focus`: the columns, the renamed rule), tooltips (`whereToFocus`, `focusWhy` → the Support column, new SPOF and Observability tips), `.claude/rules/ui-design-system.md`; DECISIONS D-60 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (IRRd with all columns filled, a folded row, a resilience-first row, the narrow Resilience cell), the same dev data before and after. Done in M45 (the Resilience cell became Assessment in M43, D-63)

## M41: Search and rule chips in Where to focus (D-61)
Requested after M40: find a version or record in Where to focus as on Completed work. No new data, no migration; narrowing, counts and folding in `domain/`.
- [x] Domain: `domain/priorities.py priorities_view` takes `focus_q` and `focus_rule`, narrowing the records before folding (`domain/focus.py` match: name, chip labels, finding product names, Likely unsupported versions; case-insensitive); counts, groups and pages from the narrowed set; roadmap, gaps and upgrade counts unchanged; `FocusRuleChip` labels in `schemas/common.py`. Unit tests (a version search keeps a whole fold, a name search keeps one member, a rule narrows to its group with the right counts, search and rule combine with Kind and team, the roadmap and gaps are unchanged, an empty result)
- [x] API: `GET /report/priorities` with `focus_q` and `focus_rule` (echoed; a bad rule is 422); endpoint tests
- [x] Frontend: Priorities toolbar with the search (debounced), rule chips and + Filter (Team), active filters with Clear all; view state and URL (`focus_q`, `focus_rule`), reset to page 1 on change, reset by links from Summary and the list pages; the panel's no-matches state with Clear filters. Tests (search sent and kept, a chip toggles, the active filters, Clear all, the empty state, the roadmap untouched)
- [x] Docs: SPEC (Priorities, Where to focus), DESIGN (Priorities toolbar), GLOSSARY (Where to focus), help page (`#where-to-focus`), tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-61 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (a version search across a fold, a rule chip, no matches), the same dev data before and after (pending: no browser in the M41/M42 session; checklist run from code and tests, see the session report). Done in M45

## M42: Support roadmap quarter chips and soonest-end sort (D-62)
Requested after M40: scan a long roadmap one or a few quarters at a time. No new data, no migration; narrowing, order and counts in `domain/`.
- [x] Domain: `domain/support_roadmap.py` gives each column a stable `key` ("2027-Q1", `later`), takes the picked keys (unknown ones ignored; none or all = everything) and a sort (`default` / `soonest`); returns only the picked columns, rows with an end in them and those ends; group counts from the narrowed rows; soonest orders each group by its earliest shown end, then today's order. Unit tests (one quarter, two quarters, later only, all five equal none, an unknown key, a row with ends only outside the picked quarters left out, the counts, soonest order and its tie-break, Roadmap at a glance unchanged)
- [x] API: `GET /report/priorities` with `roadmap_quarters` and `roadmap_sort` (echoed; a bad sort is 422); endpoint tests
- [x] Frontend: quarter chips and "All" in the Support roadmap heading, the Sort select at its right; only the columns sent; the narrowed empty line; the narrow "Support ends" column; view state and URL (`roadmap_quarters`, `roadmap_sort`); Roadmap at a glance quarter tiles link with their quarter picked. Tests (a chip toggles and is sent, several chips, All clears, sort sent, the columns rendered, the empty line, the tile links)
- [x] Docs: SPEC (Support roadmap, Roadmap at a glance), DESIGN (Support roadmap heading), help page (`#support-roadmap`), tooltips (`supportRoadmap`, a new one for the chips), `.claude/rules/ui-design-system.md`; DECISIONS D-62 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (one quarter, two quarters, soonest sort, the narrow layout, no ends in a quarter), the same dev data before and after (pending: no browser in the M41/M42 session; checklist run from code and tests, see the session report). Done in M45

## M43: Documentation replaces SPOF in Where to focus (D-63)
Requested after M42: show each record's documentation level; a single point of failure alone is no longer a rule. No new data, no migration; every cell computed in `domain/`.
- [x] Domain: `domain/focus.py` rule 2 is thin observability only (`FocusRule.CRITICAL_OBSERVABILITY`), `FocusFactCode.SINGLE_POINT_OF_FAILURE` removed; `FocusRow.documentation` / `documentation_thin` on every row, `assessment_short` for the narrow cell; the fold key uses Documentation. Unit tests (SPOF alone fires nothing, documentation on every row and its tone, the narrow words, folds split on Documentation not SPOF)
- [x] API: `FocusRow` without `spof` / `resilience`; the new rule label and chip word; endpoint tests
- [x] Frontend: Documentation column (13%) instead of SPOF, the Assessment narrow cell, header hovers; types, helpers and mocks. Tests (columns, tones, the narrow cell, no SPOF)
- [x] Docs: SPEC, DESIGN, GLOSSARY (Where to focus, SPOF), help page (`#where-to-focus`), tooltips, terms, `.claude/rules/ui-design-system.md`; DECISIONS D-63
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Documentation tones, the narrow Assessment cell, a folded row). Done in M45

## M44: Where to focus toolbar above its panel; quarter labels without the year (D-64)
Requested after M43. No new data, no migration.
- [x] Domain: `support_roadmap.quarters` labels "Q1" in the timeline's first year, "Q1 2028" later; unit tests
- [x] Frontend: the search, rule chips and their active filters in a toolbar just above Where to focus, the Team filter alone at the top, each with its own Clear all; tests (placement, the two sets, each Clear all), mocks with the new labels
- [x] Docs: SPEC, DESIGN, `.claude/rules/ui-design-system.md`; DECISIONS D-64
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (the two toolbars, the quarter chips and columns). Done in M45

## M45: Browser review of M24 and M27–M44
Carries the unchecked browser items from M24 and M27–M44; no new features. M30–M44 reworked Where to focus and Priorities several times, so this reviews each page as it is now (as M22 did), and an item a later milestone removed is noted as superseded. Same method as M21: headless Chromium (Playwright container on the compose network), light theme, 768, 1024 and 1440, the same dev data before and after any fix.
- [x] Review checklist (DESIGN.md §10) with screenshots: Summary, Priorities (Where to focus with its two toolbars, folds, search, rule chips, Kind filter; Support roadmap with quarter chips and soonest sort; Upgrades due), Platforms / Services / Software (search chip, Expand all, a shared set, Software and Upgrades due filters, Version hover), Missing data, Jira, help page, a platform and a service page (OBOM, copy button, release link, shared set). REVISE, fixed below; PASS after the fixes: no page scrolls sideways at 768, 1024 or 1440; nothing scrolls inside its box at 1024 or 1440 (Software and the service page no longer do); at 768 the list, record, Completed work and Jira Recent imports tables reach fit step 5 and scroll as before (§4). Scenarios: a version search across a fold, a rule chip, no matches with Clear filters, one and two quarters, Soonest end, a quarter with no ends, Kind Services with a team, Upgrades due and Software filters, a search chip, a Version hover open, a shared software set on the service page
- [x] Fixes:
  - Where to focus and the Support roadmap hid the other layout's cells with `display: none`, so every cell after one slid into the wrong column: at 768 Support and Assessment overlapped, the roadmap chip read "▲ 0."; wide, a blank column took the right edge and squeezed the shown ones ("4 Apr 21"). Those cells now stay in the row, empty and unpadded, over zero-width columns
  - Where to focus headers overlapped at 1024 ("Documentation" ran into Observability): the narrow layout now starts below 48rem (was 36rem), widths rebalanced, Oldest wraps between month and age, column heads truncate with their hover instead of overlapping
  - Summary cards: the names line ran past the card (and made Software scroll 29 px sideways at 1024); it truncates
  - Summary: Customer-facing exposure clipped "2 Unknown" and "2 of 2 EOL" at 1024 (cells wrap, Own software head truncates); By team's "Unplanned, Oct–Dec 2026" head ran out of the table at 768 (wraps, the range on one line) and "31%5 of 16" lost its space
  - Missing data: Not assessed pushed the Fix icons out of view at 768 and 1024 (fixed tables, Not assessed truncates with a tooltip, Runs on wraps, Team hides below 36rem with "Team hidden to fit")
  - Jira setup Components: Seen in was 8 px wide at 768 (Kind hides below 36rem with a note; Seen in breaks between project and date, never inside a date)
  - Completed work scrolled 398 px at 1024: it now hides Drivers, then Participants, to fit (Table settings names them)
  - Instance software tables and Software scrolled at 1024: at fit step 3 the Support ends band badge keeps only its shape (its word stays in the accessible name), and the chevron column drops its right padding
  - Data gaps line: the shape sat alone on its own line at 768; it stays beside the text
- [x] Frontend tests (WhereToFocus, Roadmap, Missing data, Jira updated for the new cells and split text); typecheck and lint clean; DESIGN, SPEC and `.claude/rules/ui-design-system.md` updated (48rem)
- [x] Check off the M24 and M27–M44 review items
- [ ] Still open: headless Chromium hides scrollbars, so the visible scrollbar at fit step 5 was checked by its class, not by eye; "0 records, most critical first" reads oddly when filters match nothing (copy, not layout); keyboard and focus paths were not re-run (unchanged since M22)

## M46: Container images and base images (D-65)
Requested after M45: the team's tool images (Ansible + Molecule; age) as image platforms, their base images as references that own their contents, multi-stage builds, unknown distros in Missing data. Reports treat images as platforms until M47 (D-66).
- [x] Domain: `PlatformCategory.IMAGE` (suffix `-image`), `PackageType.IMAGE`; a base image installation with a role (final | build) and an optional stage name, owning its contents as nested installations (as a chart owns its components); exactly one final stage per image platform (a blocking issue in the preview); the reference row's support end is the earliest of its contents', never a finding of its own; build-stage findings count like the final stage's and carry the role; Missing data's new group, base images with no content marked as their distro (`domain/gaps.py`). Unit tests, including no double count across stages that share a distro
- [x] Data: the new enum values, base image fields (tag, optional registry and digest, role, stage name) on installations (models, Alembic autogenerate migration), `created_by` / `updated_by` on every write
- [x] API: platform create and edit carry base images and their contents through preview → save with a revision check (409); Platforms list `category` filter; report snapshot rows for references and contents; Missing data group; endpoint tests
- [x] Catalog: image products (repository such as `docker.io/library/python`, no lifecycle source of their own); create from the platform editor's Add base image
- [x] Frontend: Image in the category choices; on image platforms the Software step and tab show Base images (reference rows: reference, role, stage; Add base image; Add content under each, one marked as the distro) and Tools in this image; a hint on a floating variant with no distro ("Pin the distro, such as -slim-bookworm"); reference rows with nested contents and a "build stage" tag on the platform page and expanded rows; Category filter on Platforms; Missing data panel. Tests (editor, 409, rows, filter, panel states)
- [x] Docs: SPEC, DESIGN, GLOSSARY (Image platform, Base image, Build stage, Final stage), help page and tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-65 built note
- [x] Dev data: one image platform with two stages (for example `ops-age-image`: `golang:1.23-alpine3.20` build, `alpine:3.20` final, age 1.2.1) and one with a floating `-slim` base, then `scripts/db_dump.sh`. Done: `ops-age-image` and `ops-ansible-image` (`python:3.12.16-slim`, no distro); evidence refreshed
- [x] Follow-up (D-66 note, user): base images on the Software page (listed, never counted), their product page, catalog Used counts, the Platforms Software filter; Container image labels and filters (Inventory chips, catalog Type, `lib/kinds.ts`, catalog `from_contents`). Tests
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (the image editor's Base images section, a multi-stage platform page, the Missing data group), the same dev data before and after (M69: the Base images editor and image platforms are superseded by M58; the Missing data group reviewed as it is now, PASS)

## M46b: Operating system flag (D-67)
Requested after M46, before M47.
- [x] Domain and data: `operating_system` on software products (Alembic autogenerate migration), dropped for non-software; `ChangeContext.os_products`; preview warnings `os_layer_not_os`, `os_as_layer` (warn, never block; added or changed entries only); `SoftwareRow.operating_system`, `CatalogEntry.operating_system`. Unit tests
- [x] Frontend: catalog editor checkbox; OS-first pickers for a platform's Operating system and the Distro column (`ProductOptions`); "operating system" on Software rows; catalog Operating system chip. Tests
- [x] Docs and dev data: SPEC, DESIGN, GLOSSARY, help and terms; RHEL, CentOS, Alpine and Debian marked, `scripts/db_dump.sh`
- [x] Review checklist (DESIGN.md §10) with screenshots of the catalog editor, the platform editor's OS picker and the Software page (M69: reviewed as it is now, PASS after M69's fixes)

## M47: Images as their own kind in reports (D-66)
Requested after M46. Depends on M46's image platforms.
- [x] Domain: a record kind for image platforms (`platform` excludes images); Where to focus `focus_kind` `image`, folding only within a kind; the Support roadmap's "Container images by base image" group (rows per base image product, ends from contents, build stages included); Summary splits (By team, Risk by criticality, Roadmap at a glance) and "Every record with upgrade work" by kind; Completed work kind filter. Unit tests (no image in a Platforms count, folds never mix kinds, a build-stage end on the roadmap)
- [x] API: `focus_kind=image`, the roadmap group, kind splits in the Summary and Priorities views, Completed work `kind`; endpoint tests
- [x] Frontend: Kind control All / Platforms / Container images / Services on Where to focus and Completed work; "Container image" kind lines; the roadmap group and its links (Platforms filtered to Container image and the base image); Summary accessible names and hovers with the split; links to Platforms filtered to Container image. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY, help page and tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-66 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Where to focus with Container images picked, the roadmap group, Summary with images, Completed work with the Kind filter), the same dev data. REVISE, fixed: the 2028+ chip ran 23 px out of its cell at 1024 (its name hidden); later chips now wrap the date under the name and between month and year. PASS after: no page or table scrolls sideways at 768, 1024 or 1440
- [x] Added in the build: a Tools in images roadmap row (software outside the base images), `listHref` category; tests `test_image_kind.py`, `test_images_api.py`, `ImageKind.test.tsx`
- [x] Still open: the Platforms list cannot exclude images, so platforms-only counts link to a list that also holds images (D-66 built note) (superseded: M58 removed image platforms)

## M48: Container images on service software (D-68)
Requested after M46b. Depends on M47. Example: IRRd's PostgreSQL container (`postgres:16.4-bookworm`: PostgreSQL 16.4, Debian 12) on `irrd-iad-instance` and `irrd-sea-instance`.
- [x] Domain: base image references and contents on instance software and shared software sets (one role, no stages); D-65's rules per instance or set; a preview warning when a product is inside an image and also listed beside it; reference rows display only (never a finding or count); `base_image_distro_missing` covers services; the Software page's base image rows list instances. Unit tests (no double count across instances sharing a set, findings on the service only, never on the host platform)
- [x] Data and API: instance installations carry `base_image` and `owner_image_installation_id` (Alembic autogenerate migration if the columns need it), service preview → save with a revision check (409), snapshot rows for references and contents, `created_by` / `updated_by`; endpoint tests
- [x] Frontend: the service editor's instance software and software sets offer Add container image (the Base images editor without Role or Stage name); the service page OBOM and expanded rows show the reference over its contents; Missing data rows for services. Tests (editor, 409, rows, panel)
- [x] Docs: SPEC, DESIGN, GLOSSARY, help page and tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-68 built note
- [x] Dev data: IRRd's PostgreSQL as `postgres` image with PostgreSQL and Debian inside, on both instances, then `scripts/db_dump.sh`
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (the service editor's container image group, the service page OBOM, the Missing data panel). REVISE, fixed: at 768 Missing data's base image table squeezed Record and Image to one or two letters; Team now hides below 36rem ("Team hidden to fit") and Stage or instances truncates with a tooltip. PASS after: no page scrolls sideways at 768, 1024 or 1440
- [x] Added in the build: `container_image_chart` (an image or its content under a chart) and `image_as_software` for a container image as a runtime dependency; no migration was needed
- [x] Follow-up (D-68 image-name note, user, 2026-12-29): the catalog's Image field takes the `docker pull` name or a Docker Hub link and stores the full repository (`domain/image_names.py`); a typed tag or digest gets an info note (`image_tag_not_stored`), an unreadable name blocks; a base image Tag field holding the whole name keeps only the tag (`image_tag_split`) or blocks when it names another image (`image_tag_other_image`); a Distro column tooltip; an image may share a software product's name (ID suffix `-image`, the duplicate note by type). Tests

## Follow-up: Catalog bulk removal (D-69, 2026-12-29, user)
- [x] API: `/changes/remove-batch/preview` and `/save` (catalog product removals only, one transaction, a revision check each: 409 stale, 422 blocked); `CatalogEntry.revision`. Endpoint tests
- [x] Catalog page: checkbox column, bulk bar with Remove…, a dialog listing To remove and Kept, still installed; the shared Checkbox's mixed state shows a dash. Tests (selection, preview, partial removal, 409)
- [x] Docs: SPEC, DESIGN, `.claude/rules/ui-design-system.md`, DECISIONS D-69
- [x] Follow-up (user): image reference rows show the image name under Product and the tag under Version (record pages and expanded rows). Tests
- [x] Review checklist (DESIGN.md §10), light-theme screenshots at 768, 1024 and 1440 (the list with a selection, the dialog). PASS: the dialog fits at each width; at 768 the list scrolls sideways as it did before (Type and Used hide to fit first, D-38), the checkbox column adds 40 px

## M49: Base image contents from the tag (D-70)
Requested 2026-12-29 (the optional "Base image contents from the tag", D-65 later). Example: `postgres:15.20-trixie` suggests PostgreSQL 15.20 and Debian 13 for the user to tick. No migration.
- [x] Domain (pure): `domain/image_contents.py` proposes contents from a known repository's tag (python, postgres, golang, node, debian, ubuntu, alpine; Debian, Ubuntu codenames and `alpineX.Y`), matched to the catalog by endoflife.date source then name and to what is inside (new, inside, differs, not in the catalog), with a note when the tag names no version; unknown repositories propose nothing. A tag change leaving `image-tag` contents the new tag does not say warns (`image_tag_contents_changed`). Unit tests
- [x] API: `POST /images/contents` (read-only); `VersionProvenance.IMAGE_TAG` through preview → save (409); endpoint tests
- [x] Editor: "Suggested from the tag" under each base or container image's Inside (checkbox per suggestion, Image tag provenance badge, Add ticked, a link to add a missing product with `/catalog/new?name=…&find=1`); the badge beside Version on rows from the tag, reset to manual when typed over. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY, help page (`#base-images`), terms, `.claude/rules/ui-design-system.md`, `.claude/rules/domain-invariants.md`; DECISIONS D-70
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 on IRRd's `postgres:15.20-trixie` (one inside, one new; Debian ticked and added, its badge beside Version, the pin hint gone; the tag changed to `16.4-slim`: a differing version, Add ticked disabled), the same dev data before and after. REVISE, fixed: the tag's no-distro note repeated the pin hint (dropped), and Add ticked looked enabled with nothing ticked (now disabled). PASS after: no page or box scrolls sideways at 768, 1024 or 1440. Still open: at 768 the contents table's Product select was already narrow ("Postgr…") and the badge narrows it a little more; the not-in-catalog line was checked by tests only (no golang product in dev data)

## M50: Base images from a Dockerfile (D-71)
Requested 2026-12-29 (the optional "Dockerfile reading and registry tags", first half; the user split it: registry tags are M51). Image platforms only. No migration, no new stored data.
- [x] Domain (pure): `domain/dockerfile.py` reads FROM lines after parser directives, comments, continuations and heredoc bodies; global ARG defaults (the `${X:-w}` forms; an ARG with no default leaves the line unread); stage names; scratch and earlier-stage FROMs add no image; the root image of the last stage is final, the rest build (a scratch final gets a note); untagged reads as `latest` with a note; matched to catalog images by repository, then by name through a mirror, and to the draft by stage name, else image and role (new, inside, differs, not in the catalog). Unit tests
- [x] API: `POST /images/dockerfile` (read-only, 256 KB, 422 above); endpoint tests
- [x] Editor: Read a Dockerfile… beside Add base image (platform variant only): file picker and text box, Read, a fixed-column table with a checkbox per new or differing reference, Add ticked (new rows, or the differing row updated with its contents kept), a final-stage clash note, "Add it" links to `/catalog/new?type=image&image=…` (the Catalog prefills the repository). Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY, help page (`#base-images`), `.claude/rules/ui-design-system.md`; DECISIONS D-71 (and D-72 planned)
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (a multi-stage Dockerfile with ARG defaults and `--platform`: python final differing from the draft's `3.12.16-slim`, golang not in the catalog, `FROM base`; after Add ticked the tag, stage name and Suggested from the tag updated), the same dev data before and after. REVISE, fixed: at 768 the Image column cut `python:3.12.16-slim…` (Stage and Role narrowed). PASS after: no page or dialog scrolls sideways at 768, 1024 or 1440. Still open: the local database lacked the seed's image platforms (not restored, to keep local edits), so a stand-in image platform was served to the browser; keyboard path checked by tests only

## M51: Newer tags from Docker Hub and Quay (D-72)
Planned 2026-12-29 (the optional milestone's second half; the user split the other registries off as M51b). Depends on M50. The image is the upgrade unit (user): a newer tag is the image row's version currency, counted in Updates available; contents point to the image instead of counting their own updates. Never a support finding, band or lifecycle rule.
- [x] Plan: tag comparison (distro fixed, same line and newest line, unnamed suffixes ignored), the rebuilt-digest note, Tags not checked, failures in the refresh results (D-72, user, 2026-12-29)
- [x] Providers: `providers/dockerhub.py`, `providers/quay.py` (anonymous, name-filtered tag queries, push dates and digests, paging capped; 429 → a refresh failure naming the registry). Tests with recorded responses (built: `tags(repository, name_filter)` and `tag(repository, name)` → `schemas.evidence.ImageTag`; 5 pages of 100; responses recorded 2026-12-29 from `library/postgres` and `prometheus/prometheus`)
- [x] Domain (pure): a tag's version, distro and suffixes; the newest tag in the line and the newest line among fetched tags (suffix rule, floating tags compare nothing); the image row's currency (`domain/currency.py`); the rebuilt-digest note; contents' updates marked as coming with the image and left out of update counts; Tags not checked with the image counted once as unconfirmed. Unit tests (no double count across an image and its contents, support ends unchanged, `-slim` ignored and required, another distro never suggested) (built: `domain/image_tags.py`, `currency.image_currency`, `counts_as_update` / `has_update`, `images.mark_contents`; the arrow is the newest tag in the line only, the newest line is the parentheses alone; a floating or not-yet-fetched tag reads as Tags not checked; base image rows count only in Updates available and Upgrades due on the Software page, never in band cards; `ImageTagsEvidence` and the snapshot fields are in place for the Evidence step)
- [x] Evidence: run on Refresh evidence for each image product's tag lines in use; stored as release evidence for the image product with the installed tag's digest (Alembic autogenerate migration only if a column is needed); snapshot rows carry the newest tags and the note (built: a `tags` job per image product with tags in use on Docker Hub or Quay, source `dockerhub:<path>` / `quay:<path>`; one `ImageTagsEvidence` row per product in `evidence_records`, no migration; installed tags a line query missed are fetched on their own for the digest)
- [x] Frontend: the image row's Version indicator (`15.20-trixie → 15.21-trixie (19.0-trixie)`, link and copy button on record pages and expanded rows; the push date in its hover), "Rebuilt since your digest was recorded", "Tags not checked" with its hover, the content rows' "Upgrade the image" / "No newer tag yet" / "Comes with the image; check the image for a newer tag" in place of their own indicator, the base image's Software row; Updates available and Upgrades due counts from the backend. Tests (built: `ImageTagCell` and `VersionCell` (`kind: base_image`, `image_update`, `tags_not_checked`), `RebuiltTag`, unconfirmed entries in the updates hover; the push dates come in the backend's hover note; help page `#base-images` updated; tests in `tests/frontend/ImageTags.test.tsx`); amended 2026-12-29 (user): content rows show the version alone, no indicator beside it
- [x] Docs: SPEC, DESIGN, GLOSSARY, help page and tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-72 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (local data after Refresh evidence: IRRd's container image `postgres:14.3-bullseye` → `14.18-bullseye (17.5-bullseye)`, PostgreSQL and Debian inside it; Services expanded, both hovers, the keyboard path, Software with Updates available). REVISE, fixed: at 1024 the expanded image row made the table scroll sideways (Version 265 px; now the shared `-bullseye` hides at fit steps 2 and 3, the full tags in the hover, name and Copy); the updates hover and the content hover named the catalog product (PostgreSQL) instead of the image (postgres). PASS after: no page scrolls sideways at 768, 1024 or 1440; the table fits at 1024 and 1440 expanded; keyboard reaches the tag hover, its tags link, Copy and each content's hover. Still open: at 768 the Services table scrolls inside its frame after every fit step, collapsed too (538 px needed in 462), as before M51

## M51b: Tags from other registries and the official-images list (D-72)
Planned 2026-12-29 (split from M51 by the user). Depends on M51.
- [x] Provider: the standard registry API (`/v2/<name>/tags/list` with the anonymous token flow, `Link` paging capped; a manifest `HEAD` for the digest) for public registries other than Docker Hub and Quay; a login demanded → Tags not checked ("needs a login"). Tests with recorded responses (built: `providers/oci.py`, `Http.head`, source `registry:<host>/<path>`; 20 pages of 1,000, more → Tags not checked; Artifact Registry's upload dates and digests used; recorded 2026-12-29 from ghcr.io `dexidp/dex` (4 pages, signature tags trimmed) and `registry.k8s.io/pause`; checked live against ghcr.io, registry.k8s.io, public.ecr.aws and mcr.microsoft.com)
- [x] Provider: the Docker official-images list (`library/<name>` from `docker-library/official-images`) for Docker Hub official images; the installed tag missing from it → "No longer rebuilt" (a note only). Tests (built: `providers/official_images.py`, `ImageTagsEvidence.official_tags`; an unreadable list drops only the note; recorded `library/postgres`)
- [x] Domain and frontend: "No push date known" where a registry gives no dates; the No longer rebuilt note on reference rows. Tests (built: `image_tags.kept`, `no_longer_rebuilt`, `Upstream.official_name`; `EvaluatedBaseImage.no_longer_rebuilt`; `NoLongerRebuiltTag` beside Rebuilt in `ImageTagCell`)
- [x] Docs: SPEC, DESIGN, GLOSSARY, help page and tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-72 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (not run: no browser tools in the build session; local data after Refresh evidence has IRRd's `postgres:14.3-bullseye` → `14.18-bullseye (17.5-bullseye)` with No longer rebuilt, checked through the API) (M69: reviewed as it is now, PASS after M69's fixes)

## M52: Upgrade targets for products inside an image (D-72 amendment)
Planned 2026-12-29 (user, after M51b). Depends on M51b. Where to focus's Support hover and record pages' findings (D-54) still say "upgrade to 12.15" for Debian 11 inside `postgres:14.3-bullseye`, though a product inside an image can only change with the image (D-72). No new stored data, no migration; no change to counts, bands, rules or the Support roadmap.
- [x] Domain (pure): a finding inside an image (image platform stage or a service's container image) carries its image reference (`postgres:14.3-bullseye`) and an image-based target from the image's tag evidence: "postgres 14.18-bullseye brings 14.18" when the newer tag in the line has a newer version of the product that clears the finding (known only where the tag names the product's version or distro, D-70: `14.18` is PostgreSQL 14.18, `bullseye` is Debian 11); when the tag says nothing about that product, "upgrade the image (newest in its line: 14.18-bullseye)" without claiming a fix, "no -bullseye tag fixes it; the image needs a newer line or distro" when the line's tags can't clear it, "tags not checked" when the image's tags weren't compared; the finding sentence names the image ("Debian 11 in postgres:14.3-bullseye: Support ended …"), beside "(build stage)". Unit tests (IRRd's Debian 11 and PostgreSQL 14.3; a fixing tag; tags not checked; a build stage; a finding shared by two stages counted once as before; plain software unchanged)
- [x] API and snapshot: `Finding` gains the image reference and target fields; Where to focus's `FocusChip` / Support hover sentences, record pages' findings and Customer-facing exposure's hovers use them. Endpoint tests
- [x] Frontend: renders the backend's sentences only (no wording built in TypeScript); types updated. Tests (the hover's accessible name)
- [x] Docs: SPEC (Where to focus Support hover, findings), GLOSSARY if a term changes, help page `#base-images` and tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-72 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Priorities with IRRd's hover; the IRRd service page findings; not run: no browser tools in the build session; the dev data's IRRd hover and findings were checked through the API) (M69: reviewed as it is now, PASS after M69's fixes)

## M53: Image builds in the catalog (D-73)
Planned 2026-12-29 (user, after M52). Depends on M52. The catalog side only: builds are defined and edited but nothing runs them yet, so no report changes.
- [x] Domain (pure): an image product's source (external or custom); a build per tag: external (contents, one marked as the distro) or custom (base build, added software, build stages, optional build date and digest); the base chain resolved (external or custom bases, a cycle blocks); a build's full contents (base chain plus added software, each marked as from the base or added); which build is newer (version first with D-72's line rules, then build date; tags with no version by date). Unit tests (calendar and semantic versions; the `2026.11.4` hotfix after `2026.12.1`; a rebuild of one version by date; a chain of two custom builds; a cycle)
- [x] Data: build tables (Alembic autogenerate migration), `created_by` / `updated_by` on every write; image product source field (existing image products default to external)
- [x] API: builds through preview → save with a revision check (409), impact warnings (a base build in use, a build removed while referenced, contents differing from what the tag names, D-70); saving rebuilds the report snapshot. Endpoint tests
- [x] Frontend: the image product's Builds section in the Catalog (add, edit, remove each build; an external build's contents with D-70's "Suggested from the tag"; a custom build's Base build picker, Added software, Build stages, Build date); Read a Dockerfile… on a custom build (D-71's dialog: `FROM` lines give the base build and build stages). Tests (states per DESIGN §7)
- [x] Docs: SPEC, GLOSSARY (build, external, custom), help page, tooltips, DESIGN, `.claude/rules/ui-design-system.md`; DECISIONS D-73 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Catalog with `python:3.12.16-slim` and `arin-irrd4:2026.12.1` / `2026.11.3`; not run: no browser tools in the build session; the dev data has both images' builds, saved through the API, and `GET /images/builds` shows arin-irrd4's contents from the base) (M69: reviewed as it is now, PASS after M69's fixes)

## M54: Services run builds; Local host (D-73)
Planned 2026-12-29. Depends on M53. Old service container image rows (D-68) keep working until M57 migrates them.
- [x] Domain (pure): a software set names the image and a default build; an instance's own build wins; an instance's software is its build's contents (through the base chain), each an ordinary installation with its own evidence and its image and build named; counting on the service, once per software set, split by instance where instances run different builds; findings name the build ("IRRd 4.2.8 in arin-irrd4:2026.11.3 on IRRd SEA"); a platform never holds an image (blocking); Local host never flagged for a missing OS or orchestration layer. Unit tests (IRRd IAD on `2026.12.1` and SEA on `2026.11.3` showing their own versions; one shared build counted once; a direct external build such as `postgres:14.3-bullseye`; Local host with no OS gap)
- [x] Data: the instance's build field and the software set's image reference to a catalog build (Alembic autogenerate migration); Local host platform category
- [x] API and snapshot: services save builds through preview → save (409), warnings for a build not in the catalog or an instance on an older build than the set's default; report views, record pages, Where to focus, Software page and Missing data read builds. Endpoint tests (built: a build not in the catalog blocks, as M53's `build_ref_unknown` does, rather than warns; `build_run_by_service` blocks removing a build a service runs; interim until M55, a custom image has no tag check and its contents keep their own updates)
- [x] Frontend: the service editor's software set picks an image and build from the catalog (no contents typed); each instance's Build field; the OBOM shows the build over its contents, from the base or added; Local host in the platform editor's Category with no OS field required. Tests
- [x] Docs: SPEC, GLOSSARY (Local host), help page, tooltips, DESIGN, `.claude/rules/ui-design-system.md`; DECISIONS D-73 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (the IRRd service with IAD and SEA on different builds; a Local host platform; not run: no browser tools in the build session) (M69: reviewed as it is now, PASS after M69's fixes; the dev data has no Local host platform and IAD and SEA both run 2026.12.1, so Local host was seen in the platform editor with Category switched and not saved)

## M55: Upgrade rules for builds (D-73)
Planned 2026-12-29. Depends on M54.
- [x] Domain (pure): a custom image's update is the newest build in the instance's line, then the newest overall (by version, then date); an external build keeps D-72's registry tags; contents from the base upgrade through the base's newer tag ("rebuild arin-irrd4 on python 3.12.17-slim"), software the team added is its own update ("upgrade to 4.5.6") counted on its own, products that came with an external image through its newer tag (M52); M52's upgrade targets extended to builds ("arin-irrd4 2026.12.1 brings 4.2.9"); an image's support still only from its contents, never Unknown because of added software with no date. Unit tests (SEA's newer build; IRRd's own release counted once; a base rebuild target; the hotfix line; a build with no version; no double count across a build and its contents) (built: `domain/build_upgrades.py`; the arrow is the newest build in the line, else the newest overall; only the direct base carries a currency; the base doesn't count when the arrow build already runs it)
- [x] API and snapshot: Updates available, Upgrades due, Where to focus's Support hover and record pages use the new targets. Endpoint tests (built: `EvaluatedBaseImage.base` (`BuildBase`), `EvaluatedInstallation.through_base`, `UpdateItem.rebuild_of`; the base on the Software page; no migration)
- [x] Frontend: the build row's Version indicator (`2026.11.3 → 2026.12.1`, no registry link for a custom image), the base's newer tag on the build's base row, added software with its own arrow. Tests (built: a "base" row between the build and its contents, `BuildBaseName`, `contentImage`; `tests/frontend/BuildUpgrades.test.tsx`)
- [x] Docs: SPEC, help page `#base-images`, tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-73 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Priorities with IRRd's hover; the IRRd service page; not run: no browser tools in the build session) (M69: reviewed as it is now, PASS after M69's fixes)

## M56: Helm charts deploy builds (D-73)
Planned 2026-12-29. Depends on M55.
- [x] Domain (pure): a chart's components are the image builds it deploys, each with its contents; an external chart's newest version names its images (D-34's declared images) and its components compare with them ("chart 96.10.0 brings 3.18.0"); a custom chart's builds are recorded or read from its uploaded archive; an instance's build from the chart's values (`image.tag`, provenance `helm-values`), stale chart context as today (D-27); a hand-entered build under a custom chart prompts a check when the chart's version changes (D-44 point 3). Unit tests (kube-prometheus-stack's images as builds; a custom chart running `arin-irrd4`; values naming the build; a chart version change) (built: `domain/chart_builds.py`; only an external image follows the chart, a custom image keeps the team's builds)
- [x] Data: a chart component's reference to a catalog build (Alembic autogenerate migration); existing chart-owned software rows keep working until M57 (built without a migration: the reference is the chart-owned row's image product and its recorded version as the tag)
- [x] API: chart installations save builds through preview → save (409); Helm discovery proposes builds from a chart's images, each a candidate with an explicit checkbox and provenance badge. Endpoint tests
- [x] Frontend: chart components as builds in the chart installation (configured inside the chart, as today); discovered images listed apart from existing builds. Tests
- [x] Docs: SPEC, GLOSSARY, help page, tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-73 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (a service with an external chart and one with a custom chart; not run: no browser tools in the build session) (M69: reviewed as it is now, PASS after M69's fixes)

## M57: Migrate image platforms and copied contents (D-73)
Planned 2026-12-29. Depends on M56. The user runs the dry run, reads it, and confirms before anything is written.
- [x] Domain (pure): the migration plan: each image platform → a custom image product with one build (base images as base build and build stages, tools as added software) and a service on a Local host platform running it (team, criticality, assessments and Jira component moved); each service container image's copied contents → an external build (identical tags merged; differing contents listed for the user); chart-owned software rows → builds where the chart's images name them. Unit tests (the ops-age tool image; IRRd's `postgres:14.3-bullseye`; two services with differing contents for one tag) (built: `domain/image_migration.py`; also a chart component, a two-image set, a base differing from the catalog)
- [x] Maintenance command: dry run listing every change, then apply in one transaction with `created_by` / `updated_by`, rebuilding the report snapshot; nothing removed until confirmed. Tests (built: `python -m tps.maintenance.images_to_builds [--apply]`; a blocking issue rolls the run back; tried on a throwaway copy of the dev data, not on `tps`)
- [x] Data: IRRd moved inside `arin-irrd4` (added software IRRd under the custom builds) by the user after the migration; the user regenerates `data/dev_seed.sql` with `scripts/db_dump.sh` (done in M58 through the API at the user's choice: IRRd's set runs `arin-irrd4`, PostgreSQL moved to an "IRRd database" set running `postgresql-image:14.3-bullseye`; the dump is the user's)
- [x] Docs: SPEC, a migration note on the help page; DECISIONS D-73 built note
- [ ] Review checklist (DESIGN.md §10): the dry run's output and the migrated records (dry run read on the dev data in the build session; the migrated records after the user applies it)

## M58: Remove image platforms and the image kind (D-73)
Planned 2026-12-29. Depends on M57 (run on the user's data first).
- [x] Domain and API: remove image platforms (category `image`, D-65's base image rows on platforms), images as their own kind (D-66: `focus_kind` and Completed work's `kind` back to all / platform / service, "N container images" in counts and hovers, the Support roadmap's "Container images by base image" group), and service software sets that copy contents (D-68's owned content rows); a platform holding an image blocks. Alembic autogenerate migration for dropped columns. Tests updated
- [x] Frontend: the Kind controls without Container images; Summary and Priorities counts; the platform editor without Base images; the Platforms Category filter without Container image; Missing data's Base image distro unknown reading builds. Tests updated
- [x] Docs: SPEC, DESIGN, GLOSSARY, help page, tooltips, `.claude/rules/ui-design-system.md` (D-65, D-66, D-68 entries marked replaced by D-73); DECISIONS D-73 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Priorities, Summary, Completed work, Platforms; not run: no browser tools in the build session) (M69: reviewed as it is now, PASS after M69's fixes)

## M59: A software set runs several containers; Helm release names (D-74)
Planned 2026-12-29. Depends on M58.
- [x] Data: `ComponentProfile.containers` (name + build) replacing `image`, `ServiceInstance.container_builds` (container name → tag) replacing `build_tag`; Alembic autogenerate migrations (add the new columns; existing values moved through the inventory write path, each set's image becoming one container named after its image, with `created_by` / `updated_by`; then drop `component_profiles.image_build` and `service_instances.build_tag`)
- [x] Domain: expansion per container (`build:<container>:<image>:<tag>`, two containers of one image and tag apart); counting once per set, or per instance where an instance overrides a build; shared-set grouping only for instances running the same builds; Missing data names the container. Preview rules `container_name_twice`, `container_name_format`, `instance_build_unknown_container`, `helm_release_twice` (one cluster platform: within a set, a shared set on two instances there, or two services), D-73's rules per container. Tests (IRRd with `irrd` + `postgres` on one VM and SEA overriding `irrd`; one image in two containers; two releases of one chart in one namespace and in two; a release name and namespace repeated across two services on `iad-okd-primary`)
- [x] Frontend: the set's Container section becomes Containers (one row per container: Name, Image, Default build, a trash icon; Add container), one Build select per instance per container ("Default (tag)" first); the service page and expanded rows name each container over its build's contents; Missing data's Container column; tooltips. Tests updated
- [ ] Dev data: IRRd as one set running `irrd` (`arin-irrd4:2026.12.1`) and `postgres` (`postgresql-image:14.3-bullseye`) on IRRd IAD and IRRd SEA (SEA overriding `irrd` to `2026.11.3`); the "IRRd database" set and its two instances removed; nginx once its image is in the catalog (asked of the user). The user regenerates `data/dev_seed.sql` with `scripts/db_dump.sh` (done 2026-12-29 except nginx: its catalog image `nginx-official-image` has no build yet)
- [x] Docs: SPEC, DESIGN, GLOSSARY (Container, Helm release), help page, `.claude/rules/ui-design-system.md`; DECISIONS D-74 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Services with IRRd expanded, the service editor's Containers) (not run in the build session: no screenshots taken) (M69: reviewed as it is now, PASS after M69's fixes)

## M60: Read a compose file (D-74)
Planned 2026-12-29. Depends on M59.
- [x] Domain (pure, `domain/compose.py`): safe YAML load up to 256 KB; `services` keys as container names; `image` after `${VAR}` defaults (unset with no default → unread, noted); `build` without `image` → built here; untagged → `latest` with a note; `profiles`, `extends`, `include` noted, not followed; matching to catalog images by repository and to their builds by tag; against the draft's containers by name (new, already there, differs, not in the catalog, tag not a build). Unit tests (IRRd's compose with irrd, postgres and nginx; a `${PG_TAG:-14.3-bullseye}` image; a `build:`-only service; a 300 KB file refused; invalid YAML)
- [x] API: `POST /services/compose` (read-only; the draft's containers in, references out; a larger body 422). Tests
- [x] Frontend: Read a compose file… in the Containers section, a dialog in Read a Dockerfile's style (file picker, text box, Read; a fixed-column table: checkbox only for new or differing tickable services, Service, Image (as written in its tooltip), Build, Status; links for an image not in the catalog and a tag not a build); Add ticked updates the draft's containers. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY, help page, `.claude/rules/ui-design-system.md`; DECISIONS D-74 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (the dialog with IRRd's compose file) (not run in the build session: no screenshots taken) (M69: reviewed as it is now, PASS after M69's fixes)

## M61: Chart versions in the catalog; services pick a version (D-76, D-75)
Planned 2026-12-29. Depends on M60. Replaces the earlier M61 (D-75 alone), folded into D-76.
- [x] Check first (read-only, on the user's data): every installation owned by a chart, its product's package type, and the chart versions services run; plain software under a chart is turned into builds by hand with the user before the apply
- [x] Data: `ChartVersion` (`version`, `images: [{name, build, subchart}]`, `release_date`) on Helm chart products (`chart_versions`), `image_source` for charts (External / Custom), `ChartInstallation.image_builds` (image name → tag); Alembic autogenerate migration for new columns; `python -m tps.maintenance.chart_versions` (dry run; `--apply` through `inventory.write_draft` / `stamp`, checked as a save, then a snapshot rebuild): versions from the services' chart components, other services' differences as overrides, External with a release source else Custom, owned installations removed; plain software under a chart stops the apply
- [x] Domain: chart version expansion per image (`chart:<chart_installation_id>:<name>:<image>:<tag>`), counting once per set or per instance; preview rules `chart_version_not_in_catalog`, `chart_image_unknown`, `chart_image_not_build` (D-75, blocking), `chart_image_name_twice`, `chart_override_check` (warning, replacing `chart_manual_components`), a custom chart's release source dropped (`fields_no_longer_apply`), an external chart with no release source (warning); removing a chart version a service runs blocks; `chart_build_content_beside` and D-44 point 2's upstream basis removed; the chart's update from the newest catalog version (custom) or D-34 (external), "brings" read from the catalog version first. Tests (RRDP custom 1.0.3 → 1.0.4 bringing nginx 1.30.9; two services on one kube-prometheus-stack version counting each image once per set; a values override; an override left over after a version change warns; plain software in a chart version blocks)
- [x] API: chart versions through the product's preview → save (409); a service's chart version and overrides through the service's; Discover proposes a chart version's images (ticked into the catalog) and a service's overrides (from imported values); `POST /helm/add-component` removed. Tests
- [x] Frontend (minimum to keep editing working): the service's chart picks Version from the catalog's versions and shows its images read-only with a Build override select each ("Default (tag)" first); Add component removed. Tests updated
- [x] Dev data: run the command on the user's data (dry run, then `--apply`); the user regenerates `data/dev_seed.sql` with `scripts/db_dump.sh` (command applied 2026-12-29; the dump is the user's)
- [x] Docs: SPEC, DESIGN, GLOSSARY (Chart version), help page, tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-34, D-44, D-75 marked reworked by D-76, D-76 built note

## M62: Chart versions in the editor; New build… and New chart version… (D-76)
Planned 2026-12-29. Depends on M61.
- [x] Catalog: a chart's Details gets Where does it come from? (External / Custom, the image control's style, a one-line hint); its Versions tab (`?tab=versions`): one bordered group per version (Version, Release date, Images: Name, Image, Build selects, a "from subchart" note, a trash icon; Add image); an external chart's versions get "Suggested from the chart" (Discover's read and Artifact Hub's declared images, each ticked, with its provenance badge); images with no build listed apart with New build…
- [x] Service editor: the chart's Version select ends with New chart version…; each Build select (containers, Builds per instance, chart overrides) ends with New build…; an image with no builds listed as "Nginx Official (no builds yet)" opening New build…
- [x] New build… / New chart version… dialog: the catalog's build (or chart version) editor for that image (or chart), the tag's suggestions included, its own preview → save with a revision check (409 says "This record changed. Reload it."); on save the service draft picks it, still unsaved
- [x] Report: the service page and expanded rows show the chart's version over its images (each named, the build after it, "own build" for an override), the custom chart's update ("1.0.3 → 1.0.4", no registry link), "brings nginx 1.30.9" in the hover. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY, help page, tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-76 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (RRDP's Versions tab, a service's chart with an override, the New build… dialog) (not run in the build session: no screenshots taken; RRDP has no versions in the dev data yet) (M69: reviewed as it is now, PASS after M69's fixes)

## M63: A clearer Software tab for services (layout only)
Planned 2026-12-30 (user). Depends on M62. Frontend and docs only: no data, rule or API change. Mockup: "Service software editor mockup (M63)" canvas (private to the owner): https://claude.ai/artifact/EtCauv28x1D2s9exbhZDsD
- [x] Decide with the user from the mockup (empty chooser, section order, names) and record a D-entry (D-77) before building (2026-12-30: all four points as mocked)
- [x] Set header: "Runs on" with the instances as chips and one-line hint, and one **Split an instance off…** menu in place of a Runs different versions button per instance (Same software as keeps its place on split sets)
- [x] Empty set: "What does this service run?" chooser, one row each for Container, Helm chart and Installed directly (icon, name, one line, its Add button), then "Or read it from a file:" Read a compose file…; it goes once anything is added
- [x] Sections built alike, in the order Containers, Helm charts, Installed directly: heading with its count, a one-sentence hint (longer text to tooltips and `/help`), Add on the right, then the table or a one-line empty state; the Software list renamed Installed directly
- [x] Containers: Builds per instance and each build's contents behind "Pick a build per instance" and "Show what is inside …" (open when an instance already runs its own build); Advanced closed by default
- [x] Tests: the chooser (empty set, each Add, compose), section order and counts, split menu, Advanced closed; existing editor tests updated
- [x] Docs: DESIGN (§6 service Software), `.claude/rules/ui-design-system.md`, help page, tooltips; DECISIONS built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (RRDP empty and filled, a split set) (not run in the build session: no browser available for screenshots) (M69: reviewed as it is now, PASS after M69's fixes)

## M64: Services page fixes for chart images (user, 2026-12-30)
Planned 2026-12-30 from RRDP's nginx on the Services page. Fixes only; points 4 (support with no end date) and 6 (registry tags for a custom chart's images) wait for a D-entry.
- [x] Domain: an external build's own contents carry no build origin (only a custom build's added software reads "added"). Test (postgres:14.3-bullseye)
- [x] Preview: `image_repository_looks_like_tag` warning when a new image repository's name reads as a version (`docker.io/library/1.30.9`). Test
- [x] Frontend: build rows carry a muted "image" (as a chart's "chart"); a container or chart image named like its image shows the name once; with no update the newer line sits right after the version; the Version hover says the newer line is information only. Tests
- [x] Report: no "from the base" / "added" tag on contents (user: not worth the space); a "tag" chip beside a build row's tag in Version. Tests
- [x] Docs: SPEC, DESIGN, `.claude/rules/ui-design-system.md`
- [x] Data: nginx offical's Image repository set to `docker.io/library/nginx` (the user, in the Catalog) (done: seen in M69 through the API, with builds 1.30.9 and 1.30.7)
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (RRDP expanded on Services) (not run: no browser in the build session) (M69: reviewed as it is now, PASS after M69's fixes)

## M65: A custom chart's images show their updates (D-78); No end yet (D-79)
Planned 2026-12-30 (user). Depends on M64. D-78 first (the bigger risk gap), then D-79. The user fixes nginx offical's repository (`docker.io/library/nginx`) and sets its tag source (`dockerhub:library/nginx`) before the review.
- [x] D-78 Domain: a custom chart's images (version defaults and overrides) compare as a container's build: an external image with its registry tags (D-72), a custom image with its newest catalog build (M55); `update_basis` upstream; "No RRDP version brings 1.30.10 yet." / "RRDP 1.0.5 brings 1.30.10." in the image's note; an update the chart's own newer version already brings comes with it and doesn't count; counted once per set, or per instance where they differ; Tags not checked when the image has no tag source. Unit tests (RRDP 1.0.4 on nginx 1.30.9 with 1.30.10 on Docker Hub and no newer RRDP; RRDP 1.0.5 bringing 1.30.10; an override; a custom image in a custom chart; an external chart unchanged)
- [x] D-78 Domain: a custom chart row's Lifecycle and Support ends roll up from its images (hover says so), never counted on its own (cards, findings, installation rollup). Tests (RRDP off the Unknown card once nginx is known)
- [x] D-78 Evidence: Refresh evidence fetches tags for external images a custom chart deploys (D-72's fetch, no new provider). Test (already fetched: every external catalog build is in `tags_in_use`)
- [x] D-78 Frontend: the chart image row shows its newer tag (`1.30.9 → 1.30.10`, tags-page link, copy on expanded rows and record pages) and the backend's note in the hover; the chart row's rollup hover; tooltips and help page. Tests
- [x] D-79 Domain: `SupportEndsBand.OPEN` ("No end yet") when the lifecycle evidence says the line is supported with no end date and no other rule gives one; severity Red → Amber → Gray → No end yet → Green; out of Unknown cards and totals, Support unknown (Where to focus), findings, the Support roadmap and Roadmap at a glance; its own Risk by criticality column after Unknown. Unit tests (nginx 1.30 `eol: false`; a newest-line date winning; a stale chart context staying Gray; a rollup of Open and Green)
- [x] D-79 Frontend: the No end yet badge (grey tone, solid circle, word), the hover "endoflife.date lists no end date for 1.30.", Risk by criticality's column, labels from the backend. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY (No end yet), help page, tooltips, `.claude/rules/ui-design-system.md`, `.claude/rules/domain-invariants.md` (the support-ends bands); DECISIONS D-78, D-79 built notes
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (RRDP expanded on Services, the Software page's nginx rows, Summary's Risk by criticality) (not run in the build session: no browser for screenshots) (M69: reviewed as it is now, PASS after M69's fixes)

## M66: Updates available splits into same release line and newer release line (D-80)
Planned 2026-12-30 (user). Depends on M65.
- [x] Domain: per installation and image row `same_line_update` and `newer_line_update` (D-80: software and charts from D-39's line, images from D-72's line and distro, custom builds from M55's, an external chart's image by its target tag's line; contents and comes-with images not classified, Gray neither); `currency.counts_as_update` / `has_update` and `update_items` count a row with either, once; a newer-release-line-only item's `UpdateItem` reads in the parentheses style. Unit tests (`4.2.7 → 4.2.9 (4.5.6)` both; `4.2.7 → 4.2.9` same only; `8.10 (10.3)` newer only and now counted; `4.13.20 → 4.20.55` with 4.13.22 both; `15.20-trixie → 15.21-trixie (19.0-trixie)` both; a content inside an image neither; a custom chart image coming with the chart neither; the newest in its line with nothing newer neither)
- [x] Domain: `SummaryCard` gains the two overlapping counts on Platforms, Services (records) and Software (products); `updates` filter (`same_line`, `newer_line`) in `report.platforms_view`, `services_view` and `software_view`, and `kind` in `software_view` (each product keeps only matching installations); the Software page's Upgrades due update band follows the new total, Platforms' and Services' unchanged. Tests (parts overlap and can exceed the total; filters narrow rows, never the cards; Upgrades due on Software lists `8.10 (10.3)`, on Services doesn't)
- [x] API: `GET /report/overview/platforms`, `/services` and `/software` take `updates`; `/software` takes `kind`. Tests
- [x] Frontend: the Updates available card's breakdown line, each part a link to the filtered page (the shortened wording at narrow widths); Updates (and on Software Kind) in each filter menu with removable chips, view state and URL; the "N updates" hover with newer-release-line-only items; tooltips (one sentence on the overlap, no patch or security wording) and the help page's Upgrade work section. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY (Same release line, Newer release line), help page, tooltips, `.claude/rules/ui-design-system.md`, `.claude/rules/domain-invariants.md` (what counts as an update); DECISIONS D-80 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (each list page's Updates available card with its breakdown, each filter, the narrow card wording) (not run in the build session: no browser for screenshots) (M69: reviewed as it is now, PASS after M69's fixes)

## M67: The Software page groups by kind and links images to what's inside them (D-81)
Planned 2026-12-30 (user). Depends on M66.
- [x] Domain: `software_rows` orders rows by section (Software, Helm charts, Container images; `SoftwareRow.kind_group` from the package type) before paging, risk order within; `SoftwareView.kind_counts` per section for the filtered list; `SoftwareUsage.contents` for an image's usages (product, name, version, lifecycle, support band, from `content_ids`; a custom build's base and added contents as one list); `EvaluatedBaseImage.support_from` (the content setting the support band; Unknown: the first content with no date), copied to the image's Software rows. Unit tests (section order and counts across pages with filters; contents of an external image, a custom build and a chart's image; `support_from` for EOL, No end yet and Unknown; nothing counted changes)
- [x] API: `GET /report/overview/software` returns `kind_counts`, rows with `kind_group`, usages with `contents`. Tests
- [x] Frontend: section heading rows with counts (repeated on a continued page; column sorting within a section; Kind narrows to one); an image's expanded rows list "Python 3.12.16, Debian 13" (product links, lifecycle in the hover) with the instances muted; a product's row inside an image shows "in python:3.12.16-slim" with the instances in its hover; an image row's Lifecycle and Support ends add a muted "from Python 3.12.16". Tests (sections and counts, a continued section, both expanded-row forms, the "from" text, empty and filtered states)
- [x] Docs: SPEC, DESIGN (§4 Software page), help page's Container images section, tooltips, `.claude/rules/ui-design-system.md` (Software rows); DECISIONS D-81 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (the three sections, python and Python expanded, nginx's image and product expanded, a section continued on page 2) (not run in the build session: no browser for screenshots) (M69: reviewed as it is now, PASS after M69's fixes)

## M68: Assessments page (D-82)
Decided 2026-12-30 (user) as an optional milestone; started 2026-12-30 at the user's request. Depends on M67. Facts only, every value computed in `domain/` (D-14).
- [x] Domain: `domain/assessments.py` (pure): the Coverage counts per rating and level for the filters (Kind, team, criticality, search), the Records rows (most critical first, then the weakest ratings; Assessed oldest first on request), the rating-and-level filter, weak levels from `focus.THIN_*`. Unit tests (counts and filters, ordering, "Never" assessed, platforms and services alike, nothing counted elsewhere changes)
- [x] API: `GET /report/assessments` (page, `team_id`, `kind`, `criticality`, `q`, `rating` + `level`, `sort=assessed`); bad values 422. Tests
- [x] Frontend: Assessments in the Reports sidebar after Priorities, before Completed work (moved 2026-12-30, user); toolbar (search, Kind, + Filter Team and Criticality, chips, Clear all); Coverage count table (links to the filtered Records, zeros muted); Records table (warning tone only for thin Observability and Documentation, Not assessed muted, pencil to the Assessment tab); view state and URL; loading, empty, no matches and failed states. Tests
- [x] Docs: SPEC, DESIGN (§4 and the Reports sidebar), GLOSSARY if a term is new, help page section, tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-82 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Coverage, Records with each Kind, a Coverage link's filter, the empty and no-matches states) (not run in the build session: no browser for screenshots) (M69: reviewed as it is now, PASS after M69's fixes)

## M69: Browser review of M46–M68
Requested 2026-12-30 (user), after M68. Carries the unchecked browser review items of M46, M46b, M51b, M52–M60 and M62–M68; no new features. Same method as M45: headless Chromium (Playwright container on the compose network), light theme, 768, 1024 and 1440, the same dev data before and after each fix; screenshots in the session scratchpad. Pages that changed several times (Services with IRRd and RRDP expanded, Software, Priorities) are reviewed once as they are now, and an item a later milestone removed is noted as superseded.
- [x] Review checklist (DESIGN.md §10) with screenshots: Summary (Risk by criticality), Priorities (IRRd's hover), Assessments (Coverage, each Kind, a Coverage count's filter, empty and no matches), Completed work, Platforms (a Local host platform, a platform built in several stages), Services (IRRd and RRDP expanded, an external and a custom chart, each Updates card and filter), Software (the three sections, python, Python and nginx expanded, a section continued on page 2), Missing data, the IRRd service page, the Catalog (builds, chart versions, the OS flag), the service editor (Containers, a split set, RRDP empty and filled), the platform editor's OS picker, and the Dockerfile, compose and New build… dialogs. Same dev data throughout, nothing saved; page 2, Assessments' empty state and RRDP's empty set by rewriting API responses in the browser only. REVISE, fixed below; PASS after: no page scrolls sideways at 768, 1024 or 1440; nothing scrolls inside its box at 1024 or 1440, expanded too; at 768 the list, record, Assessments, Completed work and Catalog tables reach fit step 5 and scroll as before (§4). Superseded: image platforms and their Base images editor (M58), so "a platform built in several stages" is a custom build's Build stages in the Catalog
- [x] Fixes found:
  - Summary, Risk by criticality: with No end yet (M65) the five band heads ran together ("Ends soonSupportedUnknown") and No end yet past the panel at 768 and 1024; heads wrap between words, Criticality 24%, the narrow padding applies (it sat outside an `@container`), and Risk and Customer-facing exposure sit side by side from 1280 (was 1024; exposure's heads and cells were cut there too)
  - Software at 1024 scrolled 22 px (the pencil cut off): the one-icon actions column is 48 px (was 112), and "operating system" / "container image" after a name hide at fit step 1 (the section heading names the kind)
  - Software expanded at 1024 scrolled 227 px: an image's contents line ("Python 3.12.16, Debian 12 IRRd IRRd IAD, IRRd SEA") widened the Product column; expanded rows truncate to the column the product rows set
  - Services expanded at 1024 scrolled 106 px: Rebuilt / No longer rebuilt / Tags not checked keep an info icon at fit step 3 (word in the label and hover), "image" and "chart" after an expanded name hide at fit step 1, instance rows truncate with "on iad-okd-primary" naming the host in its hover and accessible name (it read only the generic host tooltip). Test
  - Priorities at 1024: IRRd's "1 likely unsupported version" ran into Assessment; it wraps inside Support
  - Catalog: "From its contents" ran 17 px into the actions column at every width; Last refresh is 152 px (fit test updated)
  - Assessments Coverage at 768: level words cut to two letters ("Ba…") with no hover and Not assessed past the panel; when narrow the word sits above its count, truncated words and ratings are focusable hovers, the head wraps. Test
  - Service editor at 1024: Containers' Read a compose file… and Add container wrapped to the left while every other section's Add sits right; they stay right
  - Read a compose file: "Pick a custom build" was cut to "Pick a custom" (Build column 192 px)
- [x] Check off the M46–M68 review items (or note them superseded)
- [ ] Still open: what needs the user (M29's Jira error text; M57's migrated records, read as they are now but the dry run's output not re-run; M59's dev data: IRRd runs only `irrd`, no `postgres` container, and SEA has no `2026.11.3` override, so "IAD and SEA on different builds" was not seen; M64's nginx repository is done). Also: headless Chromium hides scrollbars (step 5 checked by class); native select menus can't be shot open, so the OS picker's "Operating systems" group was read from the DOM (CentOS, Debian, RHEL); the 2028+ roadmap chips at 1024 still truncate the name to three letters ("Deb…", name in the hover, M47's layout); keyboard paths not re-run

## M70: A more digestible help page (layout and wording)
Requested 2026-12-31 (user), after M69: the help page had grown to about 6,150 words in one column, a third of it Container images and builds in 16 paragraphs with no headings. No rule changes; the text still describes the backend.
- [x] Container images and builds split into nine anchored parts (`HELP_SUBSECTIONS`: builds in the Catalog, containers on a service, reading a file, support and findings, tags and registries, upgrades, Helm charts, the Software page, distros); the 21 image tooltips link to their part, none to the section top. Tests
- [x] Every section opens with a one- or two-sentence short answer, then the detail
- [x] Contents grouped (Reading the numbers, Software and images, Report pages, Reference; `HELP_GROUPS`); from 1280 beside the text, sticky, with the parts and the section being read marked. Tests (every section in one group, parts linked)
- [x] Terms filter (term, full name or explanation; "N of M"; "No term matches" with Clear filter; a term link shows its term). Tests
- [x] Editing pass: repetition cut (Tags not checked and "never a finding" once each, the removed image-platform history dropped, leads not repeated below); Container images and builds about 25% shorter (1,932 → 1,457 words)
- [x] Docs: DESIGN §5b, `.claude/rules/ui-design-system.md`
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440: PASS (no sideways scroll; the contents stay in view and mark the part being read at 1440; a tooltip link lands on its part; the Terms filter and its no-match state)

## M71: Refresh evidence for selected products
Requested 2026-12-31 (user): Refresh evidence reads every product's sources; refreshing only some products should be possible too (D-83).
- [x] Backend: `POST /evidence/refresh` takes an optional `{product_ids}` (none: the whole catalog; empty or not in the catalog: 422). Only those products' sources are read and only their unused sources' evidence dropped; the stored run keeps every other product's last result (`domain/refresh_scope.py`, `SourceResult.refreshed_at`) and records its scope (`RefreshRun.product_ids`, column `evidence_refresh_runs.product_ids`, autogenerated migration). Tests
- [x] Frontend: Catalog bulk bar Refresh evidence beside Remove…, and the row ⋯ menu's Refresh evidence; a toast from the run (sources failed, products with nothing to read); the sidebar status and drawer name a scoped run ("…, 2 products"; a kept result's "read" time). The sidebar button still refreshes everything. Tests
- [x] Docs: SPEC, DESIGN, DECISIONS D-83, `.claude/rules/ui-design-system.md`
- [x] Review checklist (DESIGN.md §10), light theme at 768, 1024 and 1440: PASS (the bulk bar wraps its two actions at 768 and grows instead of overlapping the table)

## M72: What an overwritten tag ships (D-84)
Planned 2026-12-31 (user). Depends on M71. Example: bind9's `9.18` tag (`ARG BIND9_VERSION=9.18.50`) with bind9 9.18.20 recorded.
- [x] Domain (pure): `image_tags.needs_config_read` (D-84's three conditions: tag less precise than a content it prefixes or no version; no more precise tag in the line; digest differs from the last reading's); `image_config.version_variables` (`ARG`/`ENV` `<NAME>_VERSION` from build-step text, buildkit `RUN |4 …` prefixes ignored); `image_config.match` (named variable first, else name, product ID or source key, case and punctuation ignored); the build's same-line update and note from a reading newer / not newer than the recorded version, counted once (D-80), the content still with none. Unit tests (bind9 `9.18` + 9.18.20 reads; `python:3.12-slim` with `3.12.16-slim` listed doesn't and suggests the pin; `15.20-trixie` doesn't; same digest keeps the reading; `NGINX_VERSION` by ENV; a named variable beats a guess; an unmatched variable ignored; older reading a note only; counted once in Updates available)
- [x] Providers: Docker Hub layers API (`/v2/repositories/<repo>/tags/<tag>/images`, amd64), the standard registry API's manifest + config download for other registries; normalized to an `image_config` evidence record (digest, variables, read time, source URL); a 429 or failure keeps the last record and is named in the refresh results. Tests with recorded responses (bind9 9.18), no live calls
- [x] Refresh: the reading runs after the tags job for builds `needs_config_read` selects, scoped refresh too (D-83). Tests (no request for a unique tag or an unchanged digest)
- [x] Data: the image product's optional variable per content (Alembic autogenerate migration), preview → save with `created_by` / `updated_by`; preview warns on a variable name that isn't `<NAME>_VERSION`. Tests
- [x] Frontend: Builds editor suggestion "Read from the image: BIND 9.18.50 (BIND9_VERSION)" to tick (provenance `image-config`), the pin suggestion when a more precise tag exists, the variable field per content; report build row "Re-pull 9.18: ships BIND 9.18.50" with its hover; tooltips and the help page's tags and registries part. Tests
- [x] Docs: SPEC, GLOSSARY (Overwritten tag), help page, `.claude/rules/domain-invariants.md` (provenance `image-config`), `.claude/rules/ui-design-system.md`; DECISIONS D-84 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (bind9's build editor and its row on Services and Software): PASS for the build editor (Read from the image box and Version variables fit at 768 with no horizontal scroll; keyboard: Space ticks, Tab reaches Set ticked with a visible focus ring). The Services and Software rows were not screenshotted: no service runs bind9-image yet; their rendering is covered by `ImageTags.test.tsx`

## M73: A build's distro from the official-images list and its build steps (D-85)
Planned 2026-12-31 (user). Depends on M72 (its image reading, trigger and `image-config` provenance). Revised after M72 (2026-12-31, user): the stored reading, the merged trigger, the list's fallback, the budget's later step, the dev data. Example: `python:3.12-slim` (list → Debian 13), `bind9:9.18` (build steps → Alpine Linux 3.24).
- [x] Domain (pure): `image_contents.distro_from_official` (the Linux entry holding the tag → its full tag → distro and version; Windows entries skipped; a tag the list no longer names → none, so the build steps are read); `image_config.distro_from_steps` (`debian.sh … '<codename>'`, `alpine-minirootfs-<version>`, an ubuntu `org.opencontainers.image.version` label; anything else none); `image_tags.needs_distro_read` (tag names no distro, current digest known and differing from the reading's, or a reading with no distro fields yet) merged with `needs_config_read` in `image_config.config_reads`, one read per tag and digest; the reading's trust (digest equal or none recorded → suggestion, else note); list vs steps (steps win; list-only gap note); a marked distro that differs → note; the read budget and its order (unmarked first, tag lists and version reads before distro reads). Unit tests (`3.12-slim` → Debian 13; `latest` shared with a Windows entry; `17-alpine` → Alpine 3.25; bind9 steps → Alpine 3.24; `3.12.15-slim` off the list → steps; one read serves version and distro; an M72 reading without distro fields → read again; an unknown current digest → not read; busybox reads nothing and is remembered per digest; an old recorded digest → note only; no recorded digest → suggestion; list and steps disagree → steps; Debian 12 marked, tag ships 13 → note; `-bookworm` never read; nothing counted changes)
- [x] Providers: the official-images parse keeps each entry's tags together with its architectures (no new request); `ImageConfigEvidence` gains the distro read, its source (list or build steps) and a "nothing readable" marker (old records read as not yet read for the distro); the reading passes the first steps and labels to the domain; Docker Hub's `x-ratelimit-remaining` is kept from successful replies (tags, layers) for the budget. Tests with recorded responses (python, postgres alpine, ubuntu, bind9, a busybox image), no live calls
- [x] Refresh: distro reads as a later step after the tags and version reads, within the budget from the remaining count those replies gave and a reserve setting (default agreed while building); "Distro not checked this time" with its reason in the refresh results; the first refresh's order (unmarked builds, then marked ones and M72 readings without distro fields). Tests (an exhausted budget defers, never fails; no request for an official tag the list resolves or an unchanged digest; one request for a tag needing both reads)
- [ ] Data (user, in the app, before the review): a service running `bind9-image` `9.18` (M72's review couldn't see its rows), and Debian 12 recorded on a python build's Debian row (no version is recorded on any yet) so the differing-distro note shows; then `scripts/db_dump.sh`
- [x] Frontend: the Builds editor's distro suggestion to tick with its source in the hover and "add it to the catalog" when the product is missing; the differing-distro note on the build (editor, Services and Software rows); "Distro not checked this time" in the refresh drawer; tooltips and the help page's distros part. Tests
- [x] Docs: SPEC, GLOSSARY, help page, `.claude/rules/domain-invariants.md`, `.claude/rules/ui-design-system.md`; DECISIONS D-85 built note; D-84's hold marked ended
- [ ] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (python's and bind9's build editor, bind9's and python's rows on Services and Software, a differing-distro note, the refresh drawer's deferred reads)

## M74: Overwritten tags as several builds by digest; suggestions for an empty build (D-86)
Planned 2026-12-31 (user). Depends on M72 and M73 (the reading, its trigger and the per-digest trust rule). Example: `bind9-image` with `9.18 @ sha256:aaa1…` (BIND 9.18.20) and `9.18 @ sha256:bbb2…` (BIND 9.18.50); a new `bind9-image` with an empty `9.18` build.
- [x] Domain (pure): build identity (tag, digest): `build_tag_twice` allows a repeated tag only when every copy records a distinct digest; `BuildRef.digest` resolution (named digest → that copy; none → the first copy listed; unknown digest → blocking); the preview warning naming references kept on the first copy; the build label (`9.18 @ sha256:abc1…` only when the tag repeats); per-copy re-pull, upgrade rules, findings and D-85 trust, the image still counted once in Updates available; D-84's condition 1 extended to an empty build; `editor_proposals` offering contents to add for variables that match a catalog product not inside. Unit tests (two `9.18` copies with digests pass, without digests block; a no-digest ref goes to the first copy with the warning; an unknown digest blocks; only the old copy shows "Re-pull 9.18: ships BIND 9.18.50"; Updates available counts bind9-image once; an empty `9.18` is read; `BIND9_VERSION` suggests adding bind9 9.18.50; `GOSU_VERSION` ignored; a unique tag needs no digest; nothing else counted changes)
- [x] Data: `BuildRef.digest` on service images, base builds, builder stages and chart version images (stored JSON; Alembic autogenerate migration only if a column changes), preview → save with `created_by` / `updated_by`, the revision check. Tests
- [x] Refresh: one read per tag and current digest however many copies record it. Tests (two copies → one request)
- [x] Read from image: a read-only endpoint for one external build's tag (repository from the draft, saved product or not): current digest from the tag list, then the build steps; returns the same proposals (versions, contents to add, distro, pin) and the digest read; stores nothing; a rate limit or failure is returned as a message. Tests with recorded responses (bind9 9.18, a 429), no live calls
- [x] Frontend: "Read from image" in the Builds editor with its in-place result and error; contents-to-add suggestions to tick; the digest field required and shown when a tag repeats; the `9.18 @ sha256:abc1…` label in pickers (services, custom bases, stages, chart versions) and on Services and Software rows; tooltips and the help page's tags part. Tests
- [x] Docs: SPEC, GLOSSARY (Overwritten tag: copies by digest), help page, `.claude/rules/domain-invariants.md`, `.claude/rules/ui-design-system.md`; DECISIONS D-86 built note
- [x] Data (user, in the app, before the review): bind9-image with two `9.18` copies by digest and one service on each; then `scripts/db_dump.sh` (2026-12-31, user: the old copy's digest is not at hand, so the dev data keeps bind9-image's one current `9.18` copy, digest from Read from image, and no service runs it; dumped. The second copy and its services are left for when the digest is known, see below)
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (a new bind9 image's Builds editor after Read from image, the two-copy editor, a service picker showing both copies, bind9's rows on Services and Software): REVISE, fixed; PASS after. Two-copy views from temporary data (a placeholder `sha256:000…` copy with bind9 9.18.20 and Alpine 3.20, services DNS current and DNS old, one bind9-image refresh) put in through preview → save and removed with `scripts/db_restore.sh`; a new bind9 image's empty `9.18` read live from Docker Hub (BIND 9.18.50 and Alpine 3.24 to add, the digest filled), never saved. Seen: only the old copy shows "Re-pull: ships bind9 9.18.50" and a New distro note; Updates available names bind9 once on Software; the picker lists both copies by digest; a third copy's read of the current digest leaves Digest empty and says so; no page scrolls sideways at any width. Fixed: the copy's short digest became an icon with its hover at fit step 3 (`BaseImageName.tsx`), narrowing Services' Version column by 142 px at 1024. Left: at 1024 the expanded Services table still reaches fit step 5 (PFS Site Monitoring alone needs 761 px of 718, so it predates M74)
- [ ] Later (user, when the old digest is known): record bind9-image's second `9.18` copy with that digest and a service on each copy, then `scripts/db_dump.sh`

## M75: The Catalog grouped by kind with per-kind columns (D-87)
Planned 2026-12-31 (user), after M74. Example: Software 24, Helm charts 3, Container images 12 (bind9: External, `docker.io/internetsystemsconsortium/bind9`, 2 builds, used by 2).
- [x] Backend: `CatalogEntry` gains `image_source`, `image_repository`, `build_count`, `chart_source`, `chart_reference`, `version_count` (set in `domain/catalog.py` from the product draft; none for software). Tests (an image with two `9.18` copies counts 2 builds; a custom chart; software has none)
- [x] Frontend: Catalog sections (heading row with count, its own column header row), Type column removed, per-section middle columns (D-87 §2) with Name, Used, Last refresh and the menu aligned; sorting within sections; Kind chips pick one section; selection, Remove… and Refresh selected across sections; table settings per section's columns; skeleton and empty states per DESIGN §7. Tests
- [x] Docs: SPEC, DESIGN (Catalog), `.claude/rules/ui-design-system.md`, help page if the Catalog is described there; DECISIONS D-87 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (all three sections; Container images picked; a narrow width): REVISE, fixed; PASS after. Seen with the dev data (Software 20, Helm charts 3, Container images 10): sections in order with counts, each its own header row, Name, Used, Last refresh and ⋯ aligned; Container images picked leaves one section; at 1440 nothing hides. Fixed: at 1024 the first layout scrolled (888 px of 718) and then squeezed Repository and Chart to ~84 px; the middle minimum dropped to 42 px per flexible column and Comes from / the count tighten at fit step 2, so 1024 fits with Used hidden and Repository keeps ~130 px. Left: at fit step 2 the Comes from and count headers truncate (full name in their focusable tooltip); at 768 the table scrolls at step 5, as before M75 (716 px of 462)

## M76: The Software page repeats its column header row per section (D-88)
Planned and built 2026-12-31 (user), after M75.
- [x] Frontend: `SoftwareHeadRow` under each section heading (Product, Installs, Version, Lifecycle, Support ends; only the first sticks), the first section's heading and header row as the `thead`, each `tbody` named by its section; columns, tooltips, sorting within sections, Expand all, Kind, paging and fit to width unchanged. Tests (`SoftwareSections.test.tsx`: every section repeats the same header row; the existing section tests on named row groups)
- [x] Docs: DECISIONS D-88 with its built note, SPEC (Software sections; "no repeated headers" exception), DESIGN (Images on Software), `.claude/rules/ui-design-system.md`
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 against the M75 page with the same data: PASS. Seen: three sections, each heading then the same header row; widths and fit steps unchanged (1440 at step 2 and 1024 at step 3 as before; 768 scrolls at 710 px of 462 as before); every header row uses the same sort handler (not clicked in the browser)
- Left: none

## M77: A Vulnerabilities report page from NVD, CISA KEV and EPSS, refreshed by hand (D-89)
Planned 2026-12-31 (user), after M76. Example: BIND (`isc:bind`, runs on 2 services): 3 advisories, highest 7.5 High, 1 exploited, newest 2026-10-14; CentOS (`centos:centos`, 5 platforms); IRRd not checked until its CPE is set.
- [x] Domain (pure, `domain/vulnerabilities.py`): the products in scope (running on services or platforms, D-89 §1, from the snapshot; image and chart products excluded, their contents included), CPE validation and the `cpe:2.3:a|o:` match string (D-67's Operating system flag picks `o:`), the kept set (12-month window, High or Critical, KEV always, the not-yet-scored count, D-89 §4), the CVSS pick (highest v4.0 or v3.x base score, NVD or CNA), the per-product rollup and row order (KEV first, then highest score, then newest), Not checked. Unit tests (an unused catalog product is out; a product only inside an image is in; an old KEV CVE is kept, an old High one is not; an unscored non-KEV CVE counts as not yet scored; order; an OS product queries `o:`)
- [x] Providers: NVD CVE API 2.0 (`virtualMatchString`, paging, pacing to 5 requests per 30 seconds, 403/429 and errors as a failed result with NVD's message), NVD CPE dictionary search for Find, the CISA KEV JSON, FIRST EPSS batches; recorded-response tests, no live calls in tests
- [x] Data: `nvd_cpe` on the catalog product (draft field, preview → save, 409, `nvd_cpe_invalid` blocks); vulnerability records (product, CVE ID, payload with scores, KEV and EPSS, `retrieved_at`) replaced per product only on a clean read, and refresh runs (`created_by`, times, per-product results, selected products), by Alembic autogenerate. Tests
- [x] API: `GET /vulnerabilities` (rows, Not checked, the last run, the window and floor), `POST /vulnerabilities/refresh` (all in scope, or `{product_ids}`; 422 for an empty list or a product out of scope), `GET /vulnerabilities/cpe-candidates?product_id=` (Find); identity from `get_current_user`. Tests
- [x] Frontend: Vulnerabilities in the Reports sidebar under Priorities (moved from after Software, user, 2026-12-31); the table (Product, Runs on, Advisories, Highest, Exploited, Newest, Last read; expanded CVE rows: ID linking NVD, published, score and severity, KEV dates, EPSS, description with its hover, affected ranges), Not checked with its link, search, Exploited and Critical chips, the muted source line, Refresh vulnerabilities (page and bulk bar) with progress and the results drawer, view state in the URL; the catalog Sources tab's "Vulnerabilities from (NVD)" field with Find. Skeleton, empty (nothing mapped yet, with the next step), no matches and failed states per DESIGN §7. Tests
- [x] Docs: SPEC, DESIGN (the page, the Sources field), GLOSSARY (CVE, CVSS, CPE, KEV, EPSS, Advisory, Not checked, each a help anchor and term), the help page (a Vulnerabilities section: where the data comes from, the window and floor, what it does not claim), tooltips, `.claude/rules/ui-design-system.md`, `.claude/rules/domain-invariants.md` (vulnerabilities stay their own dimension); DECISIONS D-89 built note
- [ ] Data (user, in the app, before the review): set the CPE of the running products, run Refresh vulnerabilities, then `scripts/db_dump.sh`
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (rows with an exploited CVE, an expanded product, Not checked, a refresh in progress and its drawer, the Sources field with Find): REVISE, fixed in M82; PASS after. Seen with the dev data (12 products read 2027-01-01; a run in progress and nginx Not checked mocked in the browser; Find on nginx live). Fixed: the drawer's long IRRd CPE widened its card past the drawer at 768 (now wraps); its line reads "147 of 10094 CVEs kept" (was "147 CVEs kept of 10094 NVD lists"). Passed: no table scrolls at 1024 and 1440, 768 scrolls at the last step with the scrollbar; progress bar 5 of 12 with Refreshing disabled; the drawer closes on Escape; Find lists candidates with Use and In use. Then, the user's call (2027-01-01, D-90 §6 revised): the Exploited column read "16 ▲13", the triangle on the KEV CVEs outside your versions (opposite to Summary and Priorities) with the words hidden at every width; now "▲16 13 outside", the outside count muted. An expanded product listed every CVE (RHEL 120 rows, a 4,900 px page); now the first 10, "Showing 10 of 120" and Show all 120 (`all` in the URL). To keep 1024 fitting, Your versions reads "1 of 1" from fit step 3. After: 1440 and 1024 fit (1134 of 1134, 718 of 718), 768 scrolls at the last step as before

## M78: Vulnerabilities for the versions you run (D-90)
Planned 2026-12-31 (user), after M77; its own session. Example: python (1 service, 3.12.16): CVE-2026-7210 "before 3.13.14" In NVD's range; OpenShift 4.16 on 4 platforms: CVEs for 4.12 only Outside NVD's range, hidden; RHEL 9.4: `enterprise_linux:9.0` In range (major line, D-90 §3); K3s `v1.30.4+k3s1` Can't tell if it doesn't parse.
- [x] Domain (pure, `domain/vulnerabilities.py`): the range check per installation (In NVD's range / Outside NVD's range / Can't tell, D-90 §1-4) reusing `domain/versions`: the four bounds, an exact version, an OS product's exact version as its major line, a version less precise than a bound, "all versions", update/edition/target fields, unparseable or missing versions, an overwritten tag's read version; the product rollup ("In range on 2 of 5"), counts, Highest, Newest and order from what is shown, the outside count and KEV outside range (D-90 §5-6). Unit tests for each case
- [x] Data: store NVD's vulnerable matches structured on each kept record (criteria, bounds, the CPE version and its update/edition/target fields) from the provider; M77 records without them are Can't tell until refreshed; no migration beyond the payload if it stays JSONB (else Alembic autogenerate). Tests
- [x] API: `GET /vulnerabilities` adds `outside` (bool), each CVE's per-installation states with the record, version and state, the row's in-range and outside counts and KEV outside range; computed from the snapshot when read, so a saved version change shows without a refresh. Tests
- [x] Frontend: the Show outside range chip (view state and URL), the row's "In range on 2 of 5" and "N outside range" muted, "1 exploited, outside your versions" in the warning tone with the IDs in the hover, the expanded CVE table's state per installation (a compact list: record, version, state with its shape and word), the muted source line naming the comparison; no comparison in TypeScript. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY (In NVD's range, Outside NVD's range, Can't tell), the help page (how the comparison works, OS major lines, why distro backports make In range a lead), tooltips, `.claude/rules/ui-design-system.md`, `.claude/rules/domain-invariants.md`; DECISIONS D-90 built note
- [ ] Data (user, in the app, before the review): Refresh vulnerabilities (to store the structured ranges; done 2027-01-01), then `scripts/db_dump.sh`
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (rows with in-range and outside counts, KEV outside range, an expanded CVE with its installations, Show outside range on): REVISE, fixed; PASS after. Seen with the refreshed data (RHEL 1 of 1 in range, 32 outside, 13 exploited outside; OpenShift 0 of 4, CVE-2023-44487 Can't tell on all four for its `(aws)` target; python 2 of 2, 4 outside; Show outside range 39 via the keyboard, URL `outside=1`). Fixed: the table scrolled at every width (1440: 1197 px of 1134, Last read clipped; 1024: 1064 of 718) since the page had no fit steps; now step 1 hides "N outside range" (hover keeps it), step 2 Last read's time and the KEV-outside words, step 4 Runs on then Newest ("hidden to fit" under the table), the CVE table's Published and EPSS from 1280; Where you run it aligns state, record and version in three columns. After: 1440 fits with every column (1134 of 1134), 1024 fits (718 of 718, Runs on and Newest hidden), 768 scrolls at step 5 (698 of 462) with the scrollbar kept. Left: a truncated record in Where you run it has its full name in the state's hover, not its own; "IRRd (IRRd IAD)" repeats the service in the instance name

## M79: Vulnerability counts on Summary; Internal-facing exposure (D-91 §1-3, §5-6)
Planned 2027-01-01 (user), after M78; its own session. Example: IRRd (Customer-facing Yes, High) Own CVEs "2 in range" from python 3.12.16, Host CVEs from RHEL 9.4 with its exploited count, each linking to `/vulnerabilities?where=service:irrd` and `?where=hosts:irrd`.
- [x] Domain (pure): per-record counts from `domain/vulnerabilities.py` (a service's own installations, its hosts' own installations, a platform's own layers): In range (each CVE once), exploited in range, Can't tell with IDs, not checked, not read yet; the `where` narrowing (service, platform, hosts of a service) for the page's rows and Where you run it. Internal-facing exposure rows (Customer-facing = No) in Customer-facing's order. Unit tests
- [x] API: `GET /report/home` (Summary) adds Internal-facing exposure and the CVE counts on both exposure panels, computed when read (D-91 §6); `GET /vulnerabilities` adds `where` (422 for an unknown record). Tests
- [x] Frontend: Summary rows (Roadmap at a glance and Unplanned work; Risk by criticality about 3/5 beside By team, By team's header "Unplanned" with the window in its hover; Customer-facing and Internal-facing exposure halves; stacked below `xl`); Own CVEs and Host CVEs columns (in range, the warning triangle and exploited count, hovers, "N not checked", "Not read yet", links); Internal-facing's first 5 then "Show all N"; the Vulnerabilities page's `where` chip, view state, URL and Clear all. Tests
- [x] Docs: SPEC, DESIGN (Summary layout, the exposure panels, the page's filter), GLOSSARY (Internal-facing exposure), the help page, tooltips, `.claude/rules/ui-design-system.md`, `.claude/rules/domain-invariants.md` (D-91's exceptions); DECISIONS D-91 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (both exposure panels with CVE counts, Show all on Internal-facing, a link opening the filtered Vulnerabilities page): REVISE, fixed; PASS after. Seen with the dev data (IRRd Own 4 in range, 2 not checked; Host 1 in range, 1 exploited; RRDP Own 1 not checked; PFS Site Monitoring on Internal-facing). Fixed: at 1440 (526 px panels) the CVE, Own software and Host platforms cells wrapped to two or three lines and Host platforms' head truncated; now "in range" and "not checked" go to screen-reader text below a 56rem panel (the dashed circle marks not checked), the band words below 42rem, heads wrap between words; every exposure row is one line (40 px) at 768, 1024 and 1440, no table scrolls. Show all checked with 7 mocked rows (dev data has one service marked No); the Host CVEs link opened `/vulnerabilities?where=hosts%3Airrd` with the Hosts of IRRd chip and Show outside range off; keyboard focus ring visible on the count link

## M80: Vulnerabilities on Priorities (D-91 §4)
Planned 2027-01-01 (user), after M79; its own session. Example: a platform on RHEL 9.4 in Lifecycle risk shows its CVEs with an exploited count; Lifecycle risk + Exploited in range narrows to such records.
- [x] Domain (pure): Where to focus's CVE counts per record (own software only; folded platforms share theirs), the Exploited in range narrowing (`focus_exploited`, combined with `focus_rule`, its count), the data gaps line's not-checked count. Unit tests
- [x] API: `GET /report/priorities` adds the counts, `focus_exploited` and the not-checked count, computed when read. Tests
- [x] Frontend: the CVEs column after Support (hovers, links to `?where=`, fit: icon and count, then hidden before scrolling), the Exploited in range chip after a divider (count, removable chip, view state and URL), the data gaps line's link to Not checked. Tests
- [x] Docs: SPEC, DESIGN, the help page, tooltips, `.claude/rules/ui-design-system.md`, `.claude/rules/domain-invariants.md`; DECISIONS D-91 built note (Priorities)
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (the CVEs column, Exploited in range with a rule chip, the data gaps line): REVISE, fixed in M82; PASS after. Seen with the dev data (Lifecycle risk + Exploited in range: 6 records in 3 rows, URL `focus_rule=critical_lifecycle&focus_exploited=1`; the not-checked count mocked, the dev data has none). Fixed: at 768 the CVEs column left with no note (now "CVEs hidden to fit"); the Support roadmap clipped chips to "4.…" and "Deb…" at 1024 and "python 3…" at 1440 (it now folds below 48rem, was 42rem, and Later is 12%, was 9%). No table scrolls at any width

## M81: Showing when data was read (D-92)
Planned 2027-01-01 (user), after M80; its own session. Reminder intervals are deferred (D-92 Not).
- [x] Domain (pure): evidence kept from before the last refresh covering its product (source, kept-from time, message); the latest evidence, vulnerability and Jira read times for Summary. Unit tests
- [x] API: Summary's read dates and failed-rebuild state; the Catalog's kept-from per product; Missing data's "Evidence not updated by the last refresh" panel; the vulnerability counts' failed-read note. Tests
- [x] Frontend: Summary's header line (Assessed, then the three read dates; the Assessed date in the warning tone after a failed rebuild); read dates in the hovers of the panels built on one source; the Catalog's "Kept from …" in the warning tone; the Missing data panel with its Refresh evidence row action. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY (Kept from), the help page, tooltips, `.claude/rules/ui-design-system.md`; DECISIONS D-92 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (Summary's header line, a kept-from product on the Catalog and Missing data): PASS after one fix, the Catalog badge "Kept from 2026-12-31" overflowed the 152 px Last refresh column by 13 px and now reads "Kept 2026-12-31"

## M82: Close the open review checklists (M77, M80)
Planned 2027-01-01 (user), after M81: no new features; run the open DESIGN.md §10 checklists with the refreshed dev data (12 products mapped, read 2027-01-01) and fix what fails. States the dev data lacks (a refresh in progress, a product not checked) are shown by mocking the API response in the browser, never by editing the data.
- [x] M77 review: light-theme screenshots at 768, 1024 and 1440 (rows with an exploited CVE, an expanded product, Not checked, a refresh in progress and its drawer, the Sources field with Find); record the verdict on M77's checklist item
- [x] M80 review: light-theme screenshots at 768, 1024 and 1440 (the CVEs column, Exploited in range with a rule chip, the data gaps line); record the verdict on M80's checklist item
- [x] Fixes for what fails, with their tests and docs

## M83: A service's CVEs leave out operating systems (D-95)
Planned 2027-01-01 (user), after M82; its own session. Example: IRRd's Service software CVEs read "4 in range" (python 3.12.16) with no exploited count, the hover "Not counted: Debian 12, the OS of a container image (24 in range, 17 exploited)"; its Host platforms CVEs and the Vulnerabilities page's Debian row are unchanged.
- [x] Domain (pure, `domain/vulnerabilities.py`): `counts` for a `service` Where leaves out products marked Operating system and reports each in `os_left_out` (name, in range, exploited); `hosts` and `platform` Wheres unchanged; `focus_exploited` and its count from the new counts (`domain/priorities.py`). Unit tests (IRRd's python counted and Debian left out; an OS installed directly on an instance left out too; a service whose only mapped product is an OS reads 0 in range with the note, never Not checked; hosts and a platform keep their OS)
- [x] API: `CveCounts.os_left_out` on `GET /report/home` and `GET /report/priorities`; `GET /vulnerabilities?where=service:<id>` flags the rows Summary leaves out (`left_out_of_service`). Tests
- [x] Frontend: the CVE cell's hover adds the backend's "Not counted: …" sentence; the Vulnerabilities page under a service filter shows a muted line naming the left-out OS products; no counting in TypeScript. Tests
- [x] Docs: SPEC, DESIGN, GLOSSARY (Service software), the help page (why a distro's NVD count is weak), tooltips (`exposureOwnCves`, `focusCves`), `.claude/rules/ui-design-system.md`, `.claude/rules/domain-invariants.md`; DECISIONS D-95 built note
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (IRRd on Summary with the hover, Where to focus with Exploited in range, the Vulnerabilities page filtered to IRRd): PASS, no fixes; IRRd reads 4 in range with the Debian sentence ending the hover (fits at every width), it left Exploited in range (6 records, no longer IRRd), the muted line sits above the table; the Vulnerabilities table still scrolls at 768 as before (DESIGN §4)

## M84: Risk acceptance, data and API (D-96)
Planned 2027-01-01 (user), after M83; its own session. Backend only; the pages are M85. Example: "Q2 CentOS migration" accepts CentOS 7 past end on the five CentOS 7.9 platforms until 2027-06-30; each keeps its Where to focus place with `acceptance` set; upgrading one marks it No longer needed; after 2027-06-30 the rest read Ended.
- [x] Domain (pure, `domain/acceptances.py`): a finding's key (record, finding type, product release line); each acceptance's findings matched against the snapshot (present, No longer needed); states Active / Ended / Closed from the assessment date; renewals counted from the history; Where to focus's per-row acceptance (name, until, state, reason, renewals, other findings); the Accepted risk panel's placement (Ended, four quarters from the current quarter, 2028+, D-94), Closed left out; the team filter. Unit tests (one and several findings; across records and teams; Ends soon turning Support ended stays covered; a patch keeps it, an upgrade closes that finding, another line past end is unaccepted; a new finding on a covered record is not covered; every finding gone is Closed; an acceptance never changes a row's rule, group, order or Exploited in range)
- [x] Data: `risk_acceptances` (ID, name, reason, `accepted_until`, revision, `created_by` / `updated_by`), its covered findings, and its history (each save's previous end date, reason, findings, who, when); models and an Alembic autogenerate migration
- [x] API: preview → save through `/changes/preview` (target `risk_acceptance`: create, edit, remove) with field diffs and warnings (end date not after the assessment date blocks; a finding not in the snapshot blocks; unticking a finding warns it becomes unaccepted), a revision check (409), saving rebuilds the snapshot; `GET /acceptances` (search, state, team) and `GET /acceptances/{id}` (with its history); `GET /report/priorities` adds each Where to focus row's acceptance and the Accepted risk panel; the findings a record or a folded row can accept (for the create steps). Every mutating endpoint takes `get_current_user`. Tests (409, blocking and warnings, Summary's responses unchanged)
- [x] Docs: SPEC, GLOSSARY (Risk acceptance, Accepted until, Ended, No longer needed), `.claude/rules/domain-invariants.md`; DECISIONS D-96 built note (data and API)

## M85: Risk acceptance, pages (D-96)
Planned 2027-01-01 (user), after M84; its own session. Facts only; every state, placement and count from the backend.
- [x] Priorities: the Accepted risk panel between the Support roadmap and Where to focus (the roadmap's grid with Ended first, rows linking to the editor, its empty state), Where to focus's "Accepted until …" / "Acceptance ended …" chip with its hover, Accept risk… in a row's ⋯ menu (a folded row offers its members). Tests
- [x] Create steps in the main section (Findings with checkboxes, pre-ticked; Name, reason, end date; the D-4 preview), the editor (`/acceptances/<id>`: Details, Findings, History tabs, `SaveBar`, `useUnsavedGuard`, 409 "This record changed. Reload it.", removal under More actions), Accept risk… on a record page's findings. Tests
- [x] Manage: the Risk acceptances page (search, State filter, team; view state and URL; the three empty states). Tests
- [x] Docs: DESIGN, the help page (what an acceptance is and is not), tooltips, `terms.ts`, `.claude/rules/ui-design-system.md`; DECISIONS D-96 built note (pages)
- [x] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440 (the Accepted risk panel, a row's chip and hover, the create steps with several findings across a folded row, the editor's History, the Manage list): PASS after two fixes: the Where to focus chip was cut to "Accepted u…" at 1024 (now wraps between words), and the Manage table's Findings column collapsed at 768 (Renewals now hides after Saved); no page scrolls sideways at any width; the panel folds at 1024 as the Support roadmap does

## M85b: Risk acceptance, easier to start (D-96 follow-up)
Asked 2027-01-01 (user) after M85.
- [x] Record pages: Accept risk… in the header beside Edit (shield icon), shown when the backend lists a finding to accept (Likely unsupported included). Tests
- [x] Platforms and Services: row selection (header checkbox, Select all N matching across pages, cleared by a filter), a bulk bar's Accept risk…, a Software filter pre-ticking its product. Tests
- [x] Findings step: Tick only chips per product and release line. Tests
- [x] Docs: DESIGN, `.claude/rules/ui-design-system.md`, the help page, DECISIONS D-96 follow-up note
- [x] Screenshots at 768, 1024 and 1440 (a record page's header, Platforms with 5 CentOS platforms selected, the Findings step with Tick only, Services with one selected): PASS; Platforms and Services already scrolled sideways at 768 before this change (the checkbox adds 24 px)

## M86: Helm chart (D-97)
Planned 2027-01-01 (user), after the production images and compose's `prod` profile. No app code changes expected; nothing contacts a cluster during the build (the chart is checked with `helm lint` and `helm template` only).
- [x] Chart `deploy/helm/tps/` (`Chart.yaml`, `values.yaml`, `templates/`): backend and frontend Deployments and Services, each with its own `image.repository` / `image.tag` (defaulting to the chart's `appVersion`), replicas, resources and pod security (non-root, read-only where the image allows, no privilege escalation, dropped capabilities); probes on the backend's `/health` and the frontend's `/`
- [x] Database: `database.existingSecret` (key `DATABASE_URL`) required, with a clear `helm` error when missing; no database, password or subchart in the chart
- [x] Migration Job (`pre-install`, `pre-upgrade` hook, backend image, `alembic upgrade head`, the hook deleted on success, a backoff limit); the Deployments start only after it
- [x] Optional Ingress (`ingress.enabled`, class, host, TLS secret, annotations): `/api` and `/health` to the backend, `/` to the frontend; the read-timeout and body-size annotations for ingress-nginx in the default values, as comments for other controllers
- [x] Configuration: the backend's `Settings` as env vars from values; `evidence.existingSecret` for `GITHUB_TOKEN` / `GITLAB_TOKEN` (optional); a ConfigMap checksum on the pod so a change rolls the pods
- [x] `NOTES.txt` (the URL, the no-sign-in warning, how to see the migration Job); an optional NetworkPolicy (off by default; egress to the evidence sources, ingress from the controller)
- [x] Checks: `helm lint` and `helm template` against the default values and a full example (Ingress, TLS, both Secrets) run in a container (no Helm on the host); a `kubeconform` pass on the rendered manifests if available; the rendered Job, Deployments and Ingress read through
- [x] Docs: `docs/DEPLOY.md` (build and push both images, create the `DATABASE_URL` Secret, a CloudNativePG `Cluster` example for PostgreSQL 17 and the Secret it produces, install and upgrade, rolling back one image, the long-request timeout, keeping TPS internal until sign-in exists, egress); CLAUDE.md's docs list; DECISIONS D-97 built note
- [ ] Later (user, on a cluster): install on a test cluster with CloudNativePG, load data, upgrade one image, check a refresh through the Ingress

## M87: Risk by criticality as a risk matrix (D-98)
- [x] Domain: `matrix_band` per cell (`domain/home.py MATRIX`), columns No end yet … EOL; unit test of the whole matrix
- [x] API: `RiskCell.matrix_band` (null for Not assessed); `RiskRow.cells` in the new order
- [x] Tokens: `mark-*-subtle`, `mark-on`, `mark-on-extreme` (light; dark tints for later)
- [x] Panel: 10F painting (fill for moderate, high, extreme with records; tints otherwise; Not assessed plain), counts centred; tooltip names the shading
- [x] Tests: domain matrix and order, Summary panel order and cell classes
- [x] Docs: DECISIONS D-98, SPEC, DESIGN §3 and Summary, `.claude/rules/ui-design-system.md`

## M88: Rows per page in Where to focus (D-99)
- [x] Domain and API: `focus_page_size` (10, 25, 50, else 10) once expanded; `focus_page_sizes` in the view; tests
- [x] Panel: Rows per page select beside the Pager once expanded, in view state and the URL, back to page 1; test
- [x] Docs: DECISIONS D-99, SPEC, DESIGN, GLOSSARY, `.claude/rules/ui-design-system.md`

## Optional (not scheduled)
Milestones here are optional and are not part of the numbered sequence. Start one only when the user asks; give it the next M number then.

### Roadmap by quarter with yearly goals (O-8)
Deferred after M29: start only after TPS has been used with real data and the M27–M29 review checklists are closed. Facts only, every value computed in `domain/`; no effort, capacity or load numbers (D-14).
- [ ] Resolve O-8's open questions with the user and record the result as a D-entry (replacing O-8)
- [x] Decide whether a deadlines-only quarter view (support ends by calendar quarter, no new data) ships first as its own milestone (yes: the Support roadmap, D-53, M32; planned items and goals would attach to it)
- [ ] Domain: `domain/roadmap.py` (pure): quarter placement, "planned after support ends" and "No plan" flags, goal progress counts, the "finding still present" check. Unit tests
- [ ] Data: roadmap items and yearly goals (models, Alembic autogenerate migration), `created_by` / `updated_by` on every write
- [ ] API: preview → save with a revision check (409) for items and goals; saving rebuilds the report snapshot
- [ ] Page: Roadmap in the Report sidebar (quarters, deadlines, items, goals with progress); "Add to roadmap" from Where to focus and record pages; a "Planned for Q2 2027" chip on Where to focus
- [ ] Tests: domain rules, endpoints (409), page states (DESIGN §7)
- [ ] Docs: SPEC, DESIGN, GLOSSARY, `.claude/rules/ui-design-system.md`; DECISIONS built note
- [ ] Review checklist (DESIGN.md §10) with light-theme screenshots at 768, 1024 and 1440


### Dockerfile reading and registry tags (D-65, later)
Started 2026-12-29 and split by the user: Dockerfile reading is M50 (D-71), registry tags M51 (Docker Hub, Quay) and M51b (other registries, the official-images list) (D-72).
- [x] Read a pasted or uploaded Dockerfile's `FROM` lines, stage names and `ARG` defaults (no build, no pull), listing each reference to tick (M50)
- [x] A Docker Hub / Quay release source: newer tags in the same line and variant (APIs and rate limits checked 2026-12-29, D-72; scheduled as M51 and M51b)
