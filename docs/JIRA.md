# Jira Setup & Export (Data Center, manual CSV)

TPS never connects to Jira. A user exports CSV files and uploads them to TPS. Re-importing is safe: records are upserted by issue key, so overlapping exports never double-count.

## 1. Jira configuration (admin)

| Item | Type | Values | Status |
|---|---|---|---|
| **Components** | Project components | One per service (`irrd`) and one per platform (`sea-okd-primary`, `irrd-sea-vm`). Simple names that match the TPS `jira_component`. | Add as inventory is entered |
| **Operations Portfolio Work Type** | Custom field, single select (required on resolve) | Feature, Maintenance, Unplanned | Add |
| **Operations Portfolio Drivers** | Custom field, multi-select | Lifecycle/EOL, Security, Incident, Upgrade, Automation, Documentation, Request, Compliance/Audit, Observability, Tech debt, Performance/Scaling. Edit these in Jira admin (field context → options), then match them in TPS settings. | Add |
| **Implementors** | Multi-user picker | (already exists) | Existing |

**Attributing work to an instance:** tag the ticket with the service component **and** the hosting platform's component (e.g. `irrd` + `irrd-sea-vm`). TPS reads that pair as the IRRD SEA instance. This approach needs no extra field. A ticket tagged with only the service component stays shared across the service's instances.
- The platform is also credited with that ticket. TPS deduplicates per ticket, so nothing is double-counted. **(Decided)**

Tip: make Work Type required on the resolve transition so new tickets always carry it.

## 2. Export JQL

Replace `OPS` with your project key(s). Custom fields can be written by name in quotes, or as `cf[NNNNN]` if the name is ambiguous.

**Completed work (main import), one period per export:**
```
project in (OPS) AND component is not EMPTY AND statusCategory = Done
AND resolved >= "2026-01-01" AND resolved < "2026-04-01"
ORDER BY resolved ASC
```

**Data quality: run these before exporting, and fix anything they return:**
```
-- Done tickets with no work type
project in (OPS) AND statusCategory = Done AND resolved >= -90d AND "Operations Portfolio Work Type" is EMPTY
-- Done tickets with no component (TPS can't attribute these)
project in (OPS) AND statusCategory = Done AND resolved >= -90d AND component is EMPTY
-- Done tickets with no participant
project in (OPS) AND statusCategory = Done AND resolved >= -90d AND assignee is EMPTY AND Implementors is EMPTY
```

## 3. How to export
1. Run the main query in Issue Navigator (list view).
2. Set the columns to: **Key, Issue Type, Status, Resolved, Component/s, Assignee, Implementors, Operations Portfolio Work Type, Operations Portfolio Drivers**.
3. Choose **Export → CSV (Current fields)**. TPS doesn't need summaries or descriptions.
4. Data Center limits each export to 1,000 rows by default. If you hit the limit, split the export into smaller date ranges.
5. Upload the CSV on the TPS **Jira** page, check the preview (unattributable rows, unknown drivers), then Import. Multi-value fields (Component/s, Implementors) arrive as repeated columns, and TPS handles that.
