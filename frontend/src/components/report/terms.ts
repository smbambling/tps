/**
 * Terms and abbreviations (D-50): the help page's glossary, written for users from
 * docs/GLOSSARY.md (a test checks every term is there). Each has an anchor
 * (`/help#term-<id>`) so labels and tooltips can link to it. Words only: nothing here is
 * computed.
 */

export interface Term {
  id: string
  term: string
  /** An abbreviation's full name; `<Abbr>` shows it. */
  full?: string
  text: string
}

export const ABBREVIATIONS = [
  { id: 'eol', term: 'EOL', full: 'End of life', text: 'Upstream support has ended for the version. The EOL status means the support end date is before the assessment date.' },
  { id: 'obom', term: 'OBOM', full: 'Operational bill of materials', text: "A service's instances, the platform each runs on, the host's own software and the instance's software, with versions. The service page lists it; host software is there for completeness and never counts toward the service." },
  { id: 'sbom', term: 'SBOM', full: 'Software bill of materials', text: 'The modules inside one application. An OBOM is its operational counterpart: what runs where.' },
  { id: 'os', term: 'OS', full: 'Operating system', text: "A layered platform's base layer, such as RHEL. Platforms sort their OS layer first." },
  { id: 'vm', term: 'VM', full: 'Virtual machine', text: 'A platform category; its ID ends in -vm.' },
  { id: 'k3s', term: 'K3s', full: 'K3s, a lightweight Kubernetes distribution', text: 'Its versions carry a +k3sN revision. Support ends at the earlier of the vendor date and the N−2 rule date.' },
  { id: 'rke2', term: 'RKE2', full: 'Rancher Kubernetes Engine 2', text: 'Its versions carry a +rke2rN revision; support dates follow the same rule as K3s.' },
  { id: 'rgs', term: 'RGS', full: 'Rancher Government Solutions', text: 'Publishes the support tables TPS reads for Rancher products.' },
  { id: 'oci', term: 'OCI', full: 'Open Container Initiative', text: 'A registry format some Helm charts are published in. TPS reads such a chart from an uploaded archive or from Artifact Hub.' },
  { id: 'csv', term: 'CSV', full: 'Comma-separated values', text: 'The file format of a Jira export, uploaded on the Jira import page.' },
  { id: 'jql', term: 'JQL', full: 'Jira Query Language', text: 'The search language of Jira. The Jira import page writes every query TPS needs.' },
  { id: 'spof', term: 'SPOF', full: 'Single point of failure', text: 'An assessment dimension: Yes when one failure takes the record down. It is on the record\'s Assessment tab; Where to focus does not use it.' },
  { id: 'cve', term: 'CVE', full: 'Common Vulnerabilities and Exposures', text: 'The public ID of a known vulnerability, such as CVE-2026-3593. The Vulnerabilities page links each to its NVD page.' },
  { id: 'cvss', term: 'CVSS', full: 'Common Vulnerability Scoring System', text: 'A 0 to 10 base score with a severity word: Low, Medium, High (7.0) or Critical (9.0). TPS shows the highest v4.0 or v3.x score NVD records.' },
  { id: 'cpe', term: 'CPE', full: 'Common Platform Enumeration', text: "NVD's name for a vendor and product, such as isc:bind. A catalog product's Sources tab sets it; vulnerabilities are read for it." },
  { id: 'nvd', term: 'NVD', full: 'National Vulnerability Database', text: "NIST's database of CVEs with their scores and affected versions, where TPS reads vulnerabilities from." },
  { id: 'kev', term: 'KEV', full: 'Known Exploited Vulnerabilities', text: "CISA's catalog of CVEs exploited in the wild, with the date each was added and a due date. Exploited counts them." },
  { id: 'epss', term: 'EPSS', full: 'Exploit Prediction Scoring System', text: "FIRST's probability that a CVE is exploited in the next 30 days, with its percentile." },
  { id: 'n-2', term: 'N−2', full: 'The newest minor version and the two before it', text: 'The Kubernetes support window K3s and RKE2 follow: a minor line loses support when a third newer one ships.' },
] as const satisfies readonly Term[]

export const TERMS = [
  { id: 'risk-acceptance', term: 'Risk acceptance', text: "A team's recorded decision to accept one or more Support findings or Likely unsupported versions until a date, with a reason. It never changes a finding, a rule, Where to focus's order or any count, and never hides a finding." },
  { id: 'accepted-until', term: 'Accepted until', text: "A risk acceptance's end date, after the assessment date when saved. Where to focus's chip reads \"Accepted until 2027-06-30\" while it is Active." },
  { id: 'acceptance-ended', term: 'Ended (acceptance)', text: 'A risk acceptance whose end date has passed while a finding it covers is still there. Where to focus reads "Acceptance ended …" in the warning tone; there are no reminders.' },
  { id: 'no-longer-needed', term: 'No longer needed', text: 'A finding an acceptance covered that the report no longer has, after an upgrade or a removal. An acceptance with every finding No longer needed is Closed.' },
  { id: 'platform', term: 'Platform', text: 'A host, cluster, appliance or external platform that software and services run on. Its risk is never inherited from the services it hosts.' },
  { id: 'layered-platform', term: 'Layered platform', text: 'A platform whose OS and software layers are separate, such as RHEL with K3s. Each layer keeps its own evidence.' },
  { id: 'integrated-platform', term: 'Integrated platform', text: 'A platform built on one suite, such as OpenShift. It does not expand into repeated rows.' },
  { id: 'base-image', term: 'Base image', text: 'An image another is built from, such as python:3.12.16-slim: a custom build\'s base build. It has no support dates of its own: its support end is the earliest of the products inside it.' },
  { id: 'image-build', term: 'Build', text: 'One tag of a catalog container image. An external build records what it contains; a custom build its base build and the software the team adds.' },
  { id: 'external-image', term: 'External image', text: 'A container image pulled from a registry such as Docker Hub or Quay; TPS checks there for newer tags.' },
  { id: 'custom-image', term: 'Custom image', text: 'A container image the team builds, such as arin-irrd4. The team records its builds; TPS never asks a registry.' },
  { id: 'overwritten-tag', term: 'Overwritten tag', text: "A tag the publisher moves to every new release in its line, such as bind9 9.18. TPS reads the image's build steps to say what a re-pull ships, such as bind9 9.18.50." },
  { id: 'local-host', term: 'Local host', text: 'A platform for where tool images run, such as a workstation or a CI runner. It hosts services as any platform does and needs no OS or orchestration layer.' },
  { id: 'base-build', term: 'Base build', text: 'The build a custom build starts from, such as python:3.12.16-slim. Its contents come with it, never copied.' },
  { id: 'build-stage', term: 'Build stage', text: 'A build a custom build uses only to compile what ships, from the Dockerfile\'s other FROM lines. Its contents never ship with the build.' },
  { id: 'service', term: 'Service', text: 'A collection of software that provides something a user interacts with.' },
  { id: 'instance', term: 'Instance', text: 'One installation of a service on a host platform, with its own versions and one environment.' },
  { id: 'environment', term: 'Environment', text: 'Where an instance sits in the release path, such as production, picked from the list in Settings.' },
  { id: 'software-product', term: 'Software product', text: 'A catalog entry: a name, purpose and evidence sources. It never holds an installed version.' },
  { id: 'installation', term: 'Installation', text: 'One installed copy of a product on a platform or instance, with its recorded version.' },
  { id: 'software-set', term: 'Software set', text: 'The software, versions and Helm charts an instance runs. Instances with the same versions share one set.' },
  { id: 'chart-installation', term: 'Chart installation', text: 'A Helm release in a software set. It owns only the components chosen for it.' },
  { id: 'helm-release', term: 'Helm release', text: 'A chart installation\'s release name and namespace on its platform. The same name and namespace twice on one platform can\'t be saved.' },
  { id: 'container', term: 'Container', text: 'A container a software set runs: a name, such as irrd or postgres, and a catalog build. A set can run several, and an instance can run its own build of each.' },
  { id: 'read-compose-file', term: 'Read a compose file', text: 'Lists each service of a pasted or uploaded docker-compose.yml as a container to tick, its image matched to the catalog. Nothing is pulled or run, and the text is not kept.' },
  { id: 'custom-chart', term: 'Custom chart', text: 'A Helm chart with no release source in the catalog. Its software compares with its own upstream releases.' },
  { id: 'version-provenance', term: 'Version provenance', text: 'Where a recorded version came from: chart default, imported values or manifest, a base image tag, or entered by hand. Imported configuration or a tag does not prove what is running.' },
  { id: 'entered-by-hand', term: 'Entered by hand', text: 'A version typed in, kept when the chart changes. Changing the chart version asks to check it.' },
  { id: 'stale-chart-context', term: 'Stale chart context', text: "Versions discovered from a chart whose version or repository has since changed. They count as Unknown until rediscovered." },
  { id: 'lifecycle-status', term: 'Lifecycle status', text: 'The upstream support phase: Supported, Maintenance, Extended, EOL or Unknown. Separate from Support ends.' },
  { id: 'support-ends', term: 'Support ends', text: 'The support end date and its status: EOL, Ends soon (within 6 calendar months), Supported or Unknown.' },
  { id: 'extended-support', term: 'Extended support', text: 'A paid window after normal support. It counts only when the catalog marks it purchased.' },
  { id: 'version-currency', term: 'Version currency', text: 'Whether a newer stable release exists. An update never means EOL or a vulnerability.' },
  { id: 'maintained-line', term: 'Maintained line', text: 'An installed release line that still gets releases; its updates stay in the line.' },
  { id: 'same-release-line', term: 'Same release line', text: 'Part of Updates available: a newer release, tag or build exists in the installed release line, as in 4.2.7 → 4.2.9.' },
  { id: 'newer-release-line', term: 'Newer release line', text: 'Part of Updates available: a newer release line than the installed one exists, as in 8.10 (10.3). One with both counts in each part.' },
  { id: 'chart-upgrade', term: 'Chart upgrade', text: "For software a Helm chart installs, the version the chart's newest stable release brings. It is that software's update." },
  { id: 'no-end-yet', term: 'No end yet', text: 'A support-ends status: the source says the line is still supported and names no end date, such as endoflife.date for nginx 1.30. It is not Unknown and never a finding, but no runway is known.' },
  { id: 'release-line-activity', term: 'Release line activity', text: 'With no lifecycle evidence: Quiet line after 6 months with no release in the line, Likely unsupported after 12, when a newer line exists. Inferred facts, never a status.' },
  { id: 'findings', term: 'Findings', text: "An installation's most severe lifecycle fact: Support ended, EOL, Support ends within 6 months, or Extended." },
  { id: 'summary', term: 'Summary', text: 'The first report page: how exposed the portfolio is, and when it gets worse.' },
  { id: 'priorities', term: 'Priorities', text: 'The report page for what to fix first, and how: data gaps, the Support roadmap, then Where to focus.' },
  { id: 'support-roadmap', term: 'Support roadmap', text: 'On Priorities: what is past its support end today and which support ends fall in this calendar quarter and the next three, per service and per group of platforms. Dates and counts only.' },
  { id: 'roadmap-at-a-glance', term: 'Roadmap at a glance', text: "Summary's tiles: records with software past end, then records with a support end in this quarter, each of the next three, and later." },
  { id: 'operating-system', term: 'Operating system', text: 'A catalog flag for an OS or distro, such as RHEL, Debian or Alpine. Pickers offer it first for a platform\'s operating system and a base image\'s distro.' },
  { id: 'orchestration', term: 'Orchestration', text: 'A catalog flag for software that runs containers on a platform, such as OpenShift, Docker or K3s. The Support roadmap groups platforms by it, as by their OS.' },
  { id: 'customer-facing', term: 'Customer-facing', text: "A service field: Yes, No or Not assessed. Summary's Customer-facing exposure lists the services marked Yes, their own software beside their hosts', never combined." },
  { id: 'internal-facing-exposure', term: 'Internal-facing exposure', text: "Summary's panel for services with Customer-facing No, in the same columns as Customer-facing exposure, CVE counts included." },
  { id: 'risk-by-criticality', term: 'Risk by criticality', text: "Summary's count of records by business criticality and support-ends status." },
  { id: 'where-to-focus', term: 'Where to focus', text: "Priorities' rule-based suggestions, each citing its facts. Never effort or staffing." },
  { id: 'missing-data', term: 'Missing data', text: 'What the report lacks, each gap with a link to its fix. An Unknown that comes from a gap is missing data, not a risk.' },
  { id: 'kept-from', term: 'Kept from', text: "Evidence a product kept because its source failed in the last refresh that covered it. The Catalog's Last refresh shows the date it was read, and Missing data lists it." },
  { id: 'read-dates', term: 'Read dates', text: "Summary's header names when evidence, vulnerabilities and Jira tickets were last read. They are facts only: no age limit, and no band or count changes with them." },
  { id: 'jira-component', term: 'Jira component', text: 'The Jira component that links tickets to a platform or service. A ticket with a service and its host platform component counts for that instance.' },
  { id: 'jira-projects', term: 'Jira projects', text: "The project keys the Jira import page's queries search, set in Settings. A ticket's project never sets its work type." },
  { id: 'jira-work-type', term: 'Jira work type', text: 'Feature, Maintenance or Unplanned, from the Operations Portfolio Work Type field.' },
  { id: 'jira-drivers', term: 'Jira drivers', text: 'Why the work was done, from the Operations Portfolio Drivers field. The list is edited in Settings.' },
  { id: 'advisory', term: 'Advisory', text: "A CVE kept for a product on the Vulnerabilities page: published in the last 12 months and rated High or Critical, or in CISA's KEV catalog. Product-level: it does not say the version you run is affected." },
  { id: 'not-checked', term: 'Not checked', text: 'Software that runs but has no CPE, so NVD was never asked. Never the same as no vulnerabilities.' },
  { id: 'not-yet-scored', term: 'Not yet scored', text: 'CVEs in the window that NVD has no CVSS v3 or v4 score for yet, outside KEV. Counted, not kept.' },
  { id: 'participation', term: 'Participation', text: 'Who was assignee or implementor on a ticket, each person once per ticket. Never proficiency, labour or capacity.' },
] as const satisfies readonly Term[]

export type AbbreviationId = (typeof ABBREVIATIONS)[number]['id']
export type TermId = AbbreviationId | (typeof TERMS)[number]['id']

export const termAnchor = (id: TermId) => `term-${id}`
export const termHref = (id: TermId) => `/help#${termAnchor(id)}`

const BY_ID: Record<string, Term> = Object.fromEntries([...ABBREVIATIONS, ...TERMS].map((t) => [t.id, t]))
export const abbreviation = (id: AbbreviationId): Term => BY_ID[id]
