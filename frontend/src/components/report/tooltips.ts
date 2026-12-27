// Column explanations (D-9: tooltips with aria labels, no legend). Keep these in step
// with the backend rules in domain/policy.py and SPEC §5; update them in the same change.

export const TOOLTIPS = {
  lifecycle:
    'Upstream support phase: Supported, Maintenance, Extended or EOL. Unknown when no lifecycle evidence exists. Separate from Support ends. Beside Unknown, the release history may add a fact about the installed release line when a newer stable line exists: "Quiet line" (no stable release in the line for 6 months or more) or "Likely unsupported" (12 months or more, diamond badge). Both are inferred, not vendor dates, and never change Lifecycle, Support ends or the counts; add support dates to confirm. Helm charts get them from their own chart versions, and software a chart installs from its own releases. They are not shown when the history may be incomplete (GitHub releases feed, undated releases), or when the catalog says old release lines stay maintained without regular releases.',
  supportEnds:
    'When upstream support ends. EOL: already ended. Ends soon: within 6 calendar months of the assessment date. Supported: later. Unknown: no usable date or stale chart context. K3s/RKE2 use the earlier of the vendor date and the N−2 rule date. Hover a date for its source; "Kubernetes upstream (fallback)" marks a K3s/RKE2 line the vendor table does not list. Extended support dates count only when the catalog marks extended support as purchased. On a platform, service or instance row the date is the one of the installation that sets the status; Unknown shows No date.',
  version:
    'Recorded version. The arrow is the update: "4.2.7 → 4.2.9" means a newer stable release is confirmed. TPS decides per installation whether the installed release line is still maintained: from its support dates when known, else from how the project patches older lines. A maintained line updates within the line, and the newest release overall follows in grey parentheses for information: "4.2.7 → 4.2.9 (4.5.6)", or "8.10 (10.3)" when this is already the newest in its line. A line that is no longer supported or maintained updates to the oldest newer line that still is, with the newest release overall in parentheses: "4.13.20 → 4.20.55 (5.0.3)". With no such line it updates to the newest release overall: "3.17.0 → 3.18.0". Hover a version for the step that decided. An update never implies EOL or a vulnerability. Software a Helm chart installs follows its chart instead: the arrow is the version the newest stable chart on Artifact Hub brings and the parentheses the newest upstream release ("3.17.0 → 3.18.0 (3.19.0)"); the hover names a version pinned by your values or recorded manually. Software of a custom chart (a chart with no release source in the catalog) or of a chart Artifact Hub doesn\'t list compares with its own upstream releases instead, as independent software does; the hover says why. A listed chart that declares no single image for the software, or isn\'t refreshed yet, gives "No chart comparison" (Unknown), linking to where the software\'s releases are published when its catalog source says. On a narrow window the parentheses are left out first; the hover still has them. Build numbers (e.g. +2) are left out here and shown on hover; a leading v is never shown (v4.5.6 reads 4.5.6). A warning triangle marks a K3s/RKE2 version missing its +k3sN / +rke2rN revision (advisory). "Stale" marks a version discovered from a Helm chart whose version or repository has since changed; it counts as Unknown until rediscovered. Hover a version for its provenance (chart default, imported values or manifest, or entered by hand). Evidence is refreshed only with Refresh evidence.',
  team: 'Accountable team.',
  installations: 'Installations rolled up by support-ends status: EOL, Ends soon, Supported, Unknown.',
  updates:
    'Installations with a confirmed update, worded as the Version column ("IRRd 4.2.7 → 4.2.9 (4.5.6)"). Software a Helm chart installs counts when the newest chart brings a newer version. Hover or focus the count for each update. Platform, service and instance rows show the same as "N updates".',
  whereToFocus:
    'Rule-based suggestions; each cites the facts that triggered it. Shown by default: Critical with lifecycle risk (High or Critical business criticality and a finding: support ended, EOL, support ends within 6 months or Extended), and Support unknown, release line likely unsupported when criticality is High or Critical (no lifecycle evidence and the installed line has had no stable release for 12 months while a newer line exists; shown under Show other rules for other criticality). Other rules: High/Critical with a single point of failure or Observability None/Basic; 5+ tickets with 50%+ unplanned, a single participant, or Documentation None/Basic; and assessment gaps (criticality Not assessed on a record with findings or 5+ tickets, or High/Critical with other dimensions Not assessed). Facts only, never effort or staffing. Overview only, five records a page; the count is of suggestions shown.',
  focusCounts:
    'Default Where to focus suggestions on Overview for this team, across platforms and services, whatever the status filter or search.',
  missingDates:
    'Installations with no support end date, by product version, each installation once (a shared software set once): the installations Overview counts as without support dates. Fix in the product\'s Sources: Find sources when it has none, else check the source it names.',
  missingCriticality:
    'Business criticality is Not assessed, so Where to focus cannot tell whether a finding matters. Set it on the record\'s Assessment tab.',
  missingDimensions:
    'High or Critical records with other dimensions Not assessed (Observability, Documentation, Staff proficiency, Single point of failure), as Where to focus\'s Assessment incomplete rule names them.',
  missingJira:
    'No Jira component, so no ticket is attributed to the record and its completed work reads as none. Set it on the record\'s Details tab.',
  homeSupportEnds:
    'Each product version (major.minor) past its end of support, by full calendar months since the end date, oldest first; then versions whose support ends in the next 12 months, and versions with no support date. Bars are scaled to 36 months; a longer run is drawn full, its months written beside it.',
  homeWork:
    'Jira tickets resolved in the last 12 calendar months up to the assessment date, by work type. Each ticket counts once, however many platforms or services it is attributed to; tickets with no matching component or no resolved date are left out. Counts only, never effort or staffing.',
  homeServices:
    'The first services in the report order (lifecycle urgency, then the earliest support end). Software by support-ends status, each product once at its most-at-risk installation. Tickets: resolved in the last 12 months.',
  homePlatforms:
    'The first platforms in the report order (lifecycle urgency, OS layer, the earliest support end). A platform never inherits risk from the services it hosts. Tickets: resolved in the last 12 months.',
  software:
    'Software by support-ends status: EOL, Ends soon, Supported, Unknown. Each product counts once, at its most-at-risk installation (for a service, across its instances). Expand the row for each product.',
  host: 'Hosting platform of the instance. Platform risk is never inherited from services.',
  sharedProfile:
    'This instance runs the same software set (software and Helm charts) as the listed instances; changing it changes theirs too.',
  tickets:
    'Completed Jira tickets, each counted once. Shared tickets have no instance attribution and are not multiplied across instances.',
  workMix: 'Share of tickets by work type (Feature, Maintenance, Unplanned).',
  participants:
    'Distinct people recorded as Assignee or Implementor, counted once per ticket. Participation is not proficiency, labor or capacity.',
  drivers: 'Ticket counts by Jira driver.',
  installCount: 'Number of installations of this product across platforms and service instances.',
  mostAtRisk: 'Only the most-at-risk installation of the product is shown here; expand for every installation.',
  deprecatedChart:
    'Artifact Hub lists this chart as deprecated by its publisher. A fact only: it does not change Lifecycle or Support ends. Opens the chart\'s Artifact Hub page.',
} as const
