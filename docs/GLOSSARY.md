# TPS Glossary

Definitions are drawn from the user's own statements and the legacy app's behavior. Terms marked **(open)** are unresolved; see `DECISIONS.md`.

| Term | Meaning |
|---|---|
| **Platform** | A named host, cluster, appliance, or external platform that software and services run on (e.g. `routing-sea-vm`, `sea-okd-primary`). It is *not* a software family. |
| **Platform category** | The kind of host: `physical`, `vm`, `cluster`, `managed`, `appliance`, or `other`. It sets the platform's ID suffix (`-physical`, `-vm`, `-cluster`, `-managed`, `-appliance`; none for other). |
| **Layered platform** | A platform whose OS and software layers are separate (e.g. RHEL + Docker/K3s). Each layer keeps its own risk evidence: a K3s EOL must never show up as a RHEL EOL. |
| **Integrated platform** | A platform built on a single suite (e.g. OpenShift). It must not expand into duplicate rows of the same information. |
| **Service** | "A collection or suite of software that provides something a user interacts with." |
| **Service instance / Deployment** | One installation of a service on a hosting platform, with its own effective software versions and environments (e.g. IRRD SEA runs PostgreSQL 10.4; IRRD IAD runs 15.2). The legacy data calls these *deployments*. |
| **Software product (catalog definition)** | A shared product identity: ID, display name, purpose, and tracking defaults. Renaming one (nginx → Nginx) shows up everywhere it is used. It never holds an installed version. |
| **Installation / Component** | One installed copy of a product on a platform or instance. It carries the recorded version, provenance, and assessment. **Runtime dependencies** can be recorded beneath a component. |
| **Component profile** | A reusable set of component versions and settings that several instances can reference. Shown in the UI as **Software set**. |
| **Chart installation** | A Helm release on a service instance. Its chart version is tracked separately, and it owns only the components the user explicitly selected. |
| **Version provenance** | Where a recorded version came from: `manual`, `chart-default`, `helm-values` (imported values), or `helm-manifest` (imported manifest). Imported configuration does not prove what is actually running. |
| **Stale chart context** | Evidence derived from a chart becomes stale when the chart version or repository changes, and stays stale until rediscovered or confirmed. Manual overrides persist. |
| **Chart context** | The chart repository, chart name and chart version a chart-derived version was discovered from (D-27). |
| **Lifecycle status** | Upstream support state and phase (e.g. Supported, Maintenance Support, Extended, EOL). This is separate from version currency. |
| **Support ends / Runway** | The time left until the applicable recorded support-end date, banded Red/Amber/Green/Gray on calendar months. The UI names the bands EOL, Ends soon, Supported and Unknown (D-30). |
| **Evidence source** | A catalog product's `provider[:key]` reference for lifecycle or release evidence (e.g. `endoflife:rhel`, `github:longhorn/longhorn`). Evidence is refreshed only on request (D-25). |
| **Extended support** | A paid support window after normal support ends. It counts only when the product is marked "Extended support purchased". |
| **Version currency** | Whether a newer stable release exists: in the installed line when that line is maintained, else overall (D-39). A confirmed update is amber, current is green, and unavailable or incomplete is gray. It is never red on age alone. |
| **Chart upgrade** | For software a Helm chart installs, the version the chart's newest stable release declares (Artifact Hub). It is that software's update signal; the upstream release is information only (D-34). |
| **Find sources** | Ranked source suggestions for a catalog product (endoflife.date, Anitya, Artifact Hub, known repositories). The user picks one; nothing is set automatically (D-34). |
| **Maintained line** | An installed release line that still gets releases, decided automatically (D-39): supported per lifecycle evidence, or 2+ releases after its successor shipped, or the product patches half or more of its older lines. Its updates stay in the line (PostgreSQL 15.2 → 15.20); otherwise the update is the newest release in the oldest newer supported or maintained line (D-40), else the newest release overall. Replaces the former comparison scope. |
| **Complete K3s/RKE2 version** | A version including its distribution revision (`+k3sN` / `+rke2rN`). An incomplete version gets an advisory warning in the editor, but saving is not blocked. |
| **Jira work type** | Feature, Maintenance, or Unplanned (a fixed field, "Operations Portfolio Work Type"). Filters also offer "Maintenance + unplanned". |
| **Jira drivers** | The multi-select field "Operations Portfolio Drivers". Its values are an editable list in TPS (O-5, D-26); unknown values are imported and flagged. |
| **Participation** | Recorded Assignee/Implementors involvement, deduplicated per ticket. It is **not** proficiency, labor, capacity, or staffing need. |
| **Proficiency** | An assessed skill level, recorded explicitly. It is never inferred from participation. |
| **Jira attribution** | Linking a ticket to a service or platform via its Jira component, and to an instance when it also carries the host platform's component (O-1). A ticket shared across records is never double-counted. |
| **Needs attention** | A per-tab section (Platforms / Services / Software) listing items that need action, without repeating the same finding. |
| **Summary card** | One of up to four cards on Home and Overview (D-30): EOL, Ends soon, Updates available, Unknown. Each shows how many records have that status, the first names behind it and their share of the total, and filters the table below. Counted by the backend. |
| **Team** | The shared, accountable team, chosen from a list (not free text). Removing a team leaves its assignments as `unassigned`. |
| **Release line activity** | How recently the installed release line had a stable release, shown only without lifecycle evidence (D-36). **Quiet line**: 6+ months with no release in the line while a newer line exists. **Likely unsupported**: 12+ months. Inferred facts, never a band or a finding. |
