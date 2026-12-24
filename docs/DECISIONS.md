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
  - Optional env: `GITHUB_TOKEN`, `GITLAB_URL` (default gitlab.com), `GITLAB_TOKEN`.

- **O-1 Jira:** Data Center; no automated access. Users export CSV via the JQL in `docs/JIRA.md` and upload it; TPS upserts by issue key. Instance attribution = service component + host platform component.
- **O-2 Refresh:** evidence refreshes only when the user clicks a button.
- **O-3 Hosting:** likely Kubernetes (not final). Keep the app stateless and configure it by env vars.

- **O-5 Jira Drivers:** keep the Jira multi-select field. The starting values are Lifecycle/EOL, Security, Incident, Upgrade, Automation, Documentation, Request, Compliance/Audit, Observability, Tech debt, and Performance/Scaling. Values are data, not code: TPS keeps an editable list, and import warns about values it doesn't recognize instead of rejecting them.

## Open

- None.
