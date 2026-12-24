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
  - Preview the diff and impact warnings, then save. No server-side drafts.
  - Each aggregate has an integer `revision`. Saving with a stale revision returns `409`, and the UI says "This record changed — reload".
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

- **O-1 Jira:** Data Center; no automated access. Users export CSV via the JQL in `docs/JIRA.md` and upload it; TPS upserts by issue key. Instance attribution = service component + host platform component.
- **O-2 Refresh:** evidence refreshes only when the user clicks a button.
- **O-3 Hosting:** likely Kubernetes (not final). Keep the app stateless and configure it by env vars.

- **O-5 Jira Drivers:** keep the Jira multi-select field. The starting values are Lifecycle/EOL, Security, Incident, Upgrade, Automation, Documentation, Request, Compliance/Audit, Observability, Tech debt, and Performance/Scaling. Values are data, not code: TPS keeps an editable list, and import warns about values it doesn't recognize instead of rejecting them.

## Open

- None.
