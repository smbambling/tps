# TPS Glossary

Definitions are drawn from the user's own statements and the legacy app's behavior. Terms marked **(open)** are unresolved; see `DECISIONS.md`.

| Term | Meaning |
|---|---|
| **Platform** | A named host, cluster, appliance, or external platform that software and services run on (e.g. `routing-sea-vm`, `sea-okd-primary`). It is *not* a software family. |
| **Platform category** | The kind of host: `physical`, `vm`, `cluster`, `managed`, `appliance`, or `other`. It sets the platform's ID suffix (`-physical`, `-vm`, `-cluster`, `-managed`, `-appliance`; none for other). |
| **Layered platform** | A platform whose OS and software layers are separate (e.g. RHEL + Docker/K3s). Each layer keeps its own risk evidence: a K3s EOL must never show up as a RHEL EOL. |
| **Integrated platform** | A platform built on a single suite (e.g. OpenShift). It must not expand into duplicate rows of the same information. |
| **Service** | "A collection or suite of software that provides something a user interacts with." |
| **Service instance / Deployment** | One installation of a service on a hosting platform, with its own effective software versions and one environment from the Environments list (e.g. IRRD SEA runs PostgreSQL 10.4; IRRD IAD runs 15.2). The legacy data calls these *deployments*. |
| **Environment** | Where an instance sits in the release path (`production`, `staging`, …). One per instance, picked from the list in Settings → Environments (D-43). Replace with… merges spellings such as `prod` into a list value; changing only a value's capitals renames it everywhere. |
| **Software product (catalog definition)** | A shared product identity: ID, display name, purpose, and tracking defaults. Renaming one (nginx → Nginx) shows up everywhere it is used. It never holds an installed version. |
| **Installation / Component** | One installed copy of a product on a platform or instance. It carries the recorded version, provenance, and assessment. **Runtime dependencies** can be recorded beneath a component. |
| **Component profile / Software set** | A reusable set of component versions, Helm charts and settings that several instances can reference. Shown in the UI as **Software set**: the software and versions an instance runs. Instances that run the same versions share one set, so a change to it applies to each of them; an instance whose versions differ gets its own set. Every instance uses exactly one set, so a service needs one set per distinct combination of software, not one per instance. The Software step shows each set as a block headed by its instances. |
| **Chart installation** | A Helm release in a software set: every instance using the set runs it (D-42). Its chart version is tracked separately, and it owns only the components the user explicitly selected. |
| **Version provenance** | Where a recorded version came from: `manual`, `chart-default`, `helm-values` (imported values), or `helm-manifest` (imported manifest). Imported configuration does not prove what is actually running. |
| **Stale chart context** | Evidence derived from a chart becomes stale when the chart version or repository changes, and stays stale until rediscovered or confirmed. Manual overrides persist. |
| **Chart context** | The chart repository, chart name and chart version a chart-derived version was discovered from (D-27). |
| **Lifecycle status** | Upstream support state and phase (e.g. Supported, Maintenance Support, Extended, EOL). This is separate from version currency. |
| **Support ends / Runway** | The time left until the applicable recorded support-end date, banded Red/Amber/Green/Gray on calendar months. The UI names the bands EOL, Ends soon, Supported and Unknown (D-30). |
| **Evidence source** | A catalog product's `provider[:key]` reference for lifecycle or release evidence (e.g. `endoflife:rhel`, `github:longhorn/longhorn`). Evidence is refreshed only on request (D-25). |
| **Extended support** | A paid support window after normal support ends. It counts only when the product is marked "Extended support purchased". |
| **Version currency** | Whether a newer stable release exists: in the installed line when that line is maintained, else overall (D-39). A confirmed update is amber, current is green, and unavailable or incomplete is gray. It is never red on age alone. |
| **Chart upgrade** | For software a Helm chart installs, the version the chart's newest stable release declares (Artifact Hub). It is that software's update signal; the upstream release is information only (D-34). Not for a custom chart or one Artifact Hub doesn't list: their software compares with upstream (D-44). |
| **Custom chart** | A Helm chart product with no release source in the catalog. Inferred, never flagged: the word appears only in hover text. Its components compare with their own upstream releases (D-44). |
| **Entered by hand** | UI wording for provenance `manual`: a version typed by the user, or a component added with **Add component** on a chart installation. It keeps its version when the chart changes; changing the chart's version asks to check it (D-44). Its product's sources still give lifecycle and currency. |
| **Kept chart read** | What Discover read from one chart archive (charts, subcharts, appVersions, default images and tags, digest), kept per repository + chart + version from a download or an upload and used instead of downloading again. Imported values and manifests are never kept (D-44). |
| **Find sources** | Ranked source suggestions for a catalog product (endoflife.date, release-monitoring.org, Artifact Hub, known repositories). The user picks one; nothing is set automatically (D-34). |
| **Maintained line** | An installed release line that still gets releases, decided automatically (D-39): supported per lifecycle evidence, or 2+ releases after its successor shipped, or the product patches half or more of its older lines. Its updates stay in the line (PostgreSQL 15.2 → 15.20); otherwise the update is the newest release in the oldest newer supported or maintained line (D-40), else the newest release overall. Replaces the former comparison scope. |
| **Complete K3s/RKE2 version** | A version including its distribution revision (`+k3sN` / `+rke2rN`). An incomplete version gets an advisory warning in the editor, but saving is not blocked. |
| **Jira work type** | Feature, Maintenance, or Unplanned (a fixed field, "Operations Portfolio Work Type"). Filters also offer "Maintenance + unplanned". |
| **Jira drivers** | The multi-select field "Operations Portfolio Drivers". Its values are an editable list in TPS (O-5, D-26); unknown values are imported and flagged. |
| **Participation** | Recorded Assignee/Implementors involvement, deduplicated per ticket. It is **not** proficiency, labor, capacity, or staffing need. |
| **Proficiency** | An assessed skill level, recorded explicitly. It is never inferred from participation. |
| **Jira component** | The simple name (`irrd`, `sea-okd-primary`) that links tickets to a platform or service (`jira_component`). Jira components are per project, so each must exist in every Jira project (D-50). A record with none is listed in Missing data. |
| **Jira projects** | The project keys the Jira import page's queries search (Settings, D-50; two today: planned and interruptible work), with optional `cf[NNNNN]` IDs for custom fields whose name is ambiguous. A ticket's project never sets its work type. Its project is read from the issue key's prefix for "seen in". |
| **Jira attribution** | Linking a ticket to a service or platform via its Jira component, and to an instance when it also carries the host platform's component (O-1). A ticket shared across records is never double-counted. |
| **Findings** | An installation's most severe lifecycle fact: Support ended, EOL, Support ends within 6 months, or Extended (`domain/report.py finding_code`). Listed on detail pages under *Needs attention* and cited by Where to focus (counted by kind in its Why column, D-53); Summary has no Needs attention list (D-46). |
| **Where to focus** | The rule-based suggestions on Priorities (D-18, D-28, D-41, D-53), as a table of records grouped under each record's first rule: the first 5, then "Show all N" pages at 10 records (D-51, D-53); counts are records, not suggestions. Defaults show only some rules; "Show other rules" shows all. The Platforms, Services and Software pages show only the count of records with a default suggestion ("N records to focus on", D-47, D-51). |
| **Summary card** | One of up to four cards on the Platforms, Services and Software pages (D-30, D-46, D-47): EOL, Ends soon, Updates available, Unknown. Each shows how many records have that status, the first names behind it and their share of the total, and filters the table below. Counted by the backend. Summary shows the same counts as one summary line. |
| **Missing data** | The Manage page (D-48, `domain/gaps.py`) listing what the report lacks, each with a link to its fix: installations with no support end date by product version (the same installations Summary's "N of M installations have support dates" leaves out), records with business criticality Not assessed, High/Critical records with other dimensions Not assessed, and records with no Jira component. An Unknown that comes from a gap here is missing data, not a risk. |
| **Summary** | The first report page (`/`, D-53; was Overview): how exposed we are, and when it gets worse. The headline, the summary line, Roadmap at a glance, By team, Risk by criticality and Customer-facing exposure. |
| **Priorities** | The report page `/priorities` (D-53): what to fix first, and how. The data gaps line (Missing data's counts for the team), the Support roadmap and Where to focus; Upgrades due joins it in M33. |
| **Support roadmap** | Priorities' table (D-53, `domain/support_roadmap.py`): per service (its own software) and per group of platforms (by OS layer product, by orchestration product, else Other platforms; their own software only), what is past its support end today (count and oldest months) and which versions' support ends fall in each of the next four calendar quarters after the assessment date's quarter, then later ("2028+"). An end later in the current quarter sits in the first column. A platform can sit in several rows. Dates and counts only. |
| **Roadmap at a glance** | Summary's tiles (D-53): records (platforms and services, each once) with software past end, then records with a support end in each of the roadmap's quarters and later; each tile links to the Support roadmap. |
| **Orchestration** | A catalog product flag (D-53, the Catalog product editor's Details tab, preview → save) for software that runs containers on a platform, such as OpenShift, Docker or K3s. The Support roadmap groups platforms by it, as by their OS layer product. |
| **Customer-facing** | A service field (D-53, the service editor's Details tab, preview → save): Yes, No or Not assessed (the default; never assumed No). Summary's **Customer-facing exposure** lists the services marked Yes, by criticality then their own status, with Own software (the service's own installations by band) beside Host platforms ("2 of 2 EOL": hosts whose own software is past end). The two are never combined: host software never counts against the service, nor the service's against its host. Services Not assessed are a Missing data group. |
| **Risk by criticality** | Summary's table of records counted by business criticality and their own support-ends band (D-53); each count opens the list filtered to both. |
| **Summary headline** | One line above Summary's summary line: the records with a default Where to focus suggestion, worded by the top rule ("5 critical records have lifecycle risk"), linking to Where to focus on Priorities. Hidden when there are none (D-48, D-53). |
| **Months past end** | Full calendar months from a version's support end date to the assessment date (Summary, Support ends, D-46). |
| **Team** | The shared, accountable team, chosen from a list (not free text). Removing a team leaves its assignments as `unassigned`. |
| **Release line activity** | How recently the installed release line had a stable release, shown only without lifecycle evidence (D-36). **Quiet line**: 6+ months with no release in the line while a newer line exists. **Likely unsupported**: 12+ months. Inferred facts, never a band or a finding. Charts and chart-owned components get them too (D-44). |
| **Help page** | "How to read the report" (`/help`, D-49): the longer explanations behind the tooltips (versions, the four statuses, lifecycle phases, Likely unsupported and Quiet line, software sets, Where to focus rules). Tooltips link to its sections; it is not a sidebar item. |
| **Release page link** | `update_to_url` (D-49): the update target's page from the stored evidence (a GitHub or GitLab release, endoflife.date's link), else the source's releases page (release-monitoring.org, Artifact Hub), else none. |
| **OBOM (operational bill of materials)** | For a service: its instances, the platform each runs on, the host platform's own software and the instance's software, with versions (D-50; spelled as CycloneDX writes it). The service page's software section. Host rows are listed for completeness only and never count in the service's rollups, findings, Where to focus or Missing data. |
| **SBOM (software bill of materials)** | The modules inside one application. TPS does not record SBOMs; the OBOM is its operational counterpart. |
| **Terms and abbreviations** | The help page section (`/help#terms`, D-50) explaining each term and abbreviation, one anchor per term (`#term-eol`). Written from this glossary; a test checks each term is here. |
| **Newest release line only** | A catalog support policy (D-44) for projects that support only their latest release line, entered with a link to the policy. Each line's support ends when the next line's first stable release ships; the newest line is supported. Lifecycle evidence entered by hand, never inferred from release age. |

## Abbreviations

| Abbreviation | Meaning |
|---|---|
| **EOL** | End of life: upstream support has ended. The EOL status means the support end date is before the assessment date. |
| **OBOM** | Operational bill of materials (above). |
| **SBOM** | Software bill of materials (above). |
| **OS** | Operating system: a layered platform's base layer (e.g. RHEL). |
| **VM** | Virtual machine, a platform category (`-vm`). |
| **K3s** | A lightweight Kubernetes distribution; versions carry `+k3sN`. |
| **RKE2** | Rancher Kubernetes Engine 2; versions carry `+rke2rN`. |
| **RGS** | Rancher Government Solutions, whose support tables are a lifecycle source. |
| **OCI** | Open Container Initiative: a registry format some Helm charts are published in. |
| **CSV** | Comma-separated values: the Jira export format. |
| **JQL** | Jira Query Language: the queries the Jira import page writes. |
| **N−2** | The newest Kubernetes minor version and the two before it: the K3s/RKE2 support rule. |
