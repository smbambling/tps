# Decisions

Settled decisions are listed first; open items follow. Tie-break rule (user): **when sources conflict, choose the option with the best detail and user experience.**

## Decided

- **D-1 Users:**
  - Operations manager and operations director edit.
  - The CTO reviews only (read-only once logins exist).
- **D-2 Stack:**
  - Backend: FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic.
  - Frontend: React + TypeScript + Vite + Tailwind/shadcn.
  - Database: PostgreSQL 17 only.
  - Development: everything runs in `docker compose` (db, backend, frontend); developers need only Docker.
  - Python 3.14 in the container image, dependencies locked with `uv`.
- **D-3 Dev data:** a plain-SQL `pg_dump` committed as `data/dev_seed.sql`, with scripts to dump and restore it. No SQLite.
- **D-4 Edits:**
  - The server always previews before it saves (field diffs + impact warnings). No server-side drafts.
  - Each aggregate has an integer `revision`. Saving with a stale revision returns `409`, and the UI says "This record changed — reload".
  - UI (revised 2026-12-24, user): **Save is always available** once something changed; there is no separate "Review changes" step. On Save the UI runs the preview first:
    - only informational notes (e.g. "Changing Prometheus shows everywhere it is used") or none → it saves straight away and confirms ("Saved", with the notes);
    - warnings → it shows a compact review (the warnings plus the changed fields) and the button becomes "Confirm save";
    - blocking issues → the review shows them and Save stays disabled;
    - no field changes → nothing is saved ("No changes to save").
  - The full field diff stays available on demand ("Show changes"), not as a required step.
  - Removal keeps its preview + confirmation (SPEC §2.6).
- **Auth (future):**
  - No logins in v1.
  - Identity comes only from `auth.get_current_user()`, which returns a fixed local user for now.
  - Every write records `created_by` / `updated_by`.
- **D-5 Lifecycle vs runway:** these are separate fields and separate displays.
  - Lifecycle status: Supported / Maintenance / Extended / EOL / Unknown.
  - Support-ends band: dates only. Red, Amber, Green within 6 calendar months, Gray when there is no usable date.
- **D-6 Reporting:**
  - The live web app only.
  - No offline HTML, Markdown, or print export in v1.
- **D-7 Currency band:**
  - Version currency has its own band: Amber = confirmed update, Green = current, Gray = unknown or incomplete.
  - It is never combined with the runway band.
- **D-8 Assessments:**
  - Each dimension has its own labelled scale (see Open O-4), plus "Not assessed".
  - Staff proficiency is a single team-level rating per service or platform. Individuals are not rated.
- **D-9 Badges:**
  - Compact dot/count badges with lifecycle text (EOL, Maintenance, Extended).
  - Explanations live in column tooltips, with aria labels. There is no legend.
- **D-10 Jira:**
  - Store tickets individually.
  - Count each ticket and each participant once.
  - Attribute a ticket to an instance when possible; otherwise it stays shared at the service/platform level.
- **D-11 Fields to add:**
  - platform category
  - instance display name
  - runtime dependencies under a component
  - lifecycle phase
  - Jira drivers
  - Also drop `local_notes`.
- **D-12 Shared profile edit:**
  - The user explicitly chooses "update all instances" or "only this instance".
  - The preview shows which instances each choice affects.
- **D-14 No staffing numbers:**
  - Show facts only, e.g. "42 tickets, 70% maintenance, 2 participants".
  - Never derive headcount, capacity, or effort.
- **D-16 K3s/RKE2:**
  - Use the earlier of two end-of-support dates: the official/vendor date, or the date from the N/N−1/N−2 rule.
  - The N−2 date is the release date of the third newer minor. Until that minor has shipped there is no rule date and only the vendor date applies; the date is never projected. Ties go to the vendor date.
  - The tooltip names which rule set the date.
- **D-17 Legacy:**
  - No YAML importer; data will be re-entered.
  - The legacy fixture is kept for reference only.
- **D-18 Suggestions:**
  - A small "Where to focus" section next to the data.
  - Suggestions come from deterministic, tested rules in the backend. Each one cites the facts that triggered it. No AI-generated text.
- **D-20 Lifecycle urgency (ranking key 1):** EOL → Extended → Maintenance → Unknown → Supported; the support-ends date breaks ties.
- **D-21 Assessment scales (resolves O-4):** each dimension starts at "Not assessed".
  - Business criticality: Low, Moderate, High, Critical.
  - Observability coverage: None, Basic (up/down), Operational (metrics + alerts), Comprehensive.
  - Documentation coverage: None, Basic, Operational, Complete and current.
  - Staff proficiency (team-level): None, Learning, Proficient, Expert.
  - Single point of failure: No, Yes.
  - Change difficulty is dropped (unrequested, subjective, overlaps Jira facts).
- **D-19 Tests:**
  - Claude runs only targeted tests, quietly (`pytest -q -x --tb=short`).
  - The user runs the full suite at milestones and reports only failures.
- **D-22 Edit-flow details (M2):**
  - Removing a catalog product that is still installed is blocked; removing a platform or service never removes products.
  - "Only this instance" (D-12) forks the shared profile into `{profile}-{instance}` and repoints only that instance.
  - Installation IDs are unique per owner (platform or profile); profile, instance and chart-installation IDs are global.
  - Blocking impacts make save return `422` with the preview; nothing is written.

- **D-23 Report details (M3):**
  - Service installations are counted per instance (a shared profile on two instances is two installations). Runtime dependencies and chart versions are evaluated as installations of their owner.
  - Needs attention: one entry per item; each installation yields at most one finding, most severe first: Support ended (Red) → EOL → Support ends within 6 months (Amber) → Extended. Update availability and Gray/Unknown are not findings. A shared-profile finding is listed once with its instances; the Software tab lists one finding per version with its installation count.
  - Only the latest snapshot is stored. Reads rebuild it when missing or assessed before today (UTC). Team filter and pagination run server-side.

- **D-24 Duplicate (M4):** `POST /api/v1/changes/duplicate` builds an unsaved draft in `domain/duplicate.py`; nothing is written until the normal preview → save.
  - Copies get fresh unique IDs (generated from the source name), names end in " (copy)", and every assessment `notes` is cleared; other assessment values are kept.
  - Platform/service: the user chooses a shared or separate Jira component (separate starts empty and is flagged for review).
  - Service copy: profile, instance and chart-installation IDs are renamed and references remapped.
  - Instance copy: added to the same service draft (saved at the service's revision), sharing the source profile; no Jira choice, since instance attribution comes from the service + host platform components.
  - The response lists `review_paths` (names and IDs) for the editor to highlight.

- **D-25 Evidence (M5):**
  - Catalog sources are `provider[:key]` references, validated in `domain/sources.py`. An invalid one blocks the save.
    - Lifecycle: `endoflife:<product>`, `rgs:<table>` (a Rancher Government heading slug, e.g. `rke2-k3s`), `manual`.
    - Release: `endoflife:<product>`, `k3s-channels`, `rke2-channels`, `github:<owner>/<repo>`, `gitlab:<project path>`, `helm` (the product's chart repository and name; HTTP(S) only, no OCI).
    - `*-channels` also read the fixed GitHub repository (`k3s-io/k3s`, `rancher/rke2`) for dated releases; the source fails only if both halves fail.
  - Evidence stores dates, not phases. The phase is derived on the assessment date: Maintenance from the maintenance date (endoflife eoas / RGS EOM), EOL after the support end (eol / RGS EOL).
  - Extended support is opt-in per product ("Extended support purchased"). When it's ticked and endoflife.date has an extended date, support ends then, and the version shows Extended once normal support has ended. Otherwise extended dates are ignored.
  - Precedence per version line: manual entries → the configured provider → the Kubernetes-upstream fallback (`endoflife:kubernetes`, labelled "Kubernetes upstream (fallback)"). The fallback is fetched automatically for K3s/RKE2 only. The D-16 earliest-date rule applies on top of whichever source wins.
  - Currency: `same-line` is the matched lifecycle version line, else major.minor. `latest-stable` is the highest stable release. Pre-releases never count. The N−2 rule uses the earliest stable release date of each minor.
  - Refresh: manual only (O-2), one at a time (`409` while one runs). Each source that succeeds replaces its own evidence; a failed source keeps its previous evidence and is listed in the run. Evidence of sources a product no longer uses is removed. The snapshot rebuilds afterwards.
  - Optional env: `GITHUB_TOKEN`, `GITLAB_URL` (default gitlab.com), `GITLAB_TOKEN`. `docker-compose.yml` passes them through from the host. Without a token GitHub allows 60 requests an hour; when the quota is used, the failed source says so (with the reset time) instead of a bare HTTP 403.
  - Catalog convention (user): prefer endoflife.date for lifecycle and release evidence; use GitHub/GitLab releases only for products endoflife.date does not list. A refresh that uses a GitHub/GitLab source also fetches the endoflife.date product list; when that list has the product (by product ID, repository name or display name, aliases included), the source gets an advisory naming the endoflife.date key. Advisory only: the source is still fetched and nothing changes automatically.
  - Downloads: at most 2 requests at a time per host (8 overall). A dropped connection (ConnectError, RemoteProtocolError) is retried once after 1 s; HTTP error responses and timeouts are never retried. Env: `EVIDENCE_PER_HOST_CONCURRENCY`, `EVIDENCE_RETRIES`.
  - Catalog editor (M9):
    - The endoflife.date key is looked up by name (`GET /evidence/endoflife/search`): exact name/alias, then prefix, then substring, up to 10. The product list is cached for an hour.
    - "Check source" (`POST /evidence/check`) fetches one source of the unsaved product and summarises it (version lines with support ends, or release count and newest stable releases). Nothing is stored; a provider error comes back as a message.
    - Manual entries are the main table when the lifecycle source is Manual; for other sources they are "Override dates for a version line" under Advanced (precedence unchanged).

- **D-26 Jira import (M6):**
  - The CSV is uploaded on the **Jira** page as text (JSON body, max 5 MB) and parsed in `importers/jira_csv.py`. Preview first (nothing written), then Import.
  - Headers match case-insensitively, with any `Custom field (…)` wrapper removed. Repeated columns (Component/s, Implementors, Drivers) are merged. Dates: Jira DC `dd/MMM/yy h:mm a` (and 4-digit years) or ISO; times without a zone are read as UTC.
  - A missing Issue key or Component/s column is a file error and nothing is imported. A row without a key is skipped; a repeated key uses its last row; an unknown work type or unreadable date is a warning and the value is left empty (unspecified).
  - Tickets are upserted by upper-case key; the report counts new / updated / unchanged. Every import's report is kept.
  - Unattributable tickets (no component, or none matching a service/platform) are stored and listed, but count nowhere; an inventory change can attribute them later. The Jira page also lists the stored ones that are unattributable today.
  - Drivers (O-5): an editable list (setting `jira_drivers`, starting with the O-5 values) saved through preview → save with a revision check (409). Values are matched case-insensitively. Unknown ticket values are imported and warned about; removing a value tickets still use is a warning; duplicate values block the save.

- **D-27 Helm (M6):**
  - Discovery (`POST /helm/discover`, read-only) fetches the exact archive from the chart repository's `index.yaml` (`urls[0]` of that version; HTTP(S) only, max 20 MB) and reads it in memory: `Chart.yaml`, `values.yaml`, `requirements.yaml`, and packaged subcharts (`charts/*.tgz` and `charts/<name>/`). Parent values override a subchart under its name or alias; a dependency condition that resolves to false marks the subchart "disabled by values". Templates and hooks are never read.
  - Imported values are deep-merged over the defaults (an image that differs is `helm-values`); an imported manifest yields the pod-spec images of its workloads (`helm-manifest`). Both are discarded after parsing.
  - Candidates: the root chart's appVersion, each subchart's appVersion, values images (`repository` + `tag`/`registry`/`digest` maps, or `image: "repo:tag"`), and manifest images. They are matched by normalized name to software catalog products (ID or display name), trying the chart product's `candidate_product_ids` first. A name matching several products, or one product discovered with different versions, is **ambiguous** and its version stays Unknown. An image without a tag stays Unknown (the note names the appVersion).
  - Adoption (`POST /helm/adopt`) returns an unsaved draft: each selected candidate creates or updates an installation in the instance's profile owned by the chart, with its provenance and the discovery's chart context. A version the user types that differs from the discovered one is a manual override. Existing manual overrides are never replaced. Linking an existing independent installation is a separate selection that sets only its owner. Nothing is ever linked automatically.
  - Chart context = `repository|chart name|chart version` (repository: the chart's override, else the catalog's). A chart-owned, non-manual version is `valid` while its context matches and `stale-chart-context` otherwise (Gray support-ends). This is applied on every service preview/save (with a warning listing the components that became stale) and in the report, so a catalog repository change also shows as stale. Reverting the chart makes them valid again.
  - An installation's owner chart must be on an instance that uses its profile (blocking). Removing a chart in the editor leaves its components as independent installations.

- **D-28 Where to focus (M7, refines D-18):** rules in `domain/focus.py`, applied to each platform and service (own facts only; platform risk is never inherited). "High+" = business criticality High or Critical. Rules in priority order:
  1. **Critical with lifecycle risk**: High+ and at least one Needs-attention finding. Cites the criticality and the findings. **The only rule shown by default.**
  2. **Single point of failure or thin observability**: High+ and (SPOF Yes, or Observability None/Basic).
  3. **Heavy Jira activity**: 5 or more tickets (All work) and (50% or more unplanned, exactly 1 participant, or Documentation None/Basic). A service uses its service-level count (each ticket once).
  4. **Assessment incomplete**: criticality Not assessed on a record with findings or 5+ tickets, or High+ with other dimensions Not assessed.
  - Each suggestion cites only the facts that triggered it. "Not assessed" never counts as None, Basic or Yes.
  - Records are ordered by best rule, then Critical before High, then the platform/service sort key.
  - UI: a section beside Needs attention on the Platforms and Services tabs (team-filtered, paged at 10). "Show other rules" reveals rules 2–4 and is kept in the tab's view state.

- **D-29 UI structure (2026-12-24, user):** a usability pass across the app (M8–M11). Navigation and editor placement are refined by D-30.
  - **Sections:**
    - Home: a summary for the CTO and editors.
    - Report: Platforms, Services, Software, Service matrix, Completed work.
    - Manage: Inventory, Catalog, Jira import, Settings (Teams, Jira drivers).
  - **Detail pages:** every platform, service and product has a read-only detail page with an Edit button. Report rows, findings, inventory and search link to it.
  - **Page template:** header (title, one-line purpose, primary action at top right), then toolbar (search, filters), then content.
  - **Editors:**
    - Platforms and services: full pages in sections with a sticky Save bar.
    - Small records (teams, catalog products): edited in a side panel over their list. *Superseded by D-30: every create and edit opens in the main section.*
    - Rarely used fields go under "Advanced", and unsaved changes are flagged.
  - **One attention list:** Where to focus is the prioritised list, and Needs attention is its full list, so a finding is never shown twice side by side. On Home, focus suggestions cite how many findings they rest on; the findings themselves appear once, in Needs attention.
  - **Plain-language names:** the UI says "Software set" for a component profile, "Support ends" for runway, and "Support status if not tracked" for the recorded lifecycle phase. Code and API names stay unchanged.
  - **Editors (M9):**
    - Platform and service editors use tabs (Details, Instances/Software, Assessment), kept in `?tab=`; a dot marks a tab with unsaved changes or review marks.
    - A sticky Save bar shows "Unsaved changes", Discard, Save and More actions. Leaving the page with unsaved changes asks first (in-app links via the data router's `useBlocker`, reload/close via the browser).
    - The shared software set choice is asked only when a shared set actually changed, next to the Save bar: all instances, or one named instance gets its own copy.
    - A layered platform records its OS in an "Operating system" picker (sets `is_os_layer`); other layers are listed below it.
    - Catalog products are edited in a side panel: type first, name and purpose, "Where facts come from" (each source with a plain description; endoflife.date marked Preferred), then Advanced (ID, update check, extended support, chart candidates, overrides). The list shows sources, usage and the last refresh outcome (`GET /catalog/summary`, `domain/catalog.py`).
    - Chart components read as text with their provenance; Unknown versions explain why; components can be unlinked in bulk. IDs and repository overrides are under Advanced.
  - **Visual rules:**
    - Status always pairs colour with text.
    - One date format: `YYYY-MM-DD`, with `HH:MM` local time where a time matters (`frontend/src/lib/format.ts`).
    - Plain-language labels, with tooltips kept for detail.

- **D-30 Design direction (2026-12-25, user):** the look, navigation and create/edit flows in `docs/DESIGN.md`, chosen from the design-directions canvas.
  - **Look:** light and cool ("Instrument"). IBM Plex Sans and Mono, a single blue primary (`#2F5BEA`) and semantic status tokens. The summary-card style was borrowed from the dark direction. Dark mode comes later from the same tokens.
  - **Navigation:** a Report | Manage switch. The sidebar shows one area's pages; Settings and Refresh evidence sit in the sidebar footer; ⌘K searches everywhere.
  - **Create/edit:** guided steps to create, direct editing after. Everything opens in the main section; the catalog's M9 side panel moves into the main section.
  - **Rules:** No Slop UI's banned patterns and review checklist are adopted as project rules (`docs/DESIGN.md` §9–10). The third-party skill is not installed.
  - **Borrowed patterns:** PatternFly (filters, bulk selection, empty-state kinds, notifications drawer) and Carbon (status = colour + shape + word).
  - **Built in M10 (2026-12-25, user):**
    - Summary cards are one per status: EOL, Ends soon, Updates available, Unknown (`SummaryStatus`). The backend counts them (`domain/report.py summary_cards`); a record with an update also counts under its band. The Overview endpoints take a `status` filter that narrows the rows only, never the cards, Needs attention or Where to focus. Home cards link to the Overview tab that holds their records.
    - The support-ends band labels are EOL, Ends soon, Supported and Unknown. Lifecycle Maintenance and Extended use the warning triangle with their own word.
    - The table toolkit is applied to Overview and Catalog; M11 applies it to the other report pages. Column sorting on Overview is offered only when every row fits on one page.
    - The catalog editor has two tabs, Details and Sources, with rarely used fields under Advanced. A create flow's draft is kept for the browser session, so leaving a create flow does not ask; editing an existing record still does.
  - **Built in M11 (2026-12-25):**
    - Service matrix is services × status: one row per instance with its own Lifecycle and Support ends, a Software rollup (support-ends counts over the most-at-risk installation of each product) and an Updates count. Expanding the row lists each product. There are no per-product columns. The response carries `rollup` and an ordered `software` list per instance, replacing `columns`/`cells`.
    - Inventory shows each record's own Lifecycle and Support ends from `GET /report/inventory-status` (`domain/report.py record_statuses`). Records not yet in the snapshot say so. Row actions are an Edit icon and a ⋯ menu (Edit, Duplicate, View in report). Platforms filter by category; editor Previous / Next follows the same search and category.
    - Completed work hides records with no tickets (for the current work-type filter) until "Show records with no tickets" is on. The work mix is a thin bar of the backend's percents plus written counts, in primary shades, never status colours. Drivers show the top two by count and "+N more" with all of them in a tooltip.
    - The Jira page is import only: a file picker with drag and drop, preview, import, unlinked tickets and history. Unknown drivers in stored tickets are shown in Settings. The import preview still warns about them and links there.

- **D-31 Both update scopes in the Version column (2026-12-25, user):** next to the arrow (`update_to`, from the product's Update check), the Version column shows the other scope in grey when it is newer and not already the arrow target. That is the newest stable release in the version's release line ("7.x 7.10") or the newest stable release overall ("Latest 10.3").
  - Computed in `domain/currency.py other_releases` as `release_line`, `latest_in_line` and `newest_stable` on each evaluated installation. The release line is the lifecycle line when one matched, else major.minor. Pre-releases never count.
  - Display only: the currency band, findings, sorting and summary cards still follow the configured scope (D-7). Nothing is shown when currency is Gray (no comparison, stale chart context, missing K3s/RKE2 revision).
  - Display: the version, the arrow target and a grey tag sit in fixed-width slots so they line up down a column. The tag reads "Latest 1.31.11" (newest overall) or "4.20.x 4.20.48" (newest in the line, when the arrow already goes to the newest overall). Release names drop build metadata (`17.0.21.1+2` → `17.0.21.1`, `lib/format.ts shortVersion`); K3s/RKE2 revisions stay. The hover text gives everything in full, including "this version" when the recorded version is already the newest in its line.
  - Service matrix: the Updates count lists each product's update and latest release on hover or focus. Expand all / Collapse all opens every instance; the state is kept with the page's view.

- **D-32 Add to catalog from Helm discovery (2026-12-26, user):** discovered chart components that match no catalog product can be added to the catalog from the Discover dialog, with suggestions the user confirms. The catalog is never changed automatically (SPEC §3.4 spirit, D-18).
  - Unmatched candidates are listed as **Not in catalog**. Each gets a suggested product:
    - a clean display name from the image (`quay.io/prometheus/prometheus` → Prometheus);
    - an endoflife.date key from the existing name lookup (D-25), preferred;
    - otherwise a GitHub repository guessed from the chart's source links or the image path, shown as a suggestion to check.
  - Suggestions use the Artifact Hub images declared for that exact chart version (D-33) when the chart is listed there; otherwise Discover's findings alone.
  - Default selection: declared images with a source match start ticked. Helpers with nothing to track (config reloaders, webhook cert generators, `kubectl`/`busybox`, init containers) and anything Artifact Hub does not declare start unticked.
  - A name check flags a suggestion that looks like an existing product ("prometheus-operator: did you mean Prometheus Operator?") before anything is created.
  - **Add N to catalog** creates the products through the normal preview → save (D-4), each with its source. Discover then re-matches. Adopting components stays the separate, explicit step it is today (D-27).
  - Name cleaning, source guesses, default selection and the duplicate check live in `domain/`; the dialog only renders them.

- **D-33 Artifact Hub and the GitHub limit (2026-12-26, user):**
  - **Artifact Hub** (`https://artifacthub.io/api/v1`, public, no key), for Helm charts only:
    - New release source `artifacthub:<repository>/<chart>` (e.g. `artifacthub:prometheus-community/kube-prometheus-stack`) beside `helm`. One package document gives available versions with dates and app versions, plus prerelease, deprecated and "contains security updates" flags. It also covers OCI-hosted charts, which `helm` cannot read (D-25).
    - Per-version declared images (`/packages/helm/<repo>/<chart>/<version>`) feed D-32's suggestions and are shown beside Discover's findings. Discover still reads the exact chart archive; Artifact Hub never replaces it, and its images never set an installed version.
    - A deprecated chart shows that as a fact on the product. Security report counts are **not** shown (an update or scan never implies a vulnerability, D-7); at most a link to the Artifact Hub page.
    - Requests follow the evidence download limits (D-25); a failed Artifact Hub source keeps its previous evidence.
  - **GitHub rate limit:**
    - `GITHUB_TOKEN` (already supported, D-25) stays the main fix: 5,000 requests an hour instead of 60. The UI says so when the quota runs out.
    - Fallback for `github:<owner>/<repo>`: when the API quota is exhausted, read `https://github.com/<owner>/<repo>/releases.atom` (outside the API quota). It lists only recent releases: enough for currency (newer release and its date), not for the K3s/RKE2 N−2 rule, so `*-channels` sources keep the API and channels. The refresh run notes which sources used the feed.
    - endoflife.date stays preferred wherever it lists the product (D-25 convention).
  - **Built in M12 (2026-12-26):**
    - `providers/artifacthub.py`: package versions (date from `ts`, prerelease), the deprecated flag on each release (`ReleaseEvidence.chart_deprecated`), and per-version declared images. A chart without an `artifacthub:` source is looked up by its repository URL and name (search API). The deprecated fact reaches the catalog list, Software rows and the product page as a "Deprecated chart" tag linking to the Artifact Hub page; it never changes a band.
    - Suggestions are `domain/helm_catalog.py`, one per distinct unmatched name; the root chart's own appVersion is left out. When Artifact Hub doesn't list the chart, nothing starts ticked. A suggestion that looks like an existing product (contained name or similarity ≥ 0.8) starts unticked with "did you mean …?".
    - Add N to catalog previews every product first; any warning or blocking issue opens a compact review, else it saves directly.
    - The releases-feed fallback applies to `github:` sources only; a run result carries `note` and the evidence drawer lists it under "Read another way".

- **O-1 Jira:** Data Center; no automated access. Users export CSV via the JQL in `docs/JIRA.md` and upload it; TPS upserts by issue key. Instance attribution = service component + host platform component.
- **O-2 Refresh:** evidence refreshes only when the user clicks a button.
- **O-3 Hosting:** likely Kubernetes (not final). Keep the app stateless and configure it by env vars.

- **O-5 Jira Drivers:** keep the Jira multi-select field. The starting values are Lifecycle/EOL, Security, Incident, Upgrade, Automation, Documentation, Request, Compliance/Audit, Observability, Tech debt, and Performance/Scaling. Values are data, not code: TPS keeps an editable list, and import warns about values it doesn't recognize instead of rejecting them.

## Open

- None.
