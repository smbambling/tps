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
- **D-7 Currency band (comparison scope replaced by D-39):**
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
  - **Counted on the draft (2026-12-27, M17 review):** the choice is asked only for a set still used by 2+ of its saved instances in the proposal. An instance split off or moved with "Same software as" in the same draft no longer counts, so editing a shared set and then splitting one instance off doesn't block the save; the editor and the backend now count the same way.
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
  - **Instance copy from the draft (2026-12-27, user):** the request may carry the editor's `draft`, so an instance can be copied before the service is saved or with unsaved changes; the copy joins the draft in place (no dialog, nothing saved).
  - **IDs while drafting (2026-12-27, user):** an unsaved instance's ID follows its name (backend suggestion, `-N` if another instance in the draft has it) until typed by hand; a new software row's installation ID follows its product while it is still the default, so changing the product never leaves two rows on one ID. The duplicate-ID blocking message names the software set (or platform) and the products.
  - **New rows and sets (2026-12-27, user):** Add software / Add layer start on "Choose a product" (no preselected catalog entry; the ID stays empty until a product is chosen, and saving with none is blocked as `no_product`). On a service's Software step, "Copy to a new set" gives the instance its own set starting from its current set's own software (chart-installed software stays with its chart); "New empty set" starts empty.
  - **Software step by set (2026-12-27, user; replaces the set picker above):** the Software step shows one block per software set, headed by the instances that use it ("Software on all instances" when one set covers them all), with each instance's Helm charts inside its block. "Runs different versions" splits an instance off with a copy of the block's software; "Same software as" moves it onto another block, and a set nobody uses is removed. A Helm chart's software moves with its instance either way. Set names come from their instances and follow renames until typed by hand; names and IDs live under Advanced. The Instances step no longer shows a set column. No data model or backend change.
    - Helm charts belong to the set (D-42), so each block has one Helm charts section. "Same software as" asks first when the instance's own list (used by nobody else) has software or charts, since it is replaced.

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

- **D-31 Both update scopes in the Version column (2026-12-25, user; tag replaced by D-39):** next to the arrow (`update_to`, from the product's Update check), the Version column shows the other scope in grey when it is newer and not already the arrow target. That is the newest stable release in the version's release line ("7.x 7.10") or the newest stable release overall ("Latest 10.3").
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

- **D-34 Charts drive updates; Anitya; finding sources (2026-12-26, user; components of custom or unlisted charts refined by D-44):**
  - **Chart upgrade is the update signal** for software a chart installs (installations owned by a chart installation, D-27). It can't be updated separately from its chart, so the chart is what the user acts on.
    - At refresh, for each Helm chart product listed on Artifact Hub (D-33), read the images declared for the **newest stable chart version** (one request per chart). Match them to the chart's components by image name, as Discover does (D-32).
    - The Version column arrow on a chart-owned component reads as the chart upgrade: `3.17.0 → 3.18.0`, "chart 96.10.0 brings 3.18.0". Its currency band (D-7) follows this comparison, not the product's upstream Update check.
    - A version pinned by imported values or entered by hand still compares with the chart (the chart stays the reference); the hover names the pin: "chart 96.10.0 defaults to 3.18.0; your values pin 3.15.0" or "recorded manually". The fix is then the pin, not the chart upgrade.
    - The upstream release stays a grey informational tag (as D-31's other scope): it shows when a chart lags upstream or when choosing between charts. It never sets the band.
    - Charts Artifact Hub doesn't list (private charts) get no chart-upgrade signal for now (no download of the newest archive at refresh); their components show Gray currency with "no chart comparison" rather than an upstream arrow. As a fallback they carry a link to where the software's releases are published, for the user to check by hand:
      - from the component product's own source: `github:o/r` → `https://github.com/o/r/releases`, `gitlab:g/p` → its releases page, `anitya:<id>` → the Anitya project page, `endoflife:<p>` → its endoflife.date page;
      - with no such source, no link; the hover offers Find sources.
      - The link is information only: it never sets a band, a finding or the arrow. The chart itself still shows its own newer chart version from its `helm` source.
    - Independent installations (not owned by a chart) keep the upstream comparison.
  - **Anitya** (`https://release-monitoring.org/api/v2`, public, no key): new release source `anitya:<project-id>` (e.g. `anitya:22896` for IRRd). Versions with dates and pre-release flags; no support dates. Always pinned by project ID, never resolved by name at refresh (names collide: "longhorn" matches an unrelated PyPI package). Outside the GitHub quota.
    - **Naming (2026-12-27, user):** the UI, messages and user docs call it **release-monitoring.org** (Anitya is the software the site runs). Code names, the `anitya` provider value and the stored `anitya:<project-id>` source string stay as they are.
  - **Source order (D-25 convention, extended):** software: endoflife.date (lifecycle and releases) → Anitya → GitHub/GitLab as the last resort; Helm charts: Artifact Hub → the repository index. Lifecycle dates for products none of these list stay manual entries with a link to the vendor's policy page.
  - **Find sources:** the app suggests sources for a product and the user confirms them; it never sets a source on its own (D-18 spirit).
    - From the product's name, ID and any known repository, chart or image: endoflife.date (name/alias match), Anitya (search by name; a project whose homepage is the product's known repository ranks first), Artifact Hub for charts (repository URL and name, D-33), and GitHub/GitLab from known links (D-32).
    - Each candidate shows what it is (ID, read from, homepage, latest version) and is ranked by the order above. Choosing one fills the source field; Check source and the D-4 preview follow as today.
    - Offered in the catalog editor's Sources tab, for products with no source in the catalog list, and in Discover's Not in catalog suggestions (an Anitya ID is offered only on a clear repository match, unticked).
    - Advisories in a refresh extend D-25's endoflife.date one: a `helm` source Artifact Hub lists gets "prefer artifacthub:…", and a GitHub/GitLab source Anitya tracks may get "Anitya also tracks this" (information only).
    - Matching and ranking live in `domain/`; providers only fetch.
  - **Not adopted:** the Red Hat Product Life Cycle API (endoflife.date covers RHEL and OpenShift); end-of-life.org (mirrors endoflife.date's 490 products); endoflife.ai (key, 50 requests a day free, sells risk scores); eol.network and EOSL.date (hardware); docs-site scrapers (fragile, one product each).

- **D-35 Show only the fields a choice needs (2026-12-26, user):** the catalog editor and create steps ask only for what the chosen package type and sources actually use. A field whose value a source already provides is filled from it, not asked.
  - **By package type:** a Helm chart offers only chart release sources (Artifact Hub, then the repository index) and no support-dates source, extended support or manual lifecycle; software offers only software sources (endoflife.date, Anitya, Rancher Government, K3s/RKE2 channels, GitHub/GitLab, Manual) and no chart fields.
  - **Artifact Hub chart:** no chart repository URL or chart name fields. Both come from the Artifact Hub package (`repository.url`, `name`), shown read-only as "From Artifact Hub", and are what Discover uses. The fields are asked only for the repository index source, or under Advanced as an override.
  - **One source for both:** when the support-dates source also gives releases (endoflife.date), New versions shows "Same as support dates" with a Change action instead of a second picker. Find sources (D-34) fills both from one choice.
  - **Dependent fields:** Extended support purchased only with an endoflife.date support-dates source; the manual-dates override only with a fetched support-dates source; Update check only once a release source is set; a GitHub/GitLab key field only when that provider is chosen.
  - **Create steps** follow the same rules: a chart is found on Artifact Hub first, and the repository URL and chart name are asked only when it isn't listed.
  - Which provider applies to which package type, and which fields a source fills, are backend data (`domain/sources.py` provider specs, served with the provider list); the frontend only hides and shows.
  - Hiding a field never deletes a stored value silently: a value that no longer applies is listed in the D-4 preview as removed.

- **D-36 Release line activity: attention without claiming EOL (2026-12-26, user):** when a product has no lifecycle evidence, the release history says how active the installed version's release line still is. This is shown as a fact. It never changes Lifecycle (stays Unknown), Support ends, Version currency, Needs attention findings or summary cards. CLAUDE.md rule 4 (no release-lag escalation) and the domain invariants stay as they are.
  - **Applies only when** the product has no lifecycle evidence for the version: no fetched dates, no manual entry, no recorded phase ("Support status if not tracked"). Any lifecycle evidence wins and removes both tiers.
  - **Release line:** the lifecycle line when one matched, else major.minor (as D-31). Activity = the date of the newest stable release in that line. Only stable releases count, for the line and for "newer line". A release without a date doesn't count.
  - **Tiers** (thresholds from the assessment date, on calendar months as Support ends):
    - **Quiet line:** no stable release in the installed line for **6 months** or more, and a newer stable line exists. A neutral chip: "4.2 line: no release in 9 months".
    - **Likely unsupported:** the same for **12 months** or more. A distinct badge, "Likely unsupported", with its own shape (not the EOL octagon or Ends soon triangle), colour + shape + word. The hover says it is inferred, not a vendor date, and gives the facts and the fix: "Last 4.2 release 4.2.9 on 2024-03-12 (21 months); newest line 4.5 (4.5.6, 2026-12-14). Inferred, not a vendor date. Add support dates to confirm."
    - A newer stable line is required: a single-line project that is simply stable never triggers either tier.
  - **Guards** (no tier is shown):
    - the release history may be incomplete: a GitHub source read from the releases feed (D-33), or no dated releases for the line;
    - ~~chart-owned components; the chart's own line~~ (lifted by D-44 points 6 and 7, built in M19);
    - the catalog product opts out ("Old release lines stay maintained without regular releases", a per-product checkbox shown only with a release source, D-35).
  - **Where to focus (extends D-28):** new rule **"Support unknown, release line likely unsupported"**, after rule 1 (Critical with lifecycle risk) in priority. It fires on the Likely unsupported tier only and cites the facts (product, version, months since the line's last release, newest line). It is shown by default when business criticality is High or Critical; otherwise under "Show other rules". The Quiet line tier has no rule.
  - Not in Needs attention or the summary cards: those stay evidence-based (D-29's single attention list is kept, since this appears only in Where to focus).
  - Computed in `domain/` (release line activity in `domain/currency.py`, the rule in `domain/focus.py`) from stored release evidence; no new fetches. The frontend renders the tier, the facts and the hover text the backend gives.
  - **Built in M14 (2026-12-26):** `currency.release_line_activity` → `EvaluatedInstallation.release_line_activity` (line, last stable release and date, full calendar months, newest line, tier, chip and hover text). Line labels drop `.x` ("4.2"), so `release_line` reads the same in tags. The feed guard is the GitHub feed's provider name on any release. The opt-out is `SoftwareProduct.old_lines_maintained`, dropped in the D-35 preview for charts or without a release source. The rule is `FocusRule.LIKELY_UNSUPPORTED`, fact `release_line`; a service counts a shared-profile installation once. The badge is a warning-tone outlined diamond.

- **D-37 Rollup and release-tag display (2026-12-26, user):** three display fixes from the Platforms view (IRRd IAD); bands and rules are unchanged.
  - **Updates rollup:** a platform, service or instance row shows "N updates" instead of "→ update". N is the backend's count of its installations with a confirmed update (Amber currency); hover or focus lists each one ("RHEL 8.10 → 10.3", "IRRd 4.2.7 → 4.5.6"), as the Service matrix Updates count does (D-31), with the chart wording for chart-owned components (D-34).
  - **Release-line tag (refines D-31):** the grey tag for the newest release in the line is worded so the line label doesn't read as a version: "newest in 4.2: 4.2.9" (not "4.2.x 4.2.9"). "Latest 10.3" is unchanged. Hover text says the same in full.
  - **Leading `v` dropped in display:** release and recorded versions are shown without a leading `v`/`V` (`v4.5.6` → `4.5.6`) in the Version column, tags and hover lists, so versions line up; stored values and comparisons are unchanged (`lib/format.ts shortVersion`).
  - **Rollup date matches its band:** a rollup row's Support ends date is the date of the installation that sets its band (the most-at-risk one, by the existing sort key), not the earliest date overall. When the band is Unknown the row shows "No date", so a date never sits beside a band it didn't produce. Computed in `domain/` (`summarize_risk`).
  - **Built in M14 (2026-12-26):** `RiskSummary.update_count` and `updates` (also on Service matrix instances, from their most-at-risk installations), once per installation ID; the frontend only formats the list. `earliest_support_end_date` keeps its name but now holds the band setter's date. Backend hover text drops a leading `v` too.

- **D-38 Tables fit to width (2026-12-26, user):** a narrow window clipped the Support ends and action columns silently (`overflow-x-clip`). Tables now shrink in a fixed order (DESIGN.md §4): information-only tags, then slot widths, then secondary badges to icon + hover, then optional columns, and only then a horizontal scrollbar. Hidden content stays reachable: the Version hover is a focusable tooltip whose text is also in the accessible name, and the table settings say which columns were "Hidden to fit"; re-ticking one keeps it. The `<Table>` component measures itself (`autoHide`, `onAutoHide`; `useTableSettings().fit`). Display only: no band, rule or order changes.

- **D-39 Automatic update check per release line (2026-12-26, user):** the catalog's Update check setting goes away. The app always finds both the newest stable release in the installed line and the newest stable release overall, and decides per installation which one counts as the update (Amber, D-7). Replaces D-7's comparison scope and D-31's grey tag; refines D-37's tag wording. The update target for a line that isn't maintained is refined by D-40. Support ends, Lifecycle, D-36 tiers and chart-owned components (D-34) are unchanged.
  - **Is the installed line maintained?** The first step with an answer wins:
    1. **Lifecycle evidence for the line** (fetched or manual): line still supported → only updates in the line count; support ended → the newest release overall counts (Support ends already shows it). This is how LTS lines are recognised wherever endoflife.date lists them.
    2. **The line's own history:** **two or more** stable releases in the line after the next line's first stable release → maintained (LTS without lifecycle evidence). A single backport doesn't qualify.
    3. **The product's pattern:** of the older lines that have a successor, **half or more** got a stable release after their successor's first stable release → lines are maintained in parallel, only updates in the line count. Fewer (a lone LTS line or one security backport) → the line is treated as not maintained and the newest release overall counts.
    4. **Too little dated history** (undated releases, GitHub releases feed, no older line with a successor) → only updates in the line count.
  - **No age or recency:** the rule counts how the project behaves, never how old a release is or how far behind the version is (D-7, CLAUDE.md rule 4). A maintained line going stale is left to D-36's Quiet line and Likely unsupported facts.
  - **Thresholds** (two releases, half of older lines) live in `domain/policy.py`; the decision in `domain/currency.py`, from stored release and lifecycle evidence, no new fetches. The decision and its reason travel in the snapshot; the hover names the step ("Lifecycle: 3.5 is supported, so only 3.5.x updates count"; "3 of 4 older lines got patches after their successor"; "Only 1 of 12 older lines got a patch after its successor, so 2.5.0 is the update").
  - **Version column:**
    - Maintained line: `4.2.7 → 4.2.9 (4.5.6)`; the arrow is the update in the line, the parentheses the newer line (grey, information only). On the newest of its line: `8.10 (10.3)`, no arrow, no update.
    - Not maintained: `3.17.0 → 3.18.0`, the arrow to the newest release overall, no parentheses.
    - Nothing newer: the version alone. Chart-owned components: `3.17.0 → 3.18.0 (3.19.0)`, the arrow is the chart's upgrade (D-34), the parentheses the newest upstream release.
    - The leading `v` stays dropped (D-37). Fit to width (D-38) step 1 drops the parentheses; their text stays in the hover.
  - **No manual override:** errors fall on the safe side (an update under-claimed, never invented) and the hover shows the reason. The `comparison_scope` column is dropped; the D-4 preview lists a stored non-default value as removed.
  - **Display fix:** an integrated-suite row with a single product shows its version without the product name.
  - **Built in M15 (2026-12-26):** `currency.line_decision` → `EvaluatedInstallation.line_maintained`, `update_step` (`LineDecisionStep`, incl. `newest_line` when no newer line exists) and `update_reason`; `newer_line_release` is the parentheses (also on `UpdateItem`, replacing its `newest_stable`). Step 1 uses the computed lifecycle status (incl. the K3s/RKE2 N−2 date and a recorded phase); Unknown falls through. The feed guard skips steps 2–3. Chart-owned components get no decision. `comparison_scope` is accepted on a draft only so the preview can list a non-default value as removed; never stored or returned. Two seed products (RHEL, OpenShift) had `latest-stable`; the migration drops it.

- **D-40 An ended or unmaintained line updates to the oldest line that still is (2026-12-26, user; refines D-39):** when the installed line is not maintained, the arrow is not the newest release overall but the newest stable release in the **oldest newer line** that still is supported or maintained. The newest release overall goes in the grey parentheses: `4.13.20 → 4.20.55 (5.0.3)`.
  - **Step 1 (support ended):** the oldest newer version line whose lifecycle evidence says it is supported on the assessment date (same rules as an installation: manual → provider → fallback, extended support only if purchased, K3s/RKE2 N−2 date). A line ending within 6 months still counts (it is the smallest upgrade that restores support; Support ends shows the rest once upgraded).
  - **Step 3 (pattern says not maintained):** the oldest newer line whose own history shows it maintained (2+ stable releases after its successor's first, as step 2).
  - The line needs a stable release newer than the recorded version. With none, the newest release overall is the update, as in D-39. The hover names the line: "Lifecycle: 4.13 support has ended; 4.20 is the oldest supported line, so 4.20.55 is the update".
  - Computed in `domain/currency.py line_decision` (`LineDecision.target_line`; `compare(within=…)`) with the supported lines from `domain/evaluate.py supported_lines`. Display unchanged: the arrow is `update_to`, the parentheses `newer_line_release`.

- **D-41 Home holds the attention lists, Overview holds the tables (2026-12-26, user; refines D-28, D-29, D-30):** Home and Overview showed the same three blocks (summary cards, Where to focus, Needs attention), so with few records the pages looked identical. Each block now lives in one place.
  - **Home** is the only page with **Where to focus** and **Needs attention**, across platforms and services. Filters: team (as today) and a new record kind (All / Platforms / Services), kept in Home's view state. Where to focus keeps "Show other rules" and gets paging at 10 (as D-28 had per tab). The findings stay in Needs attention only; focus suggestions keep citing their finding counts (D-29's one attention list).
  - **Overview** (Platforms, Services, Software tabs) is tables only: the summary cards stay as the tab's status filter (D-30, they narrow the rows only), then the toolbar, then the table. The Needs attention and Where to focus panels are removed from every tab.
  - **Way back:** above the table, one line gives the tab's counts and links to Home with the same team and kind: "1 finding, 1 focus suggestion on Home". The Software tab links with kind All, since its software sits on both platforms and services. Nothing is shown when both are 0. No per-row icons.
  - **Summary cards** stay on both pages (DESIGN.md §5 already allows Home and Overview). Home cards still open the Overview tab that holds their records.
  - **Backend:** `PlatformsView`, `ServicesView` and `SoftwareView` drop `needs_attention` and `where_to_focus` and carry `needs_attention_count` and `focus_count` instead (counted in `domain/report.py` with the same rules, so the numbers match Home). `GET /report/home` takes `kind` (`platform` | `service`) besides `team_id`, and pages Where to focus.
  - **Unchanged:** the rules, findings, ordering and wording of both lists; Service matrix, Completed work and detail pages.
  - **Built in M16 (2026-12-26):** `report.attention_lists(snap, team_id, kind)` builds Home's two lists and the Overview counts. `needs_attention_count` counts findings; `focus_count` counts suggestions, on Overview only `default_visible` ones (Home's default view). `focus.shown` applies "Show other rules" in the domain, so `GET /report/home` also takes `focus_all` and `focus_page` (10 records a page, past the end clamps to the last). On Home the kind narrows the whole page (cards, rollups, both lists), and the two section counts show findings and suggestions, so they read the same as the Overview line.

- **D-42 Helm charts belong to the software set (2026-12-27, user; refines D-24, D-27):** a chart installation was recorded per instance while the software it installs lived in the instance's software set, so a chart on one instance could own software that every instance sharing the set runs, and splitting or merging instances needed special chart handling.
  - **Model:** `ComponentProfile.chart_installations` replaces `ServiceInstance.chart_installations`. Chart, version, release, namespace and repository override are part of the set, like its software; every instance using the set runs them. Chart installation IDs stay unique across all services.
  - **Ownership:** an installation's `owner_chart_installation_id` must name a chart in the same set (replaces "a chart on an instance using the set").
  - **Differences:** an instance whose charts differ (another chart, version or namespace) gets its own set, the same as for software ("Runs different versions"). Splitting copies the set's charts with new IDs and remaps their software's owners; "Same software as" takes the target set's charts. No per-instance chart overrides.
  - **Shared edits:** changing a shared set's charts counts as changing the set: the D-24 "all instances / only this instance" choice applies, and "only this instance" forks the charts with new IDs too.
  - **Helm discovery and adoption** take the `profile_id` (was `instance_id`). Staleness, chart-driven updates (D-34) and evaluation are unchanged: each instance is evaluated with its set's charts.
  - **Built in M17 (2026-12-27):** migrations `4c74a30c1e72` and `ce38e405d4cc`; the dev seed was converted (two charts, no splits needed) and regenerated. The editor's field IDs are now unique per field, since the same label repeats across sets.
  - **Existing data:** each chart moves onto its instance's set. Where instances sharing a set had different charts, the set is split so every instance keeps exactly what it had. Run by `python -m tps.maintenance.charts_to_sets` between the two autogenerated migrations (add `chart_installations.profile_id`, then drop `instance_id`).

- **D-43 Environments come from a managed list; one per instance (2026-12-27, user):** the free-text Environments field let the same environment be spelled several ways (`prod`, `production`).
  - **One environment per instance:** `ServiceInstance.environment: str | None` replaces `environments: list[str]` (none = not set). Existing data keeps the first value; the conversion reports instances that had more.
  - **Managed list in Settings,** stored like the Jira Drivers list (setting `environments`, D-26 save flow with revision, audit and preview). Default: `production`, `staging`, `development`, `test`. Values are data, not code. Each value appears once, case-insensitive.
  - **Instances pick from the list:** the editor shows a dropdown (with "Not set"); a service save whose instance names a value not on the list is blocked (`unknown_environment`), naming the instance.
  - **Removing a value instances use is blocked,** listing them. Renaming one is done with Replace.
  - **Capitalisation-only rename (2026-12-27, M18 review):** Replace can't change `production` to `Production`, since the list can't hold both spellings. A list edit that only changes a used value's capitals (one old value, one new spelling) is a rename: the preview warns `environment_renamed` with the instances, and the save renames the value on them too (service revisions checked, 409 when stale; each service gets a new revision; one snapshot rebuild). Any other rename of a used value stays blocked.
  - **Saved values from before the list** only warn on a service save (`unlisted_environment`); a new or changed unlisted value blocks. Replace changes several records, so its preview is a warning to confirm.
  - **Built in M18 (2026-12-27):** migrations `80d89d5b82f0` and `163ecd38942e` with `python -m tps.maintenance.environments_to_one` between; the dev seed (all `production`) was converted and regenerated. A stored snapshot in an older format is rebuilt instead of failing to load.
  - **Replace with…:** Settings lists every value instances use with its instances, including values not on the list. "Replace with" moves all of them to a list value in one preview → save: each affected service gets a new revision and audit fields, a stale service revision returns 409, and the snapshot rebuilds once. "Add to list" keeps a value that isn't on it.

- **D-44 Components of custom charts, support without a vendor calendar, chart reads kept (2026-12-27, user; refines D-25, D-27, D-34, D-36, SPEC §3):** a custom chart (RRDP: the official nginx image, published to an internal Harbor that needs a login) can't be read by Discover (HTTP(S) repositories only, no login, no OCI), so its components could only be recorded as independent software or as a runtime dependency of the chart placed in the software list. Projects without a published support calendar (Alertmanager, kube-state-metrics, Prometheus Operator, prometheus-community charts) stay Unknown even when far behind. Nine points. O-7, O-8 and O-9 were decided the same day (user): upstream comparison, custom charts inferred, Confirm save.
  1. **Entered by hand is not Unknown.** The installed version and the product's evidence are separate: a component whose version is entered by hand gets full lifecycle and currency from its catalog product's sources (`endoflife:nginx`). Only a product with no sources stays Unknown and Gray; its version is still listed and counted, and the hover offers Find sources. The UI keeps the existing wording "entered by hand" (provenance `manual`), not "static".
  2. **Components of custom or unlisted charts are compared with upstream (resolves O-7; narrowed 2026-12-27, user).**
     - **Applies when** the chart is custom (below) or Artifact Hub doesn't list it (D-33 lookup by source, else repository URL and name). Its components are compared with their product's upstream releases as independent software is: D-39 line decision, D-40 update target, Amber on a confirmed update.
     - **Not when** Artifact Hub lists the chart: D-34 stays. The chart upgrade is the arrow and upstream is grey. A listed chart that declares no single image for a component, or whose chart evidence hasn't been refreshed yet, keeps Gray "no chart comparison" with the releases link. A third-party chart's components never switch to upstream because of a gap in its declaration.
     - **Version column:** the independent-software format (`1.27.3 → 1.29.4 (1.31.10)`, `8.10 (10.3)`, D-39/D-40), not the chart format. There is no chart arrow.
     - **Hover:** names the reason, "Compared with upstream nginx: RRDP is a custom chart, its versions aren't tracked" or "…: Artifact Hub doesn't list <chart>", then the deciding step as D-39.
     - The D-34 releases link goes for these components; the upstream comparison replaces it.
     - **Custom charts are inferred, not flagged (resolves O-8):** a Helm chart product with no release source is custom. The word appears only in hover text, on the chart row ("Custom chart: versions aren't tracked; its components compare with upstream") and in its components' hovers. It is never a badge (DESIGN: no badges without data), and there is no catalog checkbox, so it can't disagree with the sources.
  3. **Changing a chart's version prompts a check of versions entered by hand.** They still persist (SPEC §3.6); the save preview adds `chart_manual_components` naming each one: "RRDP 1.0.4: check the version of nginx (entered for 1.0.3)". It never changes a value. It is a warning that needs **Confirm save** (resolves O-9).
  4. **Add component on a chart installation, from the catalog only.**
     - The chart installation gets **Add component**: a software product from the catalog (never a Helm chart, never a product the chart already owns) and a version, saved as an installation in the set owned by the chart (`owner_chart_installation_id`), provenance `manual`. It is an explicit action, as SPEC §3.4 requires; nothing is linked automatically. A product not in the catalog is added from the Catalog page first (link from the picker), so the catalog never changes from here.
     - **Add software** and **Runtime dependency** no longer offer Helm chart products. A save that records a chart product as software or as a runtime dependency is blocked (`chart_as_software`: "Add RRDP under Helm charts"); one already stored only warns, so existing records still save.
     - Runtime dependencies keep their meaning (software a component needs to run, evaluated as its own installation, D-23); they are not a way to record chart contents.
  5. **Chart upload in Discover, and moving from typed to discovered versions.**
     - Discover can read an uploaded chart archive (`.tgz`, the output of `helm pull`) instead of downloading it: same reader, same 20 MB limit, same rules (no templates, no hooks, no cluster). The archive is parsed in memory and discarded. TPS stores no registry credentials; authenticated or OCI download stays out of scope (D-25).
     - When Discover finds a component the chart already owns with a version entered by hand, the row offers **Use discovered version**. Only that explicit choice replaces it; otherwise manual overrides persist as today.
  6. **Release line activity for the chart itself (D-36's "may get the same rule later").** A chart row with no lifecycle evidence gets Quiet line and Likely unsupported from its own release history (chart versions, major.minor lines as D-31): "82 line: no release in 9 months; newest 96.11.0". Same thresholds, guards, opt-out and Where to focus rule as D-36; never a band, finding or card.
  7. **Release line activity for chart-owned components.** D-36's chart-owned guard goes: a chart-owned component whose product has no lifecycle evidence gets the tiers from its product's release history. The chart upgrade stays the update arrow (D-34); the tiers are facts beside it.
  8. **Support policy "newest release line only".**
     - A catalog setting for software and chart products whose project supports only its latest release: "Supported: newest release line only", with a required link to the project's policy. It is lifecycle evidence entered by hand (like manual dates), not inferred from age (CLAUDE.md rule 4 holds).
     - Each line's support ends on the date of the first stable release of the next line; the newest line is supported. A line whose successor has no dated stable release stays Unknown. Provenance in the hover: "Newest line only (policy link): 0.31 support ended on 2026-05-02, when 0.32.0 was released".
     - Order: manual dates → newest-line policy → provider → fallback. Offered only without a lifecycle source and with a release source; the D-35 preview drops it otherwise. As lifecycle evidence it removes the D-36 tiers and feeds D-39 step 1 and D-40.
  9. **Chart reads are kept.**
     - What Discover reads from a chart archive (charts and subcharts, appVersions, default images and tags, subcharts disabled by default, the archive digest) is stored per repository + chart + version, from a download or an upload. Matching to catalog products runs again on every Discover; imported values and manifests are never stored.
     - A stored read is used instead of downloading. When the repository index is read and its digest for that version differs, the stored read is replaced. The dialog says where the result came from ("Read 2026-12-27 from …82.2.0.tgz, kept copy") and offers **Read again**. Refresh evidence never reads charts.
     - Adding a chart installation at a version already read offers its components in the Discover dialog; each is still ticked by hand.
  - **Built in M20 (2026-12-27, points 1–5, 9):**
    - Point 2: `chart_upgrade.compare` returns `basis="upstream"` for a custom chart (`is_custom`: no release source) and for a chart Artifact Hub doesn't list. "Doesn't list" means a non-`artifacthub:` release source that has stored release evidence but no chart read (refreshed, not found); before the first refresh it stays Gray "No chart comparison: refresh evidence…" with the releases link. Upstream components carry the reason in `currency_note` and the D-39 step in `update_reason`; no `releases_url`. A custom chart row's hover is `CUSTOM_CHART_NOTE`.
    - Points 3–4: preview codes `chart_as_software` (new: blocking, stored: warning, matched by owner + item ID + product), `chart_component_twice` (a chart owning one product twice; same new/stored split) and `chart_manual_components` (warning per component, computed on the proposal so a forked chart still warns). `helm.add_component` / `POST /helm/add-component` build the draft (ID from the product, provenance `manual`, `unverified`); `helm.component_options` is the picker rule (software, not owned).
    - Point 5: `AdoptSelection.use_discovered` replaces a version entered by hand; the dialog shows it as a tick in Status. Upload is `archive_base64` + `archive_name` on `POST /helm/discover` (20 MB). An uploaded archive whose Chart.yaml version differs from the installation is refused (422), so a kept read is never filed under the wrong version.
    - Point 9: table `chart_reads` (repo URL or "", chart name, version unique; digest, origin, source, read_at, created_by/updated_by, the chart-defaults tree). Discover reads the index first; the kept read is used when the index digest matches or is absent, when the index can't be read (with a note), or when the repository isn't HTTP(S). **Narrowed:** imported values need the archive itself (they merge with each chart's values.yaml), so Discover with values downloads again, and for an upload-only chart asks to upload with the values. `POST /helm/kept-read` tells the dialog to run Discover on the kept copy when it opens.
  - **Built in M19 (2026-12-27, points 6–8):** `SoftwareProduct.newest_line_only` + `newest_line_policy_url` (blocked without an http(s) link; the D-35 preview drops both with a lifecycle source or without a release source). `lifecycle.newest_line_evidence` derives one `LifecycleEvidence` per major.minor line (provider "Newest line only", `note` = the hover sentence, carried as `EvaluatedInstallation.lifecycle_note`); `lifecycle.match` and `supported_lines` order manual → policy → provider → fallback. The D-36 guards for `kind == "chart"` and chart-owned components are gone; a chart row's hover ends "Charts have no support dates: if the project supports only its newest line, set that in the catalog." Where to focus cites "<chart> chart 82.2.0" or "Prometheus 3.1.0 (from chart kube-prometheus-stack 82.2.0)". `old_lines_maintained` is now kept for charts. The product page names the policy (`SoftwareRow.newest_line_policy_url`).
  - **Done before M19 (2026-12-27):** the Discover dialog shows Discover first with where it downloads from ("Downloads 82.2.0 from …. Nothing to upload."), the archive read after a run, and the values and manifest files under "Add your deployed values (optional)". Wording and layout only.
- **D-45 The Service matrix is retired; Overview Services carries its Software counts (2026-12-27, user; refines M11, D-29, D-30):** after M24 grouped shared software sets and added search and Expand all to Overview, the two pages showed nearly the same thing: services, their instances, each instance's lifecycle, support-ends band and updates. The matrix's only unique fact was its Software column.
  - Overview Services gains a **Software** column: the support-ends bands of the software, each product once at its most-at-risk installation, for each instance row and for the service row (across its instances). The backend sends it with the page (`ServicesView.software_counts`, `domain/report.py software_counts`). It hides to fit after Team.
  - The Service matrix page, `GET /report/service-matrix` and its schemas are removed. `/matrix` redirects to `/overview/services`. Edit from an instance row opens the service editor on that instance (SPEC §1.3).
- **D-46 Home becomes the leadership view (2026-12-27, user; replaces D-41's Home, resolves O-6):** Home and Overview opened with the same four cards, and Home's lists repeated what the Overview tables show. Home is rebuilt for a CTO or operations director (mockup: https://claude.ai/artifact/7vMjDBzUrduRJ9utRNZpCa).
  - **Home, top to bottom:** a one-line summary in place of the four cards; Support ends (ended product versions by months past end, the next 12 months, versions with no date); Completed work by month (last 12 months, by work type, unplanned share per quarter); Status by service (top 5: software by support-ends band, EOL versions named, oldest end date, tickets); Platforms most at risk (top 5, the same facts per platform); Where to focus (first 5, link to the rest).
  - **Removed from Home:** the summary cards (Overview keeps them as its status filter), Needs attention (its ended versions are in Support ends and the two lists) and the record-kind filter. The team filter stays.
  - **Kept as they are:** Overview Services (it already ranks services by risk with the Software counts, D-45), the focus rules and findings in the domain, the rule that every number is computed by the backend and is a count or date (CLAUDE.md: no scores, effort or staffing).
  - Built in M25: `domain/home.py` (`GET /report/home`, team filter only; `kind` is ignored). The snapshot now keeps each deduplicated, attributed ticket (`ReportSnapshot.tickets`: resolved date, work type, the records it counts for) so Home can count by month; a snapshot stored before M25 fails validation and is rebuilt. Settled while building: a version is major.minor of the recorded version; installations are counted once per software set; the 12 months run to the assessment month and split into four three-month groups; Where to focus pages at 5 records and shows each suggestion's findings, as Needs attention left Home; Overview's way-back line counts Home's default suggestions for the team (all kinds).
- **D-47 Overview becomes the leadership page; Platforms, Services and Software become their own pages (2026-12-27, user; replaces the Overview tabs of D-29/D-41/D-45 and the page names of D-46):** after D-46 the Home page is a cross-cutting summary, which is what "Overview" means, while the Overview tabs are three full lists of different record types, each with its own cards, toolbar, columns and paging. Tabs suited switching views of one thing; these are three things.
  - **Report sidebar:** **Overview** (the D-46 leadership page, at `/`), **Platforms** (`/platforms`), **Services** (`/services`), **Software** (`/software`), **Completed work**. Manage is unchanged.
  - **List URLs match the detail pages:** `/platforms` lists, `/platforms/<id>` shows one (same for services; Software's detail stays `/products/<id>`).
  - **Each list page keeps what its tab had:** summary cards as its status filter, the toolbar (search, "+ Filter", Expand all / Collapse all, table settings), the table, its paging, and one muted line "N focus suggestions on Overview" linking to Overview with the same team.
  - **View state:** the **team filter is shared** across Platforms, Services and Software (choosing a team on one shows it on the others); status, search, paging, sort and open rows belong to each page. Overview and Completed work keep their own team filter, as today.
  - **No redirects:** the app hasn't been shared, so `/overview/*` and the D-45 `/matrix` redirect are removed rather than redirected.
  - **Unchanged:** every endpoint and number (`/report/overview/*` and `/report/home` keep their paths and shapes), the D-46 panels, D-45's Software column.
  - Built in M26: `pages/OverviewPage.tsx` (was HomePage), `PlatformsPage`, `ServicesPage`, `SoftwarePage`, with the shared pieces in `components/report/listPage.tsx` and `listState.ts`. Settled while building: the shared team is a `SharedViewState` in `usePreservedViewState` (stored once under `tps:view:lists`; changing it drops the other list pages' stored page, so none opens on a page of another team); Overview's summary-line and "Top 5 of 8, all on Platforms" links clear the list page's search and page (and, for Top 5, its status) so it holds what Overview counted; a record's page keeps its list's sidebar item current (a product's page: Software) and its back link names the list ("Platforms"); "View in report" still opens the record's page, which now sits under its list; the browser tab names the page ("Overview | TPS", from `PageHeader`); ⌘K lists records and create actions only, so it had no page name to change.
- **D-48 Missing data page and an Overview headline (2026-12-27, user):** one team runs all of operations, so the report needs no by-team comparison; what limits it now is missing data (4 of 20 installations have no support dates in the dev data), and Overview's most important fact (critical records with lifecycle risk) is in its last panel.
  - **Missing data (Manage):** installations with no support dates, records with criticality (or, for High/Critical, other dimensions) Not assessed, and records with no Jira component, each linking to its fix. Unknown then reads as missing data, not risk.
  - **Overview headline:** one line above the summary line counting records with a default Where to focus suggestion, linking to Where to focus. The panels and their order (D-46) stay.
  - **Not now:** a by-team comparison (one team), trend across assessments (would need kept snapshots), export (D-6). Shorter tooltips and fewer status words went to D-49.
  - Built in M27: `domain/gaps.py` and `GET /report/missing-data` (`q` only, no team filter: one team), `pages/MissingDataPage.tsx`; `domain/home.py headline` as `HomeView.headline`. Settled while building: "no support dates" means no support end date, as Overview's summary line counts it, so the page's installations equal that line's M − N (an Unknown band alone would not: a stale chart context can keep a date); the fix is Find sources when the product names no source, else its Sources tab; the criticality section lists the other dimensions also Not assessed, and the High/Critical section names the dimensions the Assessment incomplete rule names (`focus.not_assessed`); a blank Jira component counts as none; the headline counts records (not suggestions) with a default suggestion, ignores "Show other rules", says "critical" because both default rules fire only for High+ records, and when the records' rules differ reads "6 critical records need attention, 5 with lifecycle risk"; its link is a same-page `#where-to-focus` anchor.
- **D-49 Short tooltips, a help page, upgrade links, Quiet line on record pages (2026-12-27, user; refines the "no legend" rule of D-30):** SREs need the exact upgrade and where to read about it, and the tooltips have grown into paragraphs.
  - **Tooltips** are at most two sentences and link to a **help page** ("How to read the report", `/help`) for the rest. This is the one exception to "explanations go in column tooltips, never a legend": the help page is reached from the tooltips and never replaces them, and no report page carries a legend of statuses.
  - **Release notes link:** the update target links to its release when the evidence has a page per release, else to the releases page. The backend sends the link (`update_to_url`); the frontend never builds URLs from versions.
  - **Copy button** for the target version on record pages and expanded installation rows; list rows get no new controls.
  - **Quiet line** (D-36, information only, no rule acts on it) shows on record pages only. Likely unsupported, Extended and Maintenance stay where they are: they rank rows (D-20) or trigger Where to focus (D-28), so hiding them would hide why a row is placed or flagged.
  - Built in M28: `components/report/tooltips.ts` entries are `{ text, help? }` (`TipBody` renders the link), `pages/HelpPage.tsx` at `/help`, `domain/currency.py release_page` as `EvaluatedInstallation.update_to_url`, `VersionCell copy`, `LifecycleBadge showQuiet`. Settled while building: the link is the stored `source_url` of the release with the target's version (the same tag first, else the same version written differently), skipping Helm repository indexes and K3s/RKE2 channel feeds, so a K3s target links to the repository's GitHub release of that tag; a chart-owned component's target links to its own release of that version. Release-monitoring.org and Artifact Hub store their project or package page, which is the "releases page". RGS has no releases. `update_to_url` is required in the snapshot schema so an older stored snapshot fails validation and is rebuilt. The copy button copies the target as shown (no leading v, Java build metadata left out, K3s/RKE2 revisions kept). The hover link reads "Open the 4.2.9 release page" because some links are a releases page, not notes. Keyboard users reach the help page from the sidebar footer: a link inside a tooltip popup can't be tabbed to.

- **D-50 OBOM, a terms section, Jira setup and export guidance (2026-12-27, user):** SREs and managers need the words the site uses explained, and Jira has to be set up and exported the way TPS reads it, without TPS ever connecting to Jira (O-1).
  - **OBOM** (operational bill of materials; spelled OBOM, as CycloneDX writes it): for a service, its instances, the platform each runs on, the host platform's own software (OS layer, K3s and the rest) and the instance's software, with versions. The analogue of an SBOM, which lists the modules inside one application. The service page's software section is titled "Operational bill of materials (OBOM)". Host software is listed for completeness only: risk is never inherited in either direction (the platform rule in domain-invariants and D-28), so host rows never count in the service's rollups, Status by service, Where to focus, findings or Missing data. The backend sends the host rows with the service view; the frontend never joins them.
  - **Terms and abbreviations** is a section of the help page (D-49), not a new page: abbreviations (EOL, OBOM, SBOM, OS, VM, K3s, RKE2, RGS, OCI, CSV, JQL, N−2) and terms (platform, service, instance, software set, chart installation, version provenance, stale chart context, maintained line, findings, participation and the rest), each with its own anchor (`/help#term-eol`) so labels and tooltips can link to it. Wording is written for users from GLOSSARY.md; a test checks every term exists in GLOSSARY. An abbreviation in a label or header is an `<abbr>` with its full name.
  - **Jira projects:** a Settings list of project keys (two today: planned work and interruptible work), edited through preview → save with a revision check, with optional custom field IDs (`cf[NNNNN]`) where a field name is ambiguous. Work type still comes only from the Operations Portfolio Work Type field: the project a ticket sits in never sets or changes it.
  - **Jira import page, in task order:** (1) **Jira setup:** what Jira must have, built from TPS data: one component per platform and service with its exact `jira_component` (records with none link to Missing data), the three fields with their exact names, types and values (work types; drivers from Settings; Implementors), and that each component and field context must cover every project, because Jira components are per project. Per component and driver value, the projects it was last seen in on an imported ticket (from the issue key's prefix), which is evidence of use, not of existence. Then **setup check queries** that make Jira name what is missing: a query listing every component, and one per select field listing its values; Jira rejects a value that exists in no project and the error names it. A clean run means each name exists in at least one project; a gap in one project shows only as "not seen in" that project. (2) **Before you export:** the data-quality queries (no work type, no component, no participant) and one built from the inventory: Done tickets whose components match no platform or service. (3) **Export:** the completed-work query once per calendar quarter of the 12 months Overview counts (each under Data Center's default 1,000-row limit), the columns, and the export steps. (4) **Upload.** Every query is built by the backend (project keys, field names or IDs, component names, quarter dates from the assessment date) and has a copy button; the frontend never builds JQL or dates.
  - **Several CSV files in one upload**, one combined preview (file errors and warnings named per file), then one import. Re-importing stays safe: tickets are upserted by key (D-26).
  - **Not now:** an OBOM export (O-7), a live check against Jira (O-1).
  - **Built in M29 (2026-12-27):** `domain/jira_queries.py` (quoting, `field_ref`, `export_periods` from `home.window` split at calendar quarters, setup / quality / export queries, `guide`, `projects_preview`), `GET /jira/guide`, `GET|POST /jira/projects{,/preview,/save}` (setting `jira_projects`, no migration), `JiraUploadBatch` (`POST /jira/imports{,/preview}` take `files`, at most 12) with `JiraImportReport.files` (a stored one-file report still validates), `ServiceDetail.hosts` (`ObomHost`), `components/report/terms.ts` and `Abbr`. Settled while building: every JQL value is quoted, project keys too; a `cf` ID that doesn't parse never reaches a query (the name is written) and blocks the save; `customfield_N` and a bare number normalise to `cf[N]`; the data-quality queries cover the same window as the exports instead of `-90d`; the last export period ends on the first day of the month after the assessment date; a file with a file error blocks the whole import; removing a project with stored tickets is an info note, since tickets aren't filtered by project.
  - **Assumed, pending the user's check in Jira DC:** whether Jira's error names every missing value or only the first was not checked (no Jira access in M29). The page's wording holds either way: "Jira rejects a value that exists in no project and names it in the error: fix it in Jira, then run the query again until it runs without an error." If Jira names every value, the "run it again" part is merely redundant.

- **O-1 Jira:** Data Center; no automated access. Users export CSV via the JQL in `docs/JIRA.md` and upload it; TPS upserts by issue key. Instance attribution = service component + host platform component.
- **O-2 Refresh:** evidence refreshes only when the user clicks a button.
- **O-3 Hosting:** likely Kubernetes (not final). Keep the app stateless and configure it by env vars.

- **O-5 Jira Drivers:** keep the Jira multi-select field. The starting values are Lifecycle/EOL, Security, Incident, Upgrade, Automation, Documentation, Request, Compliance/Audit, Observability, Tech debt, and Performance/Scaling. Values are data, not code: TPS keeps an editable list, and import warns about values it doesn't recognize instead of rejecting them.

- **D-51 Where to focus as a compact table (2026-12-28, user; display only, refines D-28's UI and D-46's placement):** with 9 records and 11 suggestions the panel repeated one rule name and "Business criticality: High" on every record, wrote each finding as a wrapping sentence, hid half the records behind paging at 5, and counted suggestions while the headline counts records.
  - **Grouped by best rule:** each record sits under its first rule in rule order; the rule name is a group heading with its record count ("Critical with lifecycle risk, 9 records"), never repeated per row. A record's other rules show as small tags on its row ("Release line likely unsupported"); with "Show other rules" off, only default-visible rules make tags.
  - **One row per record:** Record (name link and kind), Criticality, Software (one short chip per finding: product and version, "CentOS 7.9", the band shape for its finding), Oldest (the earliest support end among the findings with months past or until it, "Jun 2024, 30 mo", as the Support ends panel writes months), then the other-rule tags. A chip's hover holds the finding's full sentence (D-46 wording, instance names included) and the facts of its rule; facts that only repeat a column (criticality) are not written again. A rule with no findings (Assessment incomplete, Heavy Jira activity) puts its facts in the row as short text in the Software slot.
  - **Counts are records:** the panel heading reads "9 records", matching the headline (D-48); the suggestion count goes.
  - **Paging at 10 records**, so today's data needs no paging.
  - **The backend computes it:** grouping, the row's oldest date and months, chip labels and their order (most severe finding first, then earliest end) come from `domain/home.py` / `domain/focus.py`; the frontend renders them. Rules, thresholds, ranking and "Show other rules" are unchanged.
  - **Not now:** grouping by the software to upgrade ("CentOS 7.9 on 5 High platforms") and merging with the Support ends panel; both change what the domain ranks, so they wait until this layout has been used.

- **D-52 Warn when an ID names another product (2026-12-28, user):** an editor bug saved 6 installations and 1 runtime dependency as `alertmanager` on other products and an OS layer as `rhel` on CentOS (fixed in the "installation IDs follow their product" bugfix). The editor now renames a default ID when the product changes, but a hand-typed ID (Advanced, Show installation IDs) can still name another product, and Duplicate copies whatever IDs a record has.
  - **The rule (`domain/changes.py`):** an installation ID or runtime dependency ID that is another catalog product's ID, or that product's free-ID form (`docker`, `docker-2`), while the item's own product differs, gives a warning `id_names_other_product`: "ID alertmanager is used for Docker". `postgresql-2` on PostgreSQL and custom IDs such as `pg-main` never warn.
  - **A warning, never blocking:** it needs Confirm save like other D-4 warnings, and lists every such item in the proposal, stored ones included, so an old mismatch surfaces at the next edit of its record. Every create, edit and Duplicate preview runs it, because they share the preview.
  - **Not now:** renaming IDs automatically, and a Missing data group for mismatched IDs.

## Open

- **O-6 Summary cards on Home and Overview:** resolved by D-46 (2026-12-27): the cards leave Home; Overview keeps them.
- **O-7 OBOM export:** a per-service OBOM file in CycloneDX (which has an OBOM type since 1.5). D-6 rules out export in v1; revisit after v1.
- **O-8 Roadmap by quarter with yearly goals (2026-12-28, user; optional, deferred):** a Report page placing work in calendar quarters, paired with yearly goals. Deferred until TPS has been used with real data (Missing data mostly cleared) and the M27–M29 review checklists are closed; it may never be built. Planned as the optional milestone "Roadmap (O-8)" in PLAN.md. Nothing may depend on it until it is resolved.
  - **Chosen so far:**
    - **Timeline = plans + deadlines:** the user creates roadmap items (from a Where to focus suggestion or a record) with a target quarter; support-end dates sit in their quarters as fixed deadlines; an item planned after its record's support end is flagged, and a deadline with no item shows "No plan".
    - **Goals = statement + linked items:** a short goal per year; items link to a goal; progress as counts only ("4 of 9 items done; 3 records still have the finding").
    - **Done = marked + checked:** the user marks an item done; TPS shows whether the linked finding is actually gone.
    - Placement, flags, counts and the finding check live in `domain/`; edits go through preview → save with a revision check; no effort, capacity or per-quarter load warnings (D-14).
  - **Still open:** (1) one record per item or several; (2) items with no quarter (a backlog); (3) an item not done when its quarter ends: shown overdue in place, or moved to the current quarter with a "was Q1" note; (4) which quarters show (past quarters, or only this year and next); (5) whether a deadlines-only quarter view (no items or goals, existing data) should ship first and be used before deciding on items and goals.
  - **Not now:** links to Jira epics or tickets.
