# TPS Functional Spec

TPS replaces the legacy Operations Portfolio app. This spec is built from the user's stated requirements and from verified legacy behavior. Lines tagged *(legacy)* are carried over from the old app rather than newly requested, so confirm them before relying on them. Unresolved items live in `DECISIONS.md`; terms are defined in `GLOSSARY.md`.

## 1. Purpose
- Assess risk across platforms, services, and software.
- Surface operational strain and the items that required a lot of support.
- Show who has participated in supporting each service or platform, and how many people. Participation is never presented as proficiency, labor, or capacity.
- Users: the operations manager and director edit; the CTO reviews (D-1).

## 2. Inventory editing
1. Add or edit a platform or service: select its software products, record each installation's version and assessments, then save. Save shows a review only when there are warnings or blocking issues (D-4).
2. **Multi-instance services:** pick the instance before editing its software. Each instance's versions are edited independently (e.g. SEA on PostgreSQL 10.4, IAD on 15.2). A product definition never holds a version shared across instances.
3. When "Edit service" is opened from an instance row (the Services page), the instance being viewed is already selected.
4. **Duplicate** a platform, service, or instance:
   - Highlight names and IDs that need review.
   - Let the user choose a shared or separate Jira component.
   - Do not copy assessment notes.
5. **IDs:**
   - New IDs are generated from names, with a platform-category suffix (e.g. `irrd-sea-vm`, `irrd-iad-cluster`, `irrd-iad-instance`).
   - The user can override an ID before the first save; after that it is locked.
   - Changing an ID never renames the Jira component.
   - **An ID that names another product (D-52):** an installation or runtime dependency ID that is another catalog product's ID or its free-ID form (`docker`, `docker-2`) while its own product differs warns `id_names_other_product` ("ID alertmanager is used for Docker, but it names Alertmanager"), with the item's path (`installations[alertmanager].installation_id`). A warning only, needing Confirm save; every create, edit and Duplicate preview runs it, stored entries included. `postgresql-2` on PostgreSQL and custom IDs such as `pg-main` never warn.
6. **Removal:**
   - Lives under *More actions*, next to *Review changes*.
   - Shows a preview and asks for confirmation.
   - On success: clear the preview, return to the inventory, and remove the record from the report.
   - *(legacy)* A platform still referenced by a service cannot be removed.
   - *(legacy)* Removal keeps historical Jira metrics and catalog products.
7. **Environments (D-43):**
   - Each instance has one environment (or none), picked from a list managed in Settings; free text is not accepted.
   - Removing a list value that instances use is blocked. Replace with… moves every instance using a value (including values not on the list) to a list value in one preview → save.
   - Changing only the capitals of a used value (`production` → `Production`) renames it on its instances in the same list save, after a warning to confirm.
8. **Jira projects (D-50):** Settings lists the Jira project keys the Jira page's queries search (two today: planned and interruptible work), each with an optional label, and optional custom field IDs (`cf[NNNNN]`; `customfield_N` or a bare number are normalised) for Work Type, Drivers and Implementors. Preview → save with a revision check (409); a bad key or ID blocks, removing a project with stored tickets is noted (they stay stored and counted). The project never sets a ticket's work type.
9. **Teams:**
   - Shared teams can be added or removed.
   - The accountable team is picked from a dropdown, not typed as free text.
   - Removing a team leaves its assignments as `unassigned`.
10. **Shared catalog edits** (e.g. renaming nginx → Nginx) appear everywhere the product is used.
    - **Customer-facing (D-53):** a service field, Yes / No / Not assessed (default Not assessed, never assumed No), on the service editor's Details tab (preview → save with a revision check); a duplicated service keeps it. It feeds only Summary's Customer-facing exposure and Missing data; it changes no band, status or rule.
    - **Orchestration (D-53):** a software product (not a Helm chart) can be marked Orchestration on the product editor's Details tab (preview → save with a revision check), for software that runs containers on a platform (OpenShift, Docker, K3s). It only groups platforms in the Support roadmap; it changes no band, status or rule.
11. **K3s/RKE2 versions:** the editor flags a version missing `+k3sN`/`+rke2rN` as advisory only; it does not block saving.

## 3. Helm
1. Components are configured **inside** each chart installation. A chart installation belongs to a software set, like the software it installs: every instance using the set runs it (D-42).
2. Versions are discovered from the **exact installed chart**: the archive plus its packaged subcharts.
3. Helm values or manifests can optionally be imported as evidence, and versions can be overridden manually.
4. Nothing is linked automatically. Discovered candidates are shown for explicit selection. Linking an existing independent installation is a separate action that targets one specific installation.
5. Provenance is tracked: chart-default, helm-values, helm-manifest, or manual. Imported configuration does not prove what is actually running.
6. When the chart context changes, earlier derived evidence becomes stale. Ambiguous discoveries remain Unknown. Manual overrides persist.
7. Components that match no catalog product are listed as **Not in catalog** with a suggested product (name, source, Artifact Hub declaration, default tick, name check). **Add N to catalog** creates the confirmed ones through preview → save; Discover then re-matches. The catalog never changes on its own (D-32).
8. Out of scope: executing templates or hooks, deploying, and live cluster verification.
9. **Components entered by hand (D-44):** a chart installation offers **Add component**: a software product from the catalog (never a Helm chart, never one the chart already owns) with a version, owned by the chart, provenance `manual`. A product not in the catalog is added on the Catalog page first. Helm chart products are never recorded as software or as a runtime dependency: a new one blocks the save (`chart_as_software`), a stored one warns.
10. **Chart version changes (D-44):** changing a chart's version lists each component whose version was entered by hand (`chart_manual_components`, "check the version of nginx (entered for 1.0.3)"); a warning that needs Confirm save. Values are never changed.
11. **Chart upload (D-44):** Discover reads an uploaded chart archive (`.tgz` from `helm pull`) as it reads a downloaded one (same reader, 20 MB limit), for charts it can't download (login, OCI). The archive is discarded after parsing; TPS stores no registry credentials. A component the chart owns with a version entered by hand offers **Use discovered version**; only that choice replaces it.
12. **Kept chart reads (D-44):** what Discover reads from a chart (charts, subcharts, appVersions, default images and tags, the archive digest) is kept per repository + chart + version, from a download or an upload, and used instead of downloading again. A different digest in the repository index replaces it; **Read again** bypasses it; the dialog says where the result came from. Imported values need the archive, so Discover with values downloads it again (or asks to upload it with them). Matching to the catalog runs on every Discover. Imported values and manifests are never kept. Refresh evidence never reads charts.
13. **Release line activity for charts (D-44):** a chart row with no lifecycle evidence gets Quiet line and Likely unsupported from its own chart versions (major.minor lines), and a chart-owned component whose product has no lifecycle evidence gets them from its product's releases. The chart upgrade stays the component's update arrow (D-34); the tiers are facts beside it. Where to focus cites the chart, or the component with its chart.

## 4. Report views
- **Report pages (D-47, D-53):** the sidebar lists **Summary** (`/`), **Priorities** (`/priorities`) and **Completed work** (`/work`), then a rule, then **Platforms** (`/platforms`), **Services** (`/services`) and **Software** (`/software`). A record's page sits under its list (`/platforms/<id>`, `/services/<id>`; a product's stays `/products/<id>`), and its back link returns to that list's view. Summary, Priorities and Completed work each keep their own team filter.
- **Summary** (D-46, D-53, D-55) is the leadership view: how exposed we are, and when it gets worse. Team filter only. Roadmap at a glance comes first: no headline and no summary line (D-55; Where to focus is reached from Priorities, By team and the list pages; Missing data from the sidebar and Priorities' data gaps line). Counts and dates only, every one computed in `domain/home.py`:
  - **Risk by criticality (D-53):** records (platforms and services) counted by business criticality (Critical, High, Moderate, Low, Not assessed) and their own support-ends band (EOL, Ends soon, Supported, Unknown). Each non-zero count links to the list page holding its records (Platforms when any platform is among them, else Services) filtered to the band, the criticality and the team. When any record is Not assessed: "Not assessed records are left out of Where to focus", linking to Missing data.
  - **Roadmap at a glance (D-53, M32):** six tiles from `domain/support_roadmap.py glance`: records (platforms and services, each once however many roadmap rows hold them) with software past its support end, then records with a support end in each of the Support roadmap's four quarters, then later ("2028+"). Each tile gives the record count (platforms and services in its accessible name) and the versions behind it. Past end links to Where to focus on Priorities for the same team (`prioritiesHref`, `#where-to-focus`, D-56); the quarter and later tiles to the Support roadmap (`#support-roadmap`). The tiles count the same installations as the roadmap's rows (a service's own software, a platform's own software).
  - **Unplanned work (D-53, M34),** beside Roadmap at a glance (`domain/home.py unplanned`): the unplanned share (count of tickets with work type Unplanned, of all tickets, and %) of the latest three-month group of Completed work by month (the assessment month and the two before), with the group before it; each ticket once however many of the team's records it is attributed to. It links to Completed work for the same team (search cleared, work type All). No tickets in either group: one muted line with Import from Jira.
  - **By team (D-53, M34; amends D-48),** below (`domain/home.py by_team`): one row per team with records, Unassigned included and last, the others most EOL records first, then most Ends soon, then name: records (platforms and services), records whose own support-ends band is EOL, and Ends soon, and the team's unplanned share of the latest three-month group. A ticket counts once for each team it is attributed to (records of two teams: once for each), so rows can add up to more than Unplanned work; the tooltip says so. Each team opens Priorities for that team; Unassigned names its records (the first 5, then "and N more"), each linking to its Details tab. The team filter narrows it to that team. Counts only, never effort, capacity or staffing (D-14).
  - **Customer-facing exposure (D-53, M35),** beside Risk by criticality (`domain/home.py customer_facing`): one row per service marked Customer-facing Yes (the team's when filtered), by business criticality (Critical first, Not assessed last), then by the service's own status (`sort_key`). Service (name link and criticality); **Own software**: the service's own support-ends band and the number of its products in that band (each product once at its most-at-risk installation); **Host platforms**: hosts (each hosting platform once, whatever its team) whose own band is EOL, of all hosts ("2 of 2 EOL"). The two are never combined: host software never counts against the service, and a service's software never makes its host EOL (domain-invariants, D-50). Hovers name the versions with their support ends (own software by band; each host's software past end). With no service marked: "No service is marked customer-facing", how many are Not assessed, and a link to Services. Status by service (M31–M34) is gone; Support ends and Platforms most at risk were removed in M32 (D-53).
  - Summary has no summary cards, no Needs attention list, no record-kind filter, no Where to focus and no Completed work chart.
- **Priorities** (D-53): what to fix first, and how. Team filter only; every value from `GET /report/priorities` (`domain/priorities.py`):
  - **Data gaps line:** Missing data's counts for the team (`domain/gaps.py gap_counts`: product versions with no support end date, records with criticality Not assessed, High/Critical records with other dimensions Not assessed, records with no Jira component) and their total, one line linking to Missing data; hidden at 0.
  - **Where to focus (D-51, D-53):** a compact table of the records that match a rule, every rule always on view (D-58: no "Show other rules"; the rules in order: Critical with lifecycle risk; Support unknown, release line likely unsupported (High+ only); Critical with a single point of failure or thin observability; Other upgrade work; D-59: no Jira rule and no Jira facts, so a record with only Jira work is not listed), "N records, most critical first" in the heading (the same count as the list pages' line). The first 5 records, then "Show all N" lists every record, 10 a page ("Show the first 5" goes back). Each record sits under its first rule in rule order, a group heading with its record count (every page). A row: Record (link and kind), Criticality, Why (the first rule's findings counted by kind, most severe first: "2 past end", "1 EOL", "1 ends soon", "1 Extended", each with its band shape, its hover the findings with versions and instance names, each with its upgrade target since D-54: "…, upgrade to 15.20", "…, chart 96.10.0 brings 3.18.0" or "…, no newer release known"; a rule with no findings shows its facts as short text; then the record's other rules on view as small tags whose hover gives their facts), Oldest (the earliest support end among the findings with the full months past or until it, "Jun 2024, 29 mo"). Criticality is never repeated in a hover. Grouping, counts, their order, the oldest end, months, tags and the first-5 cut come from `domain/focus.py` / `domain/priorities.py`. **Kind (D-54):** a choice in the heading (All, Platforms, Services; All by default) narrows the rows without changing their order; the backend applies it (`focus_kind` = `all` / `platform` / `service`, echoed) before counting and paging, so the records count, "Show all N" and the pages describe the narrowed set. It is kept in the page's view state and the URL, reset by links from Summary and the list pages, and never narrows the data gaps line, the roadmap or Upgrades due. **Folded rows (D-57, M37):** platforms (never services) with the same first rule on view, business criticality, versions behind the Why counts (the chips' product and major.minor line, each with its finding kind; for a rule with no findings, the same facts) and other rules as tags share one row (`domain/focus.py rows`, after Kind), placed where its first member was, titled by the versions they share (`FocusRow.fold_label`: the chips' labels, "CentOS 7.9, Docker 26.1"; their names for a rule with no findings) over "3 platforms" naming them in a hover, never by one platform's name; each platform's link is in its child row. `FocusRow.members` lists each platform (ID, name, its own oldest end; empty for one record); the row's Oldest is the earliest among them, and each Why hover names every distinct version sentence once. Headings and group counts stay records; the first 5 and the pages of 10 count rows (`focus_page.total`, `PrioritiesView.focus_row_count`), so a fold never splits across pages. The footer gives both when they differ ("Showing 5 of 6 rows (9 of 12 records)"), otherwise "Showing the 5 most critical of 12 records"; the button "Show all 12" counts records.
  - **Support roadmap (D-53, M32; future only since D-54, M36),** between the data gaps line and Where to focus (`domain/support_roadmap.py`, `PrioritiesView.roadmap`). What ends next, and when; software past its end is in Where to focus. Dates and counts only:
    - **Quarters:** the four calendar quarters after the assessment date's quarter ("Q1 2027" … "Q4 2027" on 2026-12-28), then later ("2028+"; "Q3 2028+" when the cut is mid-year). An end on or after the assessment date but still in its own quarter falls in the first column. A quarter or later holds Ends soon and Supported ends; EOL (past end) is not on the roadmap; Unknown has no date.
    - **Rows:** each service (team filter), in the report's risk order, from its own installations only (never its hosts'); then the platforms grouped by their OS layer product, then by each orchestration product they run (the catalog's **Orchestration** flag; an orchestration product recorded as the OS layer groups as orchestration only), each group by its earliest end then name, then **Other platforms** (neither). A platform can sit in several rows; a platform row counts the platforms' own software only, never the services they host. A row with no support end ahead (all its dated software past end, or none dated) is left out; the group headings count the services with a row and the platforms in any row. No row at all: one muted line.
    - **A row:** label (service: its criticality; platform row: OS, Orchestration or neither, with the platform count), then the versions with no date (service) or platforms with any (platform row) in the same muted line; per quarter and later, the versions (major.minor, else as recorded) whose support ends in it, with the earliest end date and the platforms (or the service's instances) running each. A service row links to the service; an OS or orchestration row to Platforms filtered to that product (the Software filter) and the team; Other platforms has no link.
  - **Upgrade work in Where to focus (D-56; replaces the Upgrades due panel of D-53/M33 and D-54/M36):** the rule **Other upgrade work** (last in rule order) fires for a record below High (Moderate, Low, Not assessed) whose own software has upgrade work: a finding Support ended, EOL or Support ends within 6 months (not Extended), or a Likely unsupported line (D-36). Its findings are the Why counts and chips; a line alone gives the line as its facts. High or Critical records with the same findings stay under Critical with lifecycle risk (or Support unknown, release line likely unsupported), so every record with upgrade work is in Where to focus once. Within the group: past end or EOL first, then ends soon, then a Likely unsupported line only; then the earliest support end; then Moderate, Low, Not assessed; then the report order. Under the table, "Every record with upgrade work: 9 platforms, 2 services" links to Platforms and Services with their Upgrades due filter for the team (`PrioritiesView.upgrade_platform_count` / `upgrade_service_count`, records with an installation in the three bands whatever their rule; hidden at 0). Each Why hover names the upgrade target. A newer release alone is not upgrade work (the Version column and the Updates card show it).
- **Completed work** (D-53) opens with **Completed work by month** for the team: the 12 calendar months up to the assessment date, tickets by work type, each ticket once however many records it is attributed to (no matching component or no resolved date: left out); the unplanned share of each three-month group (count and %) (`domain/work_months.py`, `CompletedWorkView.by_month`). The search and work type narrow the table below, never the chart. When nothing is imported, the page's empty state stands alone.
- **Platforms, Services and Software** are list pages (D-47), each tables only: summary cards (the status filter), toolbar (search, "+ Filter", Expand all / Collapse all, table settings), table, with its own pagination. No tab bar.
  - The **team filter is shared** by the three: choosing a team on one shows it on the others and sends them back to their first page. Status, search, page, sort and open rows belong to each page; so does Criticality on Platforms and Services (D-53, opened from Risk by criticality; a removable chip), and so does **Upgrades due** on each (a removable chip "Upgrades due" and a filter-menu group): on Software (D-53) per version, backend `upgrades=true`: each product keeps only its installations in an Upgrades due band (the three above and **Other confirmed updates**, version currency Update available, D-39), its most-at-risk installation and Installs taken from those, and a product with none leaves the list; on Platforms and Services (D-54, opened from Where to focus's "Every record with upgrade work" line) per record, backend `upgrades=true`: records whose own installations include one in the three record bands, the view echoing `upgrades`; the summary cards still count every record or product; and so does **Software** on Platforms and Services (D-53, opened from the Support roadmap; backend `software` = product ID and optional `version` = its version line, major.minor; records whose own installations include it, never a service's hosts' or a platform's hosted services'; the view echoes it with the product's name for the removable chip). The status filter also offers Supported, which has no card.
  - One line above the table gives the records with a default Where to focus suggestion for the same team (D-51) and links to Where to focus on Priorities: "2 records to focus on". Hidden when 0. Computed by the backend with Priorities' rules, so it matches Priorities.
- **Service page OBOM (D-50):** the software section is "Operational bill of materials (OBOM)": per instance (once per shared software set), its host platform and the host's software (each host named; several hosts name their instances), then the instance software. The backend sends the hosts with the service view (`ServiceDetail.hosts`); host rows never count in the service's rollups, findings, Where to focus or Missing data.
- **Services** keep their nesting. Each service and instance row also counts its software by support-ends band, each product once at its most-at-risk installation (D-45).
- **Software** lists every installation of a product, including all OpenShift installations, and shows only the most-at-risk version, with no "+2".
- **Platform rows:**
  - Rows for layered platforms expand into their layers.
  - Integrated suites do not expand into duplicate rows.
  - A platform's risk is **not** inherited from the services running on it.
- **Completed work:**
  - Search, including by staff name, to see which services and platforms a person worked on.
  - Sort by Most tickets, Fewest tickets, or Name A–Z.
  - Filter by work type, including "Maintenance + unplanned".
  - Filter by team.
- **Rebuild:**
  - The control sits in the lower-left navigation area.
  - A rebuild keeps the current section, filters, and expanded rows.
- **Presentation:**
  - Use compact dot/count badges together with meaningful lifecycle explanations (EOL, Maintenance, Extended).
  - Explanations go in column tooltips; there is no separate legend on a report page. A tooltip is at most two sentences; one with more to say ends with a link to its section of the help page (D-49).
- **Help page (D-49):** "How to read the report" at `/help`, reached from the tooltips' links and a footer icon in the sidebar (not a sidebar item). One anchored section per topic: How to read versions (`#versions`), The four statuses (`#statuses`), Lifecycle phases (`#lifecycle`), Likely unsupported and Quiet line (`#release-line`), Software sets (`#software-sets`), Where to focus rules (`#where-to-focus`), Support roadmap (`#support-roadmap`), Upgrade work and the Upgrades due filter (`#upgrades-due`), Terms and abbreviations (`#terms`, D-50: each term and abbreviation with its own `#term-<id>` anchor, every one defined in GLOSSARY; an abbreviation used as a label or header is an `<abbr>` with its full name). It describes the rules in words and computes nothing.
- **Release page link (D-49):** each installation's update target carries `update_to_url` from the stored evidence of that release: its own page (GitHub release, GitLab release, endoflife.date's link), else the source's releases page for a source with no page per release (release-monitoring.org, Artifact Hub); none for an index (Helm repository, K3s/RKE2 channels) or no matching release. `domain/currency.py release_page`; the frontend never builds a URL from a version. The target in the Version column links there (new tab), and record pages and expanded installation rows add a copy button for the target version as shown. List rows add no controls.
- **Quiet line (D-49):** its chip shows on record pages only; list rows and expanded rows on Platforms, Services and Software leave it out (its facts stay in the Version hover). Likely unsupported, Maintenance and Extended show everywhere.
  - No repeated headers, no row subtext, no "Services hosted" column.
  - Avoid horizontal scrolling and wrapping where possible.
  - Don't repeat the same finding.
- **Update indicators** live in the Version column (e.g. `15.2 → 15.20`), not in a separate column.
- **Assessment labels** use the editor's dropdown values. For documentation these are: Not assessed, None, Basic, Operational, Complete and current.
- **Where to focus:** a section on Priorities of rule-based suggestions, each citing its facts (D-18). Rules and thresholds are in D-28 (every rule on view and Assessment incomplete retired in D-58; Heavy Jira activity retired in D-59: Jira is read on Completed work, Summary's By team and each record page's Jira section); the table layout, record counts and paging at 10 in D-51; placement, the first 5 and the Why column in D-53; Kind in D-54; Other upgrade work in D-56; folded platform rows in D-57.
- No offline, Markdown, or print export in v1 (D-6).
- **Jira import page (D-50, Manage, `/jira`):** in task order, every query and date built by the backend (`domain/jira_queries.py`, `GET /jira/guide`), each with a Copy query button:
  1. **Jira setup:** one component per platform and service with its exact `jira_component` (none: a link to Missing data), with the projects it was last seen in on imported tickets (from the issue key's prefix) and the configured projects it wasn't; the three fields with their names, types and values (Drivers with seen / not seen per project). Setup check queries (components, work types, drivers, Implementors) that make Jira name a value that exists in no project.
  2. **Before you export:** Done tickets in the export window with no work type, no component, no participant, or components TPS doesn't know.
  3. **Export:** one completed-work query per calendar quarter of the 12 months Completed work by month counts, the columns and the steps.
  4. **Upload:** several CSV files at once, one combined preview (tickets once across files, the last file's row wins; errors and warnings named per file), one import; any file with a file error blocks it.
  - With no project key in Settings the page shows a link there instead of queries.
- **Missing data** (D-48, Manage, `/missing-data`): what the report lacks, from the report snapshot (`GET /report/missing-data`, `domain/gaps.py`) so its counts match the report. All teams (one team runs operations); counts only.
  - **No support dates:** installations with no support end date, grouped by product version (major.minor, else as recorded), each installation once and a shared software set once, with the records it runs on and "N installations of M" (M as on Summary). Fix: Find sources when the product names no source, else its Sources tab.
  - **Business criticality Not assessed:** platforms and services, with the other dimensions also Not assessed. Fix: the record's Assessment tab.
  - **High or Critical, other dimensions Not assessed:** Observability, Documentation, Staff proficiency, Single point of failure (Missing data owns these; Where to focus has no assessment rule, D-58). Fix: the record's Assessment tab.
  - **No Jira component:** platforms and services with none (blank counts as none). Fix: the record's editor.
  - **Customer-facing Not assessed (D-53):** services only. Fix: the service's Details tab. Priorities' data gaps line leaves it out (no Priorities panel uses the field).
  - Search (backend `q`, case-insensitive on record, team, product and version names and IDs) narrows every section; each heading counts what is shown. A section with nothing says "Nothing missing", a section whose gaps don't match says "No matches in this section", and no match anywhere shows "No matches for these filters" with Clear filters.

## 5. Business rules
### Support runway (calendar months)
| Condition | Band |
|---|---|
| Support end is before the assessment date | Red |
| Support end falls between the assessment date and assessment date + 6 calendar months (inclusive) | Amber |
| Support end is after that | Green |
| No usable deadline evidence | Gray in *Support ends*. *(legacy)* *Lifecycle* can still fall back to the recorded support status. |

- The 6-month window replaces the old 120/180-day windows **everywhere**: badges, dates, rollups, picking the most-at-risk version, and sorting.
- Example: RHEL in Maintenance Support with support ending 31 May 2029 is **Green** (assessed in 2026).

### Version currency (independent of lifecycle)
| Condition | Band |
|---|---|
| Confirmed newer comparable release in scope | Amber |
| Current comparable version | Green |
| Comparison unavailable or incomplete | Gray |

- Release age or release count never makes a version Red and never implies a vulnerability.
- An active old release channel does not prove the version is supported.
- **Release line activity (D-36):** with no lifecycle evidence, an installed line with no stable release for 6 months shows a Quiet line chip, and for 12 months a Likely unsupported badge, only when a newer stable line exists. Facts only: Lifecycle, Support ends, currency, findings and summary cards are unchanged. Where to focus has the rule "Support unknown, release line likely unsupported". Charts and the software they install get the tiers too (§3.13, D-44).
- **Newest release line only (D-44):** a catalog product (software or Helm chart) whose project supports only its latest release line can say so, with a required link to the project's policy. It is lifecycle evidence entered by hand, not inferred from age: each major.minor line's support ends on the date of the next line's first dated stable release, the newest line is supported, and a line whose successor has no dated stable release stays Unknown. Evidence order: manual dates → this policy → provider → fallback. It is offered only with a release source and no support-dates source (the preview removes it otherwise). As lifecycle evidence it removes the release line tiers and answers D-39 step 1 and D-40. The Support ends hover names it: "Newest line only (policy link): 0.31 support ended on 2026-05-02, when 0.32.0 was released".
- **Rollups (D-37):** a platform, service or instance row's Support ends date is the one of the installation that sets its band ("No date" when Unknown); updates show as "N updates".
- **Which release is the update (D-39):** automatic per installation; there is no catalog setting. The installed release line (lifecycle line, else major.minor) is maintained when, first step with an answer: (1) its lifecycle evidence says it is supported (ended → the newest release overall counts); (2) it got 2 or more stable releases after the next line's first stable release; (3) half or more of the product's older lines got a stable release after their successor's first; otherwise not maintained. (4) Too little dated history (undated releases, the GitHub releases feed, no older line with a successor) → maintained. A maintained line updates to its newest stable release. Otherwise (D-40) the update is the newest stable release in the oldest newer line that is still supported (step 1, by lifecycle evidence, even if it ends within 6 months) or maintained (step 3, 2+ releases after its own successor); with no such line, the newest stable release overall. Release age is never used. Thresholds live in `domain/policy.py`.
- **Version column (D-39):** `4.2.7 → 4.2.9 (4.5.6)` on a maintained line (parentheses: the newest release overall, grey, information only); `8.10 (10.3)` when already newest in its line; `4.13.20 → 4.20.55 (5.0.3)` when support ended and 4.20 is the oldest supported newer line; `3.17.0 → 3.18.0` when the update is the newest overall; chart-owned `3.17.0 → 3.18.0 (3.19.0)`. The hover names the deciding step. "N updates" lists use the same wording. A single-product integrated suite row shows its version without the product name.
- Comparable distribution revisions (`+k3sN`, `+rke2rN`) are included in comparisons.
- Software a Helm chart installs compares with the version its chart's newest stable release declares on Artifact Hub, not with upstream; a version pinned by values or entered by hand still compares with the chart. The newest upstream release shows in grey parentheses, information only (D-34). A listed chart that declares no single image for a component, or whose chart evidence isn't refreshed yet, gives that component Gray ("no chart comparison").
- Software a custom chart (a Helm chart product with no release source) or a chart Artifact Hub doesn't list installs compares with upstream as independent software does (D-39, D-40), shown in the independent-software Version format; the hover names the reason ("RRDP is a custom chart, its versions aren't tracked"). "Custom chart" appears only in hover text (D-44).

### Ranking platforms
Sort platforms by these keys in order:
1. Lifecycle urgency: EOL → Extended → Maintenance → Unknown → Supported (D-20).
2. OS layer first, when tied.
3. Earliest support-end date.
4. Has an available update.

### Jira
- Work-type and drivers fields use fixed selectable values. The Implementors field already exists.
- Components use simple names (e.g. `irrd`, `sea-okd-primary`), for both services and platforms.
- Participation (Assignee + Implementors) is **deduplicated per ticket**.
- A ticket shared between records through the same component is never double-counted. Work without instance attribution stays shared; the full count is not given to every instance.

## 6. Evidence sources
- **Lifecycle** data comes from:
  - endoflife.date
  - Rancher Government tables
  - explicit upstream support policies, including "Supported: newest release line only" with its policy link (D-44)
  - manual evidence
  - a clearly labelled Kubernetes-upstream fallback
- **Update/release** data comes from:
  - K3s/RKE2 release channels, falling back to the repository
  - GitHub/GitLab releases; when the GitHub API quota runs out, the repository's releases feed (recent releases only, noted in the refresh run; not for K3s/RKE2 channels) (D-33)
  - GitHub releases plus community support policies for Longhorn and Harvester
  - the repository index for Helm charts, or Artifact Hub (`artifacthub:<repository>/<chart>`, also for OCI-hosted charts); a chart Artifact Hub marks deprecated shows that as a fact on the product (D-33)
  - release-monitoring.org (`anitya:<project-id>`; the site runs Anitya): versions with dates and pre-release flags, pinned by project ID (D-34)
  - for each Helm chart Artifact Hub lists, the images its newest stable chart version declares (the chart upgrade signal, D-34)
- **Source order:** software: endoflife.date → release-monitoring.org → GitHub/GitLab; Helm charts: Artifact Hub → the repository index. Find sources suggests candidates in that order; the user confirms them (D-34). The catalog editor asks only for the fields the chosen type and sources use (D-35).
- Refreshing evidence updates the stored evidence, only when the user clicks **Refresh evidence** (O-2). A source that fails keeps its previous evidence (D-25).
- Extended support counts only for products marked "Extended support purchased" (D-25).

## 7. Out of scope (stated)
- Automatically linking chart components to independent installations.
- Inheriting platform risk from the services hosted on it.
- Numeric risk scores and release-lag escalation (legacy inconsistencies; do not carry them over).
