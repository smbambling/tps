---
paths:
  - "backend/src/tps/**"
  - "tests/backend/**"
---
# Domain Invariants

## Evidence dimensions stay separate
- **Lifecycle status:**
  - Values: Supported / Maintenance / Extended / EOL / Unknown, taken from upstream evidence.
  - An available update never proves EOL or a vulnerability.
- **Support-ends band (dates only):**
  - Red: the support end is before the assessment date.
  - Amber: from the assessment date up to and including +6 calendar months.
  - Green: later than that.
  - No end yet (`open`, D-79): the lifecycle evidence says the line is supported with no end date, it isn't stale, and no other rule gives a date. Not Unknown (never on Unknown cards, Support unknown or findings), never on the Support roadmap; severity Red → Amber → Gray → No end yet → Green.
  - Gray: no usable date, or stale chart context.
  - A custom chart's row shows its images' rollup (D-78) for display only: never a finding, a card or a rollup band.
- **K3s/RKE2:** use the earlier of the vendor/official date and the N/N−1/N−2 date, and record which rule applied.
- **Version currency:**
  - Amber: confirmed newer stable release: in the installed line when that line is maintained, else the newest overall (D-39, decided in `domain/currency.py`, never from release age).
  - Green: current.
  - Gray: unknown or incomplete.
  - Age alone never makes a version Red.
  - What counts as an update (D-80): a row with a newer release in its installed line (Same release line) or a newer line (Newer release line, the arrow leaving the line or the grey parentheses, so `8.10 (10.3)` counts), set in `domain/` (`currency.update_lines`, `images.update_lines`, `build_upgrades.update_lines`), counted once. Contents that come with their image or a custom build's base, an image whose update comes with a custom chart's, and Gray rows have neither. Never call a same-line update a patch or security release.
- **Assessments:**
  - Each dimension has its own scale, defaulting to "Not assessed".
  - Never default to false or 0.
  - Proficiency is a single team-level rating.
- **Vulnerabilities (D-89):** their own dimension in `domain/vulnerabilities.py`. Never an input to lifecycle, Support ends, currency, Updates available, bands, findings, order, Where to focus's rules or cards; an update is never called a security release. D-91's exceptions (display only): Summary's exposure panels show per-service counts (`vulnerabilities.counts`: CVEs In NVD's range on the service's own installations, or on its hosts' own installations, each CVE once, the KEV ones apart; Can't tell never counted; no CPE is "not checked", never read "Not read yet"; never a combined own + host number; D-95: a service's counts leave out products marked Operating system, reported in `os_left_out` with the backend's note, hosts and platforms keep theirs, and Exploited in range follows), computed when read from the stored reads and the snapshot's versions, never stored in the snapshot; the page's `where` narrows to one service, platform or a service's hosts. Where to focus (M80) shows each row's counts on its own software only (a service its instances, a platform its own layers; a fold its first platform's, and platforms fold only when their counts agree), the Exploited in range narrowing (`focus_exploited`: a KEV CVE In range on its own software, with one rule chip) and the data gaps line's "N products not checked" (`not_checked_count`, not a Missing data gap); none of it changes a row's order, group or rule. D-90: each installation's version (an overwritten tag's read version when TPS has one) is compared with the kept CVE's stored NVD matches when the page is read: In NVD's range, Outside NVD's range or Can't tell (never guessed: a less precise version, all versions, an update/edition/target entry that matches, unparseable or missing, records without stored ranges); an OS's exact version names its major line; shown are In range or Can't tell, Outside behind Show outside range, a KEV CVE outside still noted on its row; never "affected", "safe", "fixed" or "patched". Kept: 12 months, High or Critical (highest CVSS v4.0/v3.x from NVD or the CNA), KEV always; only CVEs where NVD marks the product itself vulnerable (not merely the platform underneath); unscored non-KEV CVEs in the window are counted, never kept. A product's CVEs are replaced only on a clean read; unmapped products are Not checked, never "no vulnerabilities".
- **Risk acceptance (D-96):** a team's decision, never evidence, in `domain/acceptances.py`. Never an input to a finding, band, Lifecycle, Support ends, currency, rollup, Where to focus's rules, groups, order or folds, Exploited in range, or any count; never hides a finding; never on Summary. Covers Support findings and Likely unsupported versions only (no CVEs, no assessment gaps). A covered finding's key is record, finding type and release line (`lifecycle_line`), never the finding code; new findings never join by themselves. States Active / Ended / Closed and No longer needed are computed from the snapshot when read, never stored. Every edit is preview → save with a revision check and keeps the previous version in the history.
- **Platform risk:** never inherited from the services hosted on the platform. Layered OS and software layers keep their own evidence.
- **Jira:**
  - Store tickets individually.
  - Deduplicate tickets and participants per ticket.
  - Attribute a ticket to an instance when possible; otherwise it stays shared and is never multiplied.
  - Keep the feature, maintenance, and unplanned counts separate.
  - Never derive staffing, capacity, or effort.

## Identity & removal
- IDs:
  - Generated from the name, plus a platform-category suffix.
  - Editable until the first save, then locked.
  - Changing an ID never renames the Jira component.
- Deleting a team sets its platforms/services to `unassigned`.
- Deleting a platform that any instance still references is blocked.
- Deleting a record never deletes Jira tickets or catalog products.
- Editing a shared component profile requires an explicit choice between "all instances" (with an impact warning) and "only this instance" (clone the profile).

## Helm
- Discovery is read-only and uses the exact chart: the archive and its packaged subcharts, plus optional imported values or manifests.
  - Never run templates or hooks, and never contact clusters.
  - Discard uploaded documents after parsing.
- Adding a chart installation creates no installations and never links existing ones automatically.
- Track the provenance of each version: `manual`, `chart-default`, `helm-values`, or `helm-manifest` (and `image-tag` for base image contents read from a tag, D-70; `image-config` for a version read from an overwritten tag's build steps, D-84).
- A chart's images come from its catalog chart version (D-76): changing the version changes them, and a kept override prompts a check (`chart_override_check`).
- An overwritten tag (D-84): a tag less precise than a content it prefixes is that content's line; with no more precise tag listed, its build steps are read once per digest (`domain/image_config.py`, `image_tags.needs_config_read`). A newer reading is the build's same-line update (`ships`), counted once; an older one a note; never a finding, band or lifecycle rule. TPS never pulls, builds or runs an image.
- A build's distro (D-85): a tag naming no distro release reads it from the official-images list (no request), else from the build steps in D-84's reading, one read per tag and digest (`image_tags.needs_distro_read` merged in `image_config.config_reads`); the steps win; a reading is a suggestion only when the build's digest is none or the reading's, else a note; a marked distro that differs is a note ("You recorded Debian 12; the tag now ships Debian 13."). Distro reads run last within Docker Hub's reserve; a deferred one is never a failure. Never a finding, band or count; TPS never changes a marked distro.
- Copies of a tag (D-86): a repeated tag is one build per digest, every copy with a distinct digest (else blocking); a reference with no digest runs the copy listed first (a warning when a tag starts repeating), an unknown digest blocks, a unique tag ignores a reference's digest. The reading is compared per copy; the image counts once; Refresh reads a tag once per current digest. Read from image (`POST /images/read`) reads one tag now and stores nothing, and never fills a digest another copy holds. A digest is stored bare (`clean_digest`). An older copy's digest comes from the user's host (the editor's commands); TPS never runs them.
- A custom chart's images compare as a container's build does (D-78): registry tags or the team's builds, never the chart's newest version; an external chart's follow the chart (D-34).
- Manual overrides persist.
