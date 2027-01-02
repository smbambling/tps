// Column explanations (D-9: tooltips with aria labels, no legend). Keep these in step
// with the backend rules in domain/policy.py and SPEC §5; update them in the same change.
// D-49: each entry is at most two sentences; an entry with more to say names the help
// page section that has the rest (pages/HelpPage.tsx), and its tooltip links there.

/** The help page's sections, in page order: anchor id → heading (also the link text). */
export const HELP_SECTIONS = {
  versions: 'How to read versions',
  statuses: 'The five statuses',
  lifecycle: 'Lifecycle phases',
  'release-line': 'Likely unsupported and Quiet line',
  'read-dates': 'When data was read',
  'software-sets': 'Software sets',
  'base-images': 'Container images and builds',
  'where-to-focus': 'Where to focus rules',
  'support-roadmap': 'Support roadmap',
  'risk-acceptance': 'Risk acceptance',
  'upgrades-due': 'Upgrade work and the Upgrades due filter',
  'unplanned-work': 'Unplanned work and By team',
  'customer-facing': 'Customer-facing and Internal-facing exposure',
  assessments: 'Assessments',
  vulnerabilities: 'Vulnerabilities',
  terms: 'Terms and abbreviations',
} as const

/** M70: the parts of Container images and builds, each with its own anchor a tooltip can link to. */
export const HELP_SUBSECTIONS = {
  'image-builds': { parent: 'base-images', title: 'Builds in the Catalog' },
  'service-containers': { parent: 'base-images', title: 'Containers on a service' },
  'read-a-file': { parent: 'base-images', title: 'Reading a Dockerfile or compose file' },
  'image-findings': { parent: 'base-images', title: 'Support and findings inside an image' },
  'image-tags': { parent: 'base-images', title: 'Image tags and registries' },
  'copies-from-a-host': { parent: 'base-images', title: 'Reading a copy from a running deployment' },
  'build-upgrades': { parent: 'base-images', title: 'How images and builds upgrade' },
  'chart-builds': { parent: 'base-images', title: 'Helm charts and their images' },
  'images-on-software': { parent: 'base-images', title: 'Images on the Software page' },
  'image-distro': { parent: 'base-images', title: 'Distros and suggestions from the tag' },
} as const satisfies Record<string, { parent: keyof typeof HELP_SECTIONS; title: string }>

/** M70: the help page's contents, grouped. Every top-level section sits in exactly one group. */
export const HELP_GROUPS: { title: string; sections: (keyof typeof HELP_SECTIONS)[] }[] = [
  { title: 'Reading the numbers', sections: ['versions', 'statuses', 'lifecycle', 'release-line', 'read-dates'] },
  { title: 'Software and images', sections: ['software-sets', 'base-images'] },
  {
    title: 'Report pages',
    sections: ['where-to-focus', 'support-roadmap', 'risk-acceptance', 'upgrades-due', 'unplanned-work', 'customer-facing', 'assessments', 'vulnerabilities'],
  },
  { title: 'Reference', sections: ['terms'] },
]

export type HelpTopic = keyof typeof HELP_SECTIONS
export type HelpSubsection = keyof typeof HELP_SUBSECTIONS
export type HelpSection = HelpTopic | HelpSubsection

/** A section's or subsection's title, as its heading and every link to it read. */
export function helpTitle(section: HelpSection): string {
  return section in HELP_SUBSECTIONS
    ? HELP_SUBSECTIONS[section as HelpSubsection].title
    : HELP_SECTIONS[section as HelpTopic]
}

export const HELP_PATH = '/help'

export function helpHref(section: HelpSection): string {
  return `${HELP_PATH}#${section}`
}

/** A tooltip: its short text (also the accessible name) and the help section with the rest. */
export type Tip = { text: string; help?: HelpSection }

export const TOOLTIPS = {
  baseImage: {
    text: 'A container image has no support dates of its own: its support end is the earliest of the products inside the build, and it never counts as a finding.',
    help: 'image-findings',
  },
  imageTag: {
    text: "The image's tag, compared with the registry's tags in the same line and distro (\"15.20-trixie → 15.21-trixie\"), the grey parentheses being the newest line. An overwritten tag such as 9.18 is its contents' line, and its build steps say what a re-pull ships (\"Re-pull: ships bind9 9.18.50\").",
    help: 'image-tags',
  },
  versionVariable: {
    text: "The ARG or ENV in the image's build steps that names this product's version, such as BIND9_VERSION. Left empty, TPS matches <NAME>_VERSION with the product's name, ID or source.",
    help: 'image-tags',
  },
  chartBuild: {
    text: "A build an external chart's version deploys: its tag compares with what the chart's newest version brings (\"kube-prometheus-stack 96.10.0 brings prometheus:v3.18.0.\"), so upgrade the chart. A custom chart's images compare with their own registry tags or builds instead.",
    help: 'chart-builds',
  },
  customChartImage: {
    text: "An image a custom chart deploys compares with its registry's tags, as a container's does (\"1.30.9 → 1.30.10\"). The hover says which chart version brings the newer tag, if any.",
    help: 'chart-builds',
  },
  chartOwnBuild: {
    text: "The service runs its own build of this image, set by its values, not the chart version's default. Changing the chart version prompts a check of it.",
    help: 'chart-builds',
  },
  tagsNotChecked: {
    text: "TPS couldn't compare this image's tag with its registry's tags (a login needed, too many tags, none fetched yet, or a floating tag). Its contents' newer versions still count, once, for the image.",
    help: 'image-tags',
  },
  rebuiltTag: {
    text: 'Rebuilt since your digest was recorded: the registry republished this tag, usually with distro fixes. A note only, never an update.',
    help: 'image-tags',
  },
  distroNote: {
    text: "The tag now ships another distro than the one recorded, read from Docker's official-images list or the image's build steps. A note only: change the distro in the image's Builds if it is right.",
    help: 'image-distro',
  },
  readFromImage: {
    text: "Reads this tag now from its registry: its current digest, then its build steps, as suggestions to tick. Nothing is stored, and nothing changes until you save.",
    help: 'image-tags',
  },
  buildCopy: {
    text: 'One copy of a tag the image records more than once, told apart by its digest. Services that have not re-pulled run the older copy.',
    help: 'copies-from-a-host',
  },
  distroRead: {
    text: "Read on Refresh evidence from Docker's official-images list, or from the image's build steps when the list no longer names the tag. Nothing changes until you tick it and save.",
    help: 'image-distro',
  },
  noLongerRebuilt: {
    text: "No longer rebuilt: the Docker official-images list no longer builds this tag, so it gets no distro fixes. A note only, never an update or finding.",
    help: 'image-tags',
  },
  upgradeImage: {
    text: 'A newer version comes with the image: upgrade the image to its newer tag to get it. It counts once, as the image\'s update.',
    help: 'build-upgrades',
  },
  noNewerTag: {
    text: 'A newer version comes with the image, which has no newer tag yet. It is not counted as an update of its own.',
    help: 'build-upgrades',
  },
  checkTheImage: {
    text: "A newer version comes with the image; check the image for a newer tag. Its tags weren't checked, so the image counts once, unconfirmed.",
    help: 'build-upgrades',
  },
  serviceBuild: {
    text: "Each container has a name (its Compose service, such as irrd or postgres), a catalog image and a default build, whose contents come with it, each with its own support dates. An instance that runs another build of a container's image picks it under Pick a build per instance.",
    help: 'service-containers',
  },
  serviceCharts: {
    text: "Each Helm chart is a release (its name and namespace) of a catalog chart version, and the images it deploys come from that version. Pick another build of an image only when your values override its tag.",
    help: 'software-sets',
  },
  installedDirectly: {
    text: 'Software installed on the host or VM itself, such as a package or a binary, not inside a container or a Helm chart. Its version and support dates are its own.',
    help: 'software-sets',
  },
  buildBase: {
    text: 'The base build under this custom build. A newer base tag means rebuilding the image on it; it counts once, and not when your newer build already runs it.',
    help: 'build-upgrades',
  },
  customImageTag: {
    text: "Built by your team: TPS never asks a registry for its tags. The arrow is your newest build in this line, else your newest build in the catalog.",
    help: 'image-builds',
  },
  localHost: {
    text: 'A workstation or CI runner where tool images run. It needs no operating system or orchestration layer recorded.',
    help: 'service-containers',
  },
  buildDistro: {
    text: "Tick the product that is the build's operating system, such as Debian 12 inside python:3.12.16-slim. Custom builds on this one get it from their base build.",
    help: 'image-distro',
  },
  distro: {
    text: "Tick the product that is the image's operating system, such as Debian 12 inside postgres:16.4-bookworm: it is shown as the image's distro. An image with no distro ticked is listed in Missing data, because its OS support date is unknown.",
    help: 'image-distro',
  },
  lifecycle: {
    text: 'Upstream support phase: Supported, Maintenance, Extended, EOL, or Unknown when no lifecycle evidence exists. Beside Unknown, Likely unsupported (and on a record page Quiet line) is inferred from the release history, never a vendor date.',
    help: 'lifecycle',
  },
  supportEnds: {
    text: 'When upstream support ends: EOL has ended, Ends soon within 6 calendar months, Supported later, No end yet is supported with no end date announced, Unknown has no usable evidence. Hover a date for the rule and source that set it.',
    help: 'statuses',
  },
  version: {
    text: 'Recorded version; the arrow is a confirmed newer stable release ("4.2.7 → 4.2.9") and the grey parentheses a newer release line ("8.10 (10.3)"); both count in Updates available. Hover a version for the step that decided it and a link to the release.',
    help: 'versions',
  },
  softwareVersion: {
    text: 'The version of the most-at-risk installation; expand the row for every installation. The arrow is a confirmed newer stable release and the grey parentheses a newer release line.',
    help: 'versions',
  },
  team: { text: 'Accountable team.' },
  installations: {
    text: 'Installations rolled up by support-ends status: EOL, Ends soon, Supported, Unknown, No end yet.',
    help: 'statuses',
  },
  updates: {
    text: 'Installations with a newer release in their line or a newer release line, worded as the Version column ("IRRd 4.2.7 → 4.2.9 (4.5.6)", "RHEL 8.10 (10.3)"). Hover or focus the count for each update.',
    help: 'versions',
  },
  updateLines: {
    text: 'Same release line counts updates in the installed line, newer release line counts a newer line; one with both counts in each, so the parts can add up to more than the total.',
    help: 'upgrades-due',
  },
  whereToFocus: {
    text: 'Records grouped under the first rule that fires for them, from High or Critical records with lifecycle risk through thin observability to other upgrade work below High; no Jira counts. Platforms alike in rule, criticality and every column share one row; never effort or staffing.',
    help: 'where-to-focus',
  },
  focusCounts: {
    text: 'Records that match a Where to focus rule on Priorities for this team, across platforms and services, whatever the filters or search.',
  },
  focusSupport: {
    text: 'Findings counted by kind, then versions likely unsupported, with the versions and what to upgrade to in the hover.',
    help: 'where-to-focus',
  },
  focusCves: {
    text: "Kept CVEs In NVD's range on the record's software (a service's service software without its operating systems, a platform's own layers), each once, with the exploited (KEV) count after the triangle; a platform never counts the services it hosts. It never changes a row's order or rule: In range is a lead to check.",
    help: 'where-to-focus',
  },
  acceptedRisk: {
    text: 'Risk your teams accepted until a date, placed by that date: Ended first, then this quarter, the next three and later. An acceptance is a decision, not evidence: it never changes a finding, a rule, the order or a count.',
    help: 'risk-acceptance',
  },
  acceptanceFindings: {
    text: 'Support findings and Likely unsupported versions on the records you started from, never CVEs or assessment gaps. A finding is kept by record, type and release line: a patch in the line stays covered, an upgrade makes it No longer needed.',
    help: 'risk-acceptance',
  },
  acceptanceState: {
    text: 'Active while its end date is ahead and a finding it covers is still there; Ended once the date has passed with a finding still there. Closed when every finding it covers is gone.',
    help: 'risk-acceptance',
  },
  acceptanceHistory: {
    text: 'Each save that changed the acceptance keeps the version before it: its end date, reason, findings, who saved it and when. A renewal is a save that moved the end date later.',
    help: 'risk-acceptance',
  },
  focusExploited: {
    text: "Only the records here with a CVE from CISA's KEV catalog In NVD's range on their own software. Records with exploited CVEs but no work on this list are on the Vulnerabilities page.",
    help: 'where-to-focus',
  },
  focusDocumentation: {
    text: "The record's assessed Documentation, on every row; None and Basic show in the warning tone. No rule uses it.",
    help: 'where-to-focus',
  },
  focusObservability: {
    text: 'Observability None or Basic, shown only when a rule uses it (High or Critical records).',
    help: 'where-to-focus',
  },
  focusAssessment: {
    text: 'Documentation and, when a rule uses it, thin observability in one cell.',
    help: 'where-to-focus',
  },
  supportRoadmap: {
    text: 'Which support ends fall in this calendar quarter, the next three and later; software already past its end is in Where to focus. Services are one row each; platforms are grouped by their OS and orchestration software, counting only their own software.',
    help: 'support-roadmap',
  },
  roadmapQuarters: {
    text: 'Shows only the picked quarters, and only the rows with a support end in them; the counts follow. All shows every column.',
    help: 'support-roadmap',
  },
  focusKind: {
    text: 'Narrows Where to focus to platforms or services without changing the order; the counts and Show all follow it.',
    help: 'where-to-focus',
  },
  assessmentsKind: {
    text: 'Narrows Coverage and Records to platforms or services.',
  },
  assessmentsCoverage: {
    text: "Records counted by each rating's level for the search, Kind, team and criticality, Not assessed included. Each count opens Records filtered to that level.",
    help: 'assessments',
  },
  assessmentObservability: {
    text: 'The assessed Observability; None and Basic show in the warning tone, as Where to focus treats them as thin.',
    help: 'assessments',
  },
  assessmentDocumentation: {
    text: 'The assessed Documentation; None and Basic show in the warning tone.',
    help: 'assessments',
  },
  assessmentProficiency: {
    text: "The team's assessed skill on this record, one rating per record. It is never added up per team.",
    help: 'assessments',
  },
  assessmentSpof: {
    text: 'Single point of failure: Yes when one failure takes the record down. Where to focus does not use it.',
    help: 'assessments',
  },
  assessmentAssessed: {
    text: 'The date the record was last assessed, or Never. Sort by Assessed, oldest first, to find the ratings to look at again.',
    help: 'assessments',
  },
  workKind: {
    text: 'Narrows the table to platforms or services; Completed work by month keeps every record of the team.',
  },
  roadmapGlance: {
    text: 'Records with software past its support end today, then records whose support ends fall in this calendar quarter and each of the next three. A record counts once per tile; Past end opens Where to focus on Priorities, the others the Support roadmap at that quarter.',
    help: 'support-roadmap',
  },
  unplannedWork: {
    text: 'The share of resolved Jira tickets marked Unplanned in the latest three months, each ticket counted once, with the three months before. Counts only, never effort or staffing.',
    help: 'unplanned-work',
  },
  byTeam: {
    text: "Each team's records by their own support-ends status, and its unplanned tickets in the latest three months. A ticket on records of two teams counts for each, so the rows can add up to more than Unplanned work.",
    help: 'unplanned-work',
  },
  riskByCriticality: {
    text: 'Records counted by business criticality and by their own support-ends status, shaded as a risk matrix: red where critical records are past end, then orange and yellow, green where they are supported. Each count opens the list filtered to it.',
    help: 'statuses',
  },
  dataGaps: {
    text: "Missing data's counts for this team: product versions with no support dates, records with criticality or other dimensions Not assessed, and records with no Jira component.",
  },
  focusOldest: {
    text: 'The earliest support end among the record\'s findings, with the full months past it (or until it), as Support ends counts them.',
  },
  missingDates: {
    text: "Installations with no support end date, by product version, each counted once: the ones Summary counts as without support dates. Fix them in the product's Sources: Find sources when it has none, else check the source it names.",
  },
  missingCriticality: {
    text: "Business criticality is Not assessed, so Where to focus cannot tell whether a finding matters. Set it on the record's Assessment tab.",
  },
  missingDimensions: {
    text: 'High or Critical records with Observability, Documentation, Staff proficiency or Single point of failure Not assessed. Set them on the record\'s Assessment tab.',
  },
  missingJira: {
    text: "No Jira component, so no ticket is attributed to the record and its completed work reads as none. Set it on the record's Details tab.",
  },
  homeWork: {
    text: 'Jira tickets resolved in the last 12 calendar months, by work type, each counted once however many records it is attributed to. Counts only, never effort or staffing.',
  },
  customerFacing: {
    text: "Services marked customer-facing, most critical first, with their service software's support status and CVEs beside their host platforms'. The two are never combined: host software never counts against the service.",
    help: 'customer-facing',
  },
  internalFacing: {
    text: "Services with Customer-facing No, in the same columns and order as Customer-facing exposure. Services still Not assessed are in neither list.",
    help: 'customer-facing',
  },
  exposureServiceSupport: {
    text: "The worst support status among the versions this service's instances run, container contents included (an active line with no end date announced counts as no risk), and how many versions have it. The versions are in the hover; the host platforms' software is never counted here.",
    help: 'customer-facing',
  },
  exposureOwnCves: {
    text: "Kept CVEs In NVD's range for the versions this service's software runs, each once, with the exploited (KEV) count after the triangle; an operating system (a container build's distro) is left out and named in the hover. Can't tell is in the hover, not the count; each count opens the Vulnerabilities page for the service.",
    help: 'customer-facing',
  },
  exposureHostCves: {
    text: "Kept CVEs In NVD's range on the own software of the platforms this service runs on, each once; never added to the service software's CVEs. In range is a lead to check: distro packages often carry a fix without changing the version.",
    help: 'customer-facing',
  },
  customerFacingHosts: {
    text: "The platforms this service's instances run on that have software past its support end, of all its hosts. Shown beside the service software's status, never added to it.",
    help: 'customer-facing',
  },
  missingBaseImageDistro: {
    text: 'Builds services run with no content marked as the distro, such as a floating -slim tag whose distro TPS cannot see without pulling the image. Record the distro on the build in the Catalog, or pin the codename (-slim-bookworm).',
    help: 'image-distro',
  },
  missingKeptEvidence: {
    text: "A source failed in the last refresh that covered the product, so its older evidence is kept and the report still reads it. Refresh the product's evidence again, or fix its source in the Catalog.",
    help: 'read-dates',
  },
  missingCustomerFacing: {
    text: "Customer-facing is Not assessed, so Summary's Customer-facing exposure cannot list the service. Set it on the service's Details tab.",
  },
  software: {
    text: 'Software by support-ends status, each product counted once at its most-at-risk installation (for a service, across its instances). Expand the row for each product.',
    help: 'statuses',
  },
  host: { text: 'Hosting platform of the instance. Platform risk is never inherited from services.' },
  sharedProfile: {
    text: 'Changing the software set changes each of these instances.',
    help: 'software-sets',
  },
  tickets: {
    text: 'Completed Jira tickets, each counted once. Shared tickets have no instance attribution and are not multiplied across instances.',
  },
  workMix: { text: 'Share of tickets by work type (Feature, Maintenance, Unplanned).' },
  participants: {
    text: 'Distinct people recorded as Assignee or Implementor, counted once per ticket. Participation is not proficiency, labor or capacity.',
  },
  drivers: { text: 'Ticket counts by Jira driver.' },
  installCount: { text: 'Number of installations of this product across platforms and service instances.' },
  catalogBuilds: {
    text: "Builds recorded on the image's Builds tab. Each copy of an overwritten tag, told apart by its digest, counts once.",
    help: 'image-builds',
  },
  catalogVersions: {
    text: "Chart versions recorded on the chart's Versions tab, each with the image builds it deploys.",
    help: 'chart-builds',
  },
  catalogComesFrom: {
    text: 'External: pulled or published upstream, so TPS checks upstream for newer versions. Custom: built by your team, so its newest is your own newest in the Catalog.',
    help: 'image-builds',
  },
  softwareSection: {
    text: 'Products of this kind matching the filters, on every page. Rows keep their risk order within the section.',
  },
  imageContents: {
    text: 'The products inside this build, each with its own support evidence. The image is the upgrade unit; its support comes from them.',
    help: 'images-on-software',
  },
  inImage: {
    text: 'Installed inside this image, which carries its upgrade.',
    help: 'images-on-software',
  },
  supportFrom: {
    text: "The product inside the image that sets its Lifecycle and Support ends: the earliest end in the worst band, or the first with no date when Unknown.",
    help: 'images-on-software',
  },
  deprecatedChart: {
    text: "Artifact Hub lists this chart as deprecated by its publisher, a fact that changes neither Lifecycle nor Support ends. Opens the chart's Artifact Hub page.",
  },
  // D-89: the Vulnerabilities page.
  vulnRunsOn: { text: 'The services and platforms that run the product, its contents of images and charts included. The names are in the hover.' },
  vulnAdvisories: {
    text: "CVEs NVD matches to the product's CPE, published in the last 12 months and rated High or Critical, plus any in CISA's KEV catalog. Not yet scored counts the others in the window that NVD has no CVSS v3 or v4 score for.",
    help: 'vulnerabilities',
  },
  vulnHighest: {
    text: 'The highest CVSS v4.0 or v3.x base score among the CVEs kept, from NVD or the CVE Numbering Authority, with its severity word.',
    help: 'vulnerabilities',
  },
  vulnExploited: {
    text: "CVEs in CISA's Known Exploited Vulnerabilities catalog: exploitation is known, not only possible. They are kept whatever their age or score.",
    help: 'vulnerabilities',
  },
  vulnNewest: { text: 'The publication date of the newest CVE kept.' },
  vulnLastRead: {
    text: 'When NVD was last read cleanly for this product. A failed read keeps the CVEs from the read before.',
  },
  vulnEpss: {
    text: "FIRST's EPSS: the probability the CVE is exploited in the next 30 days, and its percentile among all CVEs.",
    help: 'vulnerabilities',
  },
  vulnAffected: {
    text: "NVD's affected version ranges for the product, as text. Where you run it compares each of your versions with them.",
    help: 'vulnerabilities',
  },
  // D-90: each version you run against NVD's ranges.
  vulnYourVersions: {
    text: "How many places that run the product have a version in NVD's range of a CVE shown, and how many CVEs are outside the range everywhere. In range is a lead to check, not proof: distro packages often carry a fix without changing the version.",
    help: 'vulnerabilities',
  },
  vulnWhere: {
    text: "Each service or platform that runs the product, its version, and whether it is In NVD's range, Outside NVD's range, or Can't tell (the reason is in the hover). An overwritten tag uses the version read from the image.",
    help: 'vulnerabilities',
  },
  vulnShowOutside: {
    text: "Adds the CVEs whose ranges in NVD leave out every version you run. NVD's ranges can be wrong or incomplete.",
    help: 'vulnerabilities',
  },
  vulnKevOutside: {
    text: "A CVE in CISA's KEV catalog whose ranges in NVD leave out every version you run. It is hidden like the rest; Show outside range lists it.",
    help: 'vulnerabilities',
  },
  vulnNotChecked: {
    text: 'Software that runs here but has no CPE, so NVD was never asked. Not checked never means no vulnerabilities.',
    help: 'vulnerabilities',
  },
  vulnCpe: {
    text: "The vendor and product NVD files this software's CVEs under, such as isc:bind. Find searches NVD's CPE dictionary by the name; nothing is set until you pick one.",
    help: 'vulnerabilities',
  },
} as const satisfies Record<string, Tip>
