# Jira Setup & Export (Data Center, manual CSV)

TPS never connects to Jira. A user exports CSV files and uploads them to TPS. **The TPS Jira import page (D-50) now writes every query below from TPS data** (project keys and field IDs from Settings → Jira projects, component names from the inventory, drivers from Settings, quarter dates from the assessment date), each with a copy button; this file documents what they do. Re-importing is safe: records are upserted by issue key, so overlapping exports never double-count.

## 1. Jira configuration (admin)

| Item | Type | Values | Status |
|---|---|---|---|
| **Components** | Project components | One per service (`irrd`) and one per platform (`sea-okd-primary`, `irrd-sea-vm`). Simple names that match the TPS `jira_component`. | Add as inventory is entered |
| **Operations Portfolio Work Type** | Custom field, single select (required on resolve) | Feature, Maintenance, Unplanned | Add |
| **Operations Portfolio Drivers** | Custom field, multi-select | Lifecycle/EOL, Security, Incident, Upgrade, Automation, Documentation, Request, Compliance/Audit, Observability, Tech debt, Performance/Scaling. Edit these in Jira admin (field context → options), then match them in TPS settings. | Add |
| **Implementors** | Multi-user picker | (already exists) | Existing |

**Projects:** tickets live in two projects today (planned work and interruptible work), listed in Settings → Jira projects. Jira components and field contexts are per project, so every component and both select fields' options must exist in **each** project. The project never sets a ticket's work type.

**Attributing work to an instance:** tag the ticket with the service component **and** the hosting platform's component (e.g. `irrd` + `irrd-sea-vm`). TPS reads that pair as the IRRD SEA instance. This approach needs no extra field. A ticket tagged with only the service component stays shared across the service's instances.
- The platform is also credited with that ticket. TPS deduplicates per ticket, so nothing is double-counted. **(Decided)**

Tip: make Work Type required on the resolve transition so new tickets always carry it.

## 2. Export JQL

The Jira page fills in the project keys (`project in ("OPS", "OPSI")`) and names a custom field by its `cf[NNNNN]` ID when Settings gives one, else by its quoted name. Every value is quoted, so names with spaces, quotes or hyphens are safe.

**Setup check (run first):** a query per kind that Jira rejects, naming the value, when a component or option exists in no project: `component in (…every jira_component…)`, `"Operations Portfolio Work Type" in ("Feature", "Maintenance", "Unplanned")`, `"Operations Portfolio Drivers" in (…the Drivers list…)`, `"Implementors" is not EMPTY`. Fix what the error names and run it again until it runs. A clean run proves each name exists in at least one project; a gap in one project shows on the page as "not seen in" that project (from imported tickets' key prefixes).

**Completed work (main import), one query per calendar quarter of the 12 months Completed work by month counts:**
```
project in (OPS) AND component is not EMPTY AND statusCategory = Done
AND resolved >= "2026-01-01" AND resolved < "2026-04-01"
ORDER BY resolved ASC
```

**Data quality: run these before exporting, and fix anything they return:**
```
-- Each over the export window (the 12 months Completed work by month counts), e.g. resolved >= "2026-01-01" AND resolved < "2027-01-01"
-- Done tickets with no work type
project in ("OPS", "OPSI") AND statusCategory = Done AND <window> AND "Operations Portfolio Work Type" is EMPTY
-- Done tickets with no component (TPS can't attribute these)
project in ("OPS", "OPSI") AND statusCategory = Done AND <window> AND component is EMPTY
-- Done tickets with no participant
project in ("OPS", "OPSI") AND statusCategory = Done AND <window> AND assignee is EMPTY AND "Implementors" is EMPTY
-- Done tickets whose components match no platform or service (fails if a listed component is missing from Jira: run the setup check first)
project in ("OPS", "OPSI") AND statusCategory = Done AND <window> AND component is not EMPTY AND component not in (…every jira_component…)
```

## 3. How to export
1. Run the main query in Issue Navigator (list view).
2. Set the columns to: **Key, Issue Type, Status, Resolved, Component/s, Assignee, Implementors, Operations Portfolio Work Type, Operations Portfolio Drivers**.
3. Choose **Export → CSV (Current fields)**. TPS doesn't need summaries or descriptions.
4. Data Center limits each export to 1,000 rows by default; one quarter per export usually stays under it. If you hit the limit, split the quarter at a month.
5. Upload every CSV at once on the TPS **Jira** page (one combined preview, errors named per file, one import), check the preview (unattributable rows, unknown drivers), then Import. Multi-value fields (Component/s, Implementors) arrive as repeated columns, and TPS handles that.
