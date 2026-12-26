// Column explanations (D-9: tooltips with aria labels, no legend). Keep these in step
// with the backend rules in domain/policy.py and SPEC §5; update them in the same change.

export const TOOLTIPS = {
  lifecycle:
    'Upstream support phase: Supported, Maintenance, Extended or EOL. Unknown when no lifecycle evidence exists. Separate from Support ends.',
  supportEnds:
    'When upstream support ends. EOL: already ended. Ends soon: within 6 calendar months of the assessment date. Supported: later. Unknown: no usable date or stale chart context. K3s/RKE2 use the earlier of the vendor date and the N−2 rule date. Hover a date for its source; "Kubernetes upstream (fallback)" marks a K3s/RKE2 line the vendor table does not list. Extended support dates count only when the catalog marks extended support as purchased.',
  version:
    'Recorded version. "15.2 → 15.20" means a newer comparable release is confirmed within the catalog Update check setting (same release line by default). An update never implies EOL or a vulnerability. After it, a grey tag shows the other update scope: "Latest 1.31.11" is the newest stable release overall, and "4.20.x 4.20.48" is the newest release in this release line. The tag appears only when that release is newer and not already the arrow target. It is for information only; the status follows the Update check setting. Build numbers (e.g. +2) are left out here and shown on hover. A warning triangle marks a K3s/RKE2 version missing its +k3sN / +rke2rN revision (advisory). "Stale" marks a version discovered from a Helm chart whose version or repository has since changed; it counts as Unknown until rediscovered. Hover a version for its provenance (chart default, imported values or manifest, or manual). Evidence is refreshed only with Refresh evidence.',
  team: 'Accountable team.',
  installations: 'Installations rolled up by support-ends status: EOL, Ends soon, Supported, Unknown.',
  updates: 'Installations with a confirmed newer comparable release.',
  needsAttention:
    'One entry per item; each installation contributes at most its most severe finding: Support ended → EOL → Support ends within 6 months → Extended. Updates and Unknown evidence are not findings.',
  whereToFocus:
    'Rule-based suggestions; each cites the facts that triggered it. Shown by default: Critical with lifecycle risk (High or Critical business criticality and a Needs-attention finding). Other rules: High/Critical with a single point of failure or Observability None/Basic; 5+ tickets with 50%+ unplanned, a single participant, or Documentation None/Basic; and assessment gaps (criticality Not assessed on a record with findings or 5+ tickets, or High/Critical with other dimensions Not assessed). Facts only, never effort or staffing.',
  software:
    'The instance\'s software by support-ends status: EOL, Ends soon, Supported, Unknown. Each product counts once, at its most-at-risk installation. Expand the row for each product.',
  host: 'Hosting platform of the instance. Platform risk is never inherited from services.',
  sharedProfile: 'This instance runs the same software set as the listed instances; changing it changes theirs too.',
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
