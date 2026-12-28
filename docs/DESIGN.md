# TPS design direction (D-30)

How TPS looks and behaves. `.claude/rules/ui-design-system.md` is the short, always-loaded version; this file is the full reference. Where a rule here conflicts with `docs/SPEC.md` or accessibility, those win.

Reference mockups: the "TPS design directions" canvas (private to the owner): https://claude.ai/artifact/FkpRZHv1KairRYHETqg29E. The bottom two rows show the chosen direction.

## 1. Principles
- **An operations tool, not a marketing site.** Dense, calm and scannable. Every element earns its place: no decoration, filler copy or invented metrics.
- **Facts first.** Show numbers the backend computed (D-14), each with what it rests on. Never add charts or badges just to fill space.
- **One pattern per job.** Familiar tables, forms, tabs and menus. If a change breaks a familiar pattern, name the user need that justifies it or keep the pattern.
- **Guided to create, direct to edit.** New records get short steps; existing records are edited in place.
- **Colour is never the only signal.** Every status pairs colour with a shape or icon and a word.

## 2. Tokens
Use these names as Tailwind theme variables (shadcn CSS variables). Paired `-content` colours are the text on that background. Never hard-code hex values in components.

### Colour (light; dark comes later from the same names)
| Token | Value | Use |
|---|---|---|
| `background` | `#F5F6F8` | page background |
| `surface` | `#FFFFFF` | tables, forms, cards |
| `surface-muted` | `#FAFBFC` | table headers, collapsed sections |
| `sidebar` | `#EEF0F3` | sidebar background |
| `border` | `#E6E8EC` | dividers, card borders |
| `border-strong` | `#D0D5DD` | inputs, secondary buttons |
| `text` | `#111827` | body text |
| `text-muted` | `#5B6474` | secondary text (passes 4.5:1 on white) |
| `primary` / `primary-content` | `#2F5BEA` / `#FFFFFF` | primary actions, links, update arrows, focus ring |
| `primary-subtle` | `#EEF2FF` | selected chip, selected row |
| `error` / `error-subtle` | `#B42318` / `#FEF3F2` | EOL, failed, destructive |
| `warning` / `warning-subtle` | `#B54708` / `#FFFAEB` | ends within 6 months, suggestion, unsaved dot |
| `success` / `success-subtle` | `#067647` / `#ECFDF3` | supported, OK |
| `neutral` / `neutral-subtle` | `#475467` / `#F2F4F7` | unknown, not tracked, no source |

- **Dark mode (later):** the same token names with a true dark base (`#0F172A` background, `#1E293B` surface). No blue-black gradients, no glow. The user's theme choice beats the system setting.
- The primary colour is never a status colour, and status colours are never decoration.

### Status set (one component, used everywhere)
| Status | Colour | Shape | Word |
|---|---|---|---|
| Past end of support | error | octagon | EOL |
| Ends within 6 months | warning | triangle | Ends soon |
| Supported | success | filled circle | Supported |
| Unknown / not tracked | neutral | dashed circle | Unknown / Not tracked |
| Newer release | primary | arrow (`4.2.7 → 4.2.9`), newest overall in grey parentheses (`(4.5.6)`, D-39) | inline in the version |
| Release line likely unsupported (inferred, D-36; charts and chart-owned components too, D-44) | warning | outlined diamond | Likely unsupported, beside Unknown only |

A Quiet line (D-36) is a neutral bordered chip with the backend's text ("4.2 line: no release in 9 months"), no shape, on record pages only (D-49). Rollup rows show "N updates" (D-37), with each update listed on hover or focus.

Status icons are inline SVG in a badge (6px radius, subtle fill, 12px text). No `::before` dots.

### Type
- **Typeface:** IBM Plex Sans for UI, IBM Plex Mono for versions, IDs, dates and counts. One family, no serif.
- **Scale:** 12 (labels, meta), 13 (dense table text, chips), 14 (body), 16 (section headings), 20 (sub-page titles), 26 (page title). Weights 400, 500 and 600 only.
- All numbers use `tabular-nums`. Uppercase with letter spacing only for genuinely categorical labels, never as section eyebrows.

### Space, shape, depth, motion
- **Spacing:** 4 / 8 / 12 / 16 / 24 / 32 px only. Page padding 24–32 px. Dense table rows 40 px, header 34 px.
- **Radius:** buttons and inputs 8 px; chips and badges 6 px; cards and panels 8 px. Never pills or 20 px+ corners.
- **Borders:** 1 px solid `border`. No thick, decorative or gradient borders.
- **Shadows:** none by default. Raised (selected tab, segmented control) `0 1px 2px rgba(16,24,40,.08)`; menus and dialogs at most `0 2px 8px rgba(0,0,0,.08)`.
- **Focus:** `outline: 2px solid var(--primary)` with a 2 px offset, on every interactive element.
- **Motion:** 150 ms ease-out, opacity or colour only. Dialogs fade; menus appear without entrance animation. Nothing moves under `prefers-reduced-motion`.

## 3. Layout and navigation
- **Two areas:** a **Reports | Manage** switch at the top of the sidebar. The sidebar lists only the current area's pages.
  - Report: Summary, Priorities, Completed work, then a 1 px rule, then Platforms, Services, Software (D-47, D-53; the Service matrix was retired in D-45). A record's page keeps its list's item current (a product's page: Software).
  - Manage: Inventory, Catalog, Jira import, Missing data (D-48).
  - Read-only roles (later) simply don't see Manage.
- **Sidebar:** fixed 240 px, solid `sidebar` background, 1 px right border, no floating shell. At the top: the mark, "TPS" and a muted second line "Technology Portfolio & Strategy" (the browser tab names the page, "Summary | TPS"; before a page loads it reads "TPS: Technology Portfolio & Strategy"). Inactive items in `text-muted`; the current item on `surface` with a raised shadow. No nav badges unless they carry real data.
- **Sidebar footer (both areas):** evidence status (dot plus "Evidence 2026-12-24 21:09"), Refresh evidence, and a Settings icon button. Settings holds Teams, Environments (the list instances pick from, with In use and Replace with…, D-43), Jira projects (keys with a label, custom field IDs under Advanced, D-50) and Jira drivers; each section has an anchor (`#environments`, `#jira-projects`, `#jira-drivers`).
- **⌘K** searches platforms, services and products, offers the report pages (Summary, Priorities, Completed work) once something is typed, and offers create actions ("New product").
- **Crossing areas:** detail pages have **Edit** (opens Manage); editors have **View in report**. A report row with no source gets **Add source**, which opens the product at its sources step.
- **Page template:** back link (sub-pages), title, one optional line only when it adds information (for example the assessment date), primary action at top right, then toolbar, then content. No hero sections.
- **Report page layouts (D-41):** each block lives in one place.
  - **Summary (D-46, D-53, the leadership view):** title and assessment date; toolbar ("+ Filter" with Team, active filter chip, Clear all); then, top to bottom, each a bordered panel (`components/report/home.tsx`, 16 px heading with an info hover, a muted line or link at the right):
    - **Risk by criticality** (3/5 of the row from 1024) beside **Customer-facing exposure** (2/5); stacked below 1024. Risk: a fixed table, Criticality then EOL, Ends soon, Supported, Unknown (plain text heads, no band shapes), counts right-aligned in mono; EOL and Ends soon counts semibold in their tone, other counts in text colour, zeros muted and never links; each count links to its list (as the summary line chooses Platforms or Services) filtered to the band, the criticality and the team, its accessible name "2 Critical EOL: 1 platform, 1 service". Under it, only when any record is Not assessed: "Not assessed records are left out of Where to focus. Assess them on Missing data". Customer-facing exposure (M35): "2 of 3 services" at the right; a fixed table, Service (40%: name link to the service page, then its criticality in 12 px muted), Own software (the service's band shape and "2 EOL" in its tone, Supported and Unknown in text colour), Host platforms (head with an info hover; "1 of 2 EOL" in the error tone with the octagon, "0 of 2 EOL" muted, "No instances" muted). Each status cell is a focusable hover (CellTip) naming the versions: "EOL: PostgreSQL 9.0 ended 2015-10-08. Unknown: IRRd 4.2, no date." and "a-vm: nothing past end. b-vm: CentOS 7.9 ended 2024-06-30." (hosts by name) Never a combined status. No service marked: one muted line "No service is marked customer-facing; 2 of 3 services are Not assessed. Set it on each service's Details tab." with Open Services.
    - **Roadmap at a glance (M32, `components/report/roadmap.tsx`):** above Risk by criticality, a panel with "Support roadmap on Priorities" at the right; six tiles in one row (three a row below a 42rem container), in order Past end, the roadmap's four quarters, then "2028+". A tile: its label in mono 12 px muted, the earliest version's band shape and the record count in mono 20 px semibold (error or warning tone; a zero muted with no shape) with "records", then one truncated muted line ("2 versions" for Past end, "OpenShift 4.20, Apr 21 and 2 more" for a quarter, "No support ends"). Past end with records has an `error-subtle` fill. Each tile is a link: Past end to Where to focus on Priorities (`/priorities?team_id=…&focus_kind=…#where-to-focus`, D-56), the others to `/priorities?team_id=…&roadmap_quarters=2027-Q2#support-roadmap` (D-62: their column picked; the panel link `roadmap_quarters=` for All), its accessible name "Q2 2027: 1 record (1 platform, 0 services). OpenShift 4.20, Apr 21".
    - **Unplanned work (M34):** beside Roadmap at a glance from 1024 (a 15rem column; stacked below), a panel with an info hover; its body one link to Completed work for the team (`/work?team_id=…&q=&work_type=all`): the latest group's share in mono 24 px semibold, text colour (no tone), "5 of 17 tickets, Oct–Dec 2026" muted, then "Jul–Sep 2026: 19% (3 of 16)" (or "no tickets") in 12 px muted, then "Completed work" in primary; its accessible name gives both groups. No tickets in either group: "No tickets resolved Jul–Dec 2026." with Import from Jira.
    - **By team (M34):** a full-width panel under them, "N teams" at the right (none when a team is chosen): a fixed table, Team (name link to Priorities for the team, its accessible name "Ops: 8 records, 7 EOL, 1 Ends soon. Priorities"), Records, EOL, Ends soon (plain text heads, no band shapes; counts right-aligned in mono, EOL and Ends soon semibold in their tone, zeros muted), "Unplanned, Oct–Dec 2026" ("31% 5 of 16", the count muted; "No tickets" muted). Under it, only when Unassigned has records: "Unassigned: irrd-sjc and irrd.sea have no owning team. Set one on each record's Details tab.", each name a link to the record's editor.
    - The headline and the summary line were removed after M36 (D-55): Roadmap at a glance opens the page. Status by service was replaced by Customer-facing exposure in M35 (D-53). Support ends and Platforms most at risk were removed in M32 (their facts are in the Support roadmap and Upgrades due). Loading keeps the panels' shape with skeletons; no records gives "No platforms or services yet" with Open Inventory, a team with none "No matches for these filters", a failed load Could not load Summary with Retry; a panel with nothing says so in one muted line. The header keeps its height while loading (the assessment date is a skeleton line).
  - **Priorities (D-53):** title and assessment date; toolbar: + Filter (Team) and its active filter "Team: Ops" with Clear all (the team narrows the whole page); then:
    - **Support roadmap (M32, future only since M36 / D-54; between the data gaps line and Where to focus):** a bordered panel, `#support-roadmap`, heading with an info hover, then **Quarters** (D-62: an info hover and a segmented group in the Kind control's style, `role="group"` "Quarters" with `aria-pressed` buttons All, "Q1" … "Q4" (D-64: no year in the timeline's first year; a later year "Q1 2028"), "2028+" in mono, several on at once; All is on when none is picked, picking the fifth returns to All; wraps under the heading when narrow; never a tab bar), and a small Sort select at the right ("Default order", "Soonest end", `aria-label` "Sort the Support roadmap"). One fixed-layout table: Row 24%, the shown quarters (labels from the backend, mono), the later column ("2028+", 9% beside quarters, else the rest) when shown; no Past end column. Two `tbody` groups with a `colgroup` heading: "Services 3 services", then "Platforms by OS and orchestration 9 platforms" (records with a row). A row: the label (a service links to its page; an OS or orchestration row to Platforms filtered to its software and the page's team; Other platforms is not a link, its hover names the platforms) over a muted kind line (the service's criticality, or "Orchestration, 4 platforms", then ", 1 no date" or ", 1 of 4 no date" when any). A quarter cell: up to two 6 px chips (band shape, the version in mono, only the version when the product is the row's own, and "Apr 21"; later: "Mar 2029"), each a focusable tooltip "OpenShift 4.20: support ends 2027-04-21 on 1 platform", then "+1" with the rest in its tooltip. Rows with nothing ahead are not sent; with no row at all, one muted line "No support ends ahead. Software already past its end is in Where to focus." (with quarters picked: "No support ends in Q2 2027."; the chips stay) Fit to width (D-38, container widths): below 42rem the quarter and later columns fold into one "Support ends" column listing "OpenShift 4.20 Q2 2027, Apr 21" per line. The narrow column lists the shown columns' ends only. A muted note under the table: "Support ends ahead only; software past its end is in Where to focus. Each row opens the record, or Platforms filtered to its software. A platform can sit in several rows. A service counts only its own software, never its hosts'."
    - **Data gaps line:** one bordered `surface-muted` row, a link to Missing data: dashed circle, "**15** data gaps weaken this page: 4 versions without support dates, 2 records with criticality Not assessed, 9 critical records with other assessment gaps." (only the non-zero parts) and "Fix on Missing data" in primary at the right; hidden at 0.
    - **Where to focus toolbar (D-61, D-64):** just above the Where to focus panel (8 px gap, after the Support roadmap): the search ("Search by record or version", 256 px, 250 ms debounce) and the four rule chips (`FilterChip`, one active at a time, a second click clears it), then their active filters ("Search: centos", "Rule: Observability", each removable; accessible name "Where to focus filters") with a Clear all that clears only them. They narrow Where to focus only.
    - **Where to focus (D-51, D-53, D-60):** a bordered panel, heading "Where to focus" with "N records, most critical first" muted, then **Kind** (D-54: an info hover and a small segmented control All, Platforms, Services, `role="group"` with `aria-pressed` buttons, the selected one raised; not a tab bar; kept in view state and the URL as `focus_kind`; D-58: no "Show other rules" checkbox, every rule on view; D-59: no Jira rule, so no Jira tags or facts); then one fixed-layout table (Record 24%, Criticality 11%, Support the rest, Documentation 13% (D-63, replaced SPOF), Observability 14%, Oldest 15%; below 36rem Record 34%, Assessment 22%, Oldest 22%) with one `tbody` per rule group, its first row a `colgroup` heading: the rule label in 12 px semibold and "9 records" muted. A row: the name link (`NameLink`, 32ch) over its kind in muted 12 px; the criticality word; Support: one count per finding kind, band shape + "2 past end" in 12 px, each a focusable tooltip whose text and accessible name are the findings with their upgrade targets ("Prometheus 3.9.1: Support ended (2026-02-17) on PROM1 IAD, upgrade to 3.18.0; …"), then "1 likely unsupported version" with the Likely unsupported diamond in the warning tone, its tooltip one sentence per version ("IRRd 4.2.7: no 4.2 release in 14 months, newest 4.5"); all wrap inside the cell; a muted "—" when empty. Documentation: the record's level on every row in 12 px, truncating with a tooltip, None and Basic medium in the warning tone, the others muted (D-63). Observability ("None", "Basic (up/down)") in 12 px medium in the warning tone, truncating with a tooltip, only when a rule cites it; otherwise a muted "—" (spoken "None"). No rule tags (D-60). Each new head has an info hover. Oldest in mono, "Jun 2024, 29 mo" or "Mar 2027, in 3 mo" (the spoken text says months ago or from now), "None" without a date. The first 5 records, then a footer "Showing the 5 most critical of 9 records" with an outline "Show all 9" button; shown all, 10 a page with the Pager at the right and "Show the first 5" at the left. **Folded rows (D-57):** the versions the platforms share in medium weight, not a link ("CentOS 7.9, Docker 26.1", truncating with a tooltip; their names for a rule with no findings), then the `ExpandButton` chevron ("Expand CentOS 7.9, Docker 26.1 on 3 platforms"); the kind line "3 platforms", a focusable tooltip whose text and accessible name list them. Opened, one child row per member under it: the name link indented (32 px, 24 px narrow), empty Criticality, Support, Documentation and Observability, its own Oldest. Opened rows are kept in the view state as `focus_open` (first members' IDs). The first 5 and the pages count rows; when rows and records differ the footer reads "Showing 5 of 6 rows (9 of 12 records)", the button still "Show all 12". Fit to width (D-38, container widths): below 36rem the Criticality column folds into the record's kind line ("Platform, High", "3 platforms, High"), and Documentation and Observability fold into one Assessment cell ("Basic obs., Basic docs", "Docs not assessed"; the words from the backend; the warning tone when either is thin). Empty: "No record matches a rule." (with Kind set, "No platform …" or "No service …"); with a search or rule chip (D-61): "No record matches these filters." with an outline Clear filters button, inside the panel (the roadmap stays). Loading: skeleton line and block; failed: "Could not load Priorities" with Retry; no records: "No platforms or services yet" with Open Inventory (a team with none: "No matches for these filters").
    - **Upgrade work (D-56):** no panel of its own; Where to focus's last group is "Other upgrade work" (same row layout). Under the table (after the footer), one 12 px muted line "Every record with upgrade work: 9 platforms, 2 services", each count a primary link to the list with its Upgrades due filter and the team; a part at 0 is left out, the line hidden when both are. The M33/M36 Upgrades due panel was removed.
  - **Completed work (D-53):** Completed work by month first, above the table, for the page's team (the search and work type narrow the table only): a legend of the work types that occur, 12 stacked columns (primary shades, as the work mix bar) with each month's total written above its column and the month below, each column's accessible name giving the month and every count; then the unplanned share of each three-month group ("Oct–Dec 2026 unplanned 29% 5 of 17"). No tickets in the window: one muted line with Import from Jira. When nothing is imported at all the page's empty state stands alone (no chart).
  - **Platforms, Services and Software (D-47):** each its own page, title only (no tab bar); summary cards (status filter, rows only); toolbar (search, "+ Filter", active filters, then Expand all / Collapse all and table settings at the right); one muted line "N records to focus on" (D-51) linking to Where to focus on Priorities with the same team, with an info hover, hidden when 0; then the table. No attention panels, no per-row icons.

- **Jira import (D-50, Manage):** title and one line; "N tickets stored"; then five bordered panels in task order, each a 16 px heading after its step number in muted mono: **1 Jira setup** (a 72ch paragraph on what Jira needs and that components and field contexts are per project; a fixed-column Components table: Record link, Kind, Jira component in mono or "None, see Missing data", Seen in "OPS 2026-05-01", Not seen in; the Fields table: Field, Type, Values; the Drivers values table with Seen in and Not seen in; then "Setup check" and its queries), **2 Before you export** (the data-quality queries), **3 Export** (the quarter queries, the columns and numbered steps), **4 Upload <abbr>CSV</abbr> files** (multi-file drop zone listing each file with Remove, Import at the right, one combined preview with errors and warnings named per file). Each query: its title, a Copy query outline button (accessible name "Copy query: <title>", toast "Copied") and the JQL in a mono block that wraps. With no project key, each query area shows one muted line with "Set Jira projects in Settings". Then unattributed stored tickets and Recent imports (Files column).
- **Missing data (D-48, Manage):** title only; toolbar (search, its "Search: …" chip, Clear all); then four bordered panels in the report panel style, each heading with its count in mono and an info hover: No support dates (aside "N installations of M, V versions"; table Version as a product link, Runs on as record links, Installations, fix icon: link icon "Open the sources of …" or search icon "Find sources for …"), Business criticality Not assessed (Record, Kind, Team, Also Not assessed, clipboard icon "Assess …" to the Assessment tab), High or Critical, other dimensions Not assessed (adds Criticality), No Jira component (Record, Kind, Team, tag icon "Set the Jira component of …" to the editor), Customer-facing Not assessed (services; the same columns, users icon "Set Customer-facing for …" to the editor's Details tab). An empty panel says "Nothing missing" in one muted line ("No matches in this section" while searching); loading shows four skeleton blocks; a failed load "Could not load Missing data" with Retry.

## 4. Data tables
- Plain `<table>`, full width, sticky header, subtle row hover, no zebra stripes, no horizontal scrolling where avoidable.
- Sortable columns show the direction. Long names truncate with a tooltip; rows keep one line. A record name links to its page and cuts at 32ch; once cut, the link itself is the tooltip trigger (`NameLink`), so a long name never pushes the other columns out.
- **Toolbar:** search, filter chips (6 px radius) with counts, "+ Filter". Active filters show as removable chips with **Clear all**.
- **Table settings:** show or hide columns; Compact or Comfortable density.
- **Fit to width (D-38):** when rows don't fit, a table shrinks in this order and grows back when room returns: (1) information-only text hides (the grey parentheses after a version, D-39; their text is in the Version hover); (2) fixed slot widths tighten; (3) secondary badges become icon + hover (Likely unsupported keeps its diamond, Quiet line shows a clock; the word stays in the hover and the accessible name); (4) the table's optional columns hide in a set order, one at a time, each only after the previous one has left the table (Platforms: Team; Software: Installs; Services: Team then Software; Inventory: Team, then Category or Instances; Catalog: Type, then Used). The settings button and menu then say "Hidden to fit", and re-ticking a column keeps it shown. (5) Only after that does a horizontal scrollbar appear, and it stays visible (overlay scrollbars would hide it, making the cut-off columns look clipped). Nothing is ever clipped silently, and the band and action columns never hide. Hidden information stays one hover or keyboard focus away: hovers are focusable tooltips, never a bare `title`.
- **Version cell (D-49):** the update target (`→ 4.2.9`) is a link to the backend's `update_to_url` when there is one (new tab, same text and colour, underline on hover); the Version hover ends with "Open the 4.2.9 release page" and an external-link icon, and stays open while the pointer moves onto it. On record pages and in expanded installation rows a 20 px ghost icon button follows the version (copy icon, tooltip and accessible name "Copy 4.2.9"; it copies the target as shown and toasts "Copied 4.2.9"). List rows keep one line with no new controls.
- **Bulk selection:** checkbox column. The header says "N selected" and offers "Select all M matching". Actions apply to the selection.
- **Software rows under a record or instance (M23):** independent software first, each followed by its runtime dependencies one level in ("Python runtime"); then each Helm chart (tagged "chart") followed by the components it owns one level in, their runtimes a level further. The backend sends this order; the frontend only indents. Same on the Platforms and Services pages and the service detail page.
- **List page search and Expand all (M24, D-47):** the search box narrows rows on every page (backend `q`, case-insensitive substring on names and IDs: Platforms by platform, team or installed software; Services also by instance and host; Software by product or where it runs). It waits 300 ms after typing stops, shows as a "Search: …" chip, is cleared by Clear all, belongs to its page (only the team is shared by the three list pages, D-47), and never changes the cards or the Priorities line. Platforms and Services add a Criticality filter group (D-53, opened from Summary's Risk by criticality; a "Criticality: Critical" chip); an Upgrades due filter group on all three (D-54: "Records with upgrade work" on Platforms and Services, "Versions that need upgrade work" on Software; an "Upgrades due" chip); and a Software filter (D-53, opened from the Support roadmap only, no menu group; the backend names the product: a "Software: OpenShift 4.20" chip, removed with its version line, cleared by Clear all); the Status group also offers Supported, which has no card. Expand all / Collapse all acts on the expandable rows of the current page (Services: services and their instances); each row's chevron still opens one row, and the open set is kept with the view.
- **Instances sharing a software set (M24):** shown once, never as identical repeated lists (`lib/installations.ts groupBySoftwareSet`, layout only: the backend evaluates the set, so its instances' rows and statuses are identical). Services: one instance row naming each instance (each links to its editor) with a "×N" tag whose hover lists each instance and host; expanding it lists the software once. Software: a product's usage rows put instances of one service that share the installation on one row ("IRRd  IRRd IAD, IRRd SEA ×2"); platform usages stay one row each (platforms own their software, so there is no set to share). Services also has a Software column (D-45): the support-ends bands of each instance's software, each product once at its most-at-risk installation, and the same across instances on the service row. Service detail (D-50): the section is "Operational bill of materials (<abbr>OBOM</abbr>)" with one muted line saying host software never counts toward the service; each instance (or shared-set block) lists "Host platform SEA VM" (", for IRRd AMS" when the set spans hosts) with the host's software table, then "Instance software" and its table. Shared sets: one bordered block headed "All N instances run the same software" (or "N instances …"), the instances as chips with Edit, then one software table.
- **Row actions:** an icon button with a tooltip, or a row ⋯ menu. No repeated text buttons on every row (Software: Add source is a link icon, "Add a source for …").
- **Catalog list:** fixed columns (Name 184 px, Type, Used, Last refresh, actions); the two source columns share the rest, truncate with focusable tooltips, and keep a 136 px minimum that sets when Type and Used hide to fit.

## 5. Summary cards
- At most one row of up to four, only on the Platforms, Services and Software pages (Summary has none, D-46, D-53, D-55). Each holds a real backend number, a status icon, a short line naming what's behind it ("RHEL, K3s, OpenShift"), and an optional thin bar showing its share of the total.
- On those pages each card is a link that applies the matching filter to the table below (rows only). Never a grid of cards as the default page layout.

## 5a. Charts (D-46)
- Real data only: every bar is a backend count or months value, never a trend line, forecast or score.
- Text beside every bar: its count (or months) is written next to it, and the bar or its row has an accessible name with the numbers. Status bars use the status colours with the shape and word in the text beside them; work-type bars use primary shades (never status colours) with a legend of the types shown.
- A bar's length is plain scaling of a backend value (months against the backend's `scale_months`, a month against the busiest month); the frontend never derives a new number.

## 5b. Help page (D-49)
- **The one exception to "no legend":** "How to read the report" (`/help`) explains statuses, versions and rules at length so tooltips can stay at two sentences. It is reached from the tooltips (a link under the short text, named as the section: "How to read versions") and a help icon beside Settings in the sidebar footer, never from a sidebar item, and no report page carries a legend.
- Layout: page title only, then "On this page" as a plain list of anchor links, then one section per topic, each a 1 px top border, a 16 px heading and body text at most 72ch wide. Terms are a two-column definition list (term in medium weight, explanation muted); the four statuses use the real status badges. No cards, no icons beyond the badges.
- **Terms and abbreviations (D-50):** the last section (`#terms`): "Abbreviations" then "Terms", each a two-column definition list; every term's `<dt>` carries `id="term-<id>"` (`components/report/terms.ts`), an abbreviation shows as `<abbr title="full name">` with the full name first in its explanation. A label or header that is an abbreviation (summary card EOL, OBOM, CSV, JQL) uses `<Abbr>`.
- Text describes the backend's rules; it never computes anything. Keep it in step with `tooltips.ts`, SPEC §5 and GLOSSARY in the same change.

## 6. Create, edit, delete
- **Everything opens in the main section.** No side panels for editing.
- **Create = short steps** (a step bar plus a sticky bottom bar with Back, Create now and Next):
  - Catalog product: What is it → Where facts come from → Review and save. After saving: Details and Sources tabs.
  - Platform: Details → Software → Assessment (optional) → Review.
  - Service: Details → Instances → Software → Assessment (optional) → Review.
    - Software is one block per software set, headed by its instances, with its software and its Helm charts (D-42); split an instance off ("Runs different versions") or put it back ("Same software as"). The words "software set" appear only under Advanced (D-24).
    - Each Helm chart offers **Discover components…** and **Add component** (D-44): a catalog software product (never a chart, never one the chart owns) and a version, recorded as entered by hand, with a link to add a product on the Catalog page in a new tab. Add software and Runtime dependency never offer Helm charts.
    - **Discover dialog:** Discover first, with one line saying where the result comes from ("Downloads 2.1.0 from …", "Read 2026-12-27 from …, kept copy", or why an upload is needed) and **Read again** beside a kept download. "Upload the chart archive" (a `.tgz` from `helm pull`) opens by itself when the chart can't be downloaded. A version already read shows its components on opening, nothing ticked. The results table fits at 768: fixed columns, Found and Product truncate with focusable tooltips, Status is one word (or **Use discovered version** for a version entered by hand) plus an info icon holding the note. The Not in catalog table below it follows the same rule (fixed columns; Found, Source and Check truncate with focusable tooltips). A chart with no repository URL that has been uploaded once is read from its kept copy on opening.
- **Step bar:** the connector lines show only when the whole bar fits on one line (container 56rem and up); narrower, the steps wrap without a line left at the start of a row.
- **Step behaviour:**
  - Step 1 runs the lookups early: the endoflife.date match, and "already in your catalog" with a link to the existing record.
  - Check source runs automatically once a source is chosen.
  - Back and Next keep values. Next blocks only on missing required fields and says which.
  - **Create now** is available from step 1.
  - The Review step is the D-4 preview; saving follows D-4 unchanged.
  - The preview's `Path | Current | Proposed` table has fixed columns: Path truncates from its start (the end names the field), values truncate at the end, each with a focusable tooltip.
  - After saving, the step bar becomes the editor's tabs or sections, with a confirmation and the obvious next action ("Add to a service").
- **Only what's needed (D-35):** a field appears only when the chosen type or source uses it; a value a source already provides is filled from it and shown read-only, never asked again (an Artifact Hub chart needs no repository URL or chart name; endoflife.date for support dates covers New versions too).
  - **Support policy (D-44):** with a release source and no support-dates source, the Sources tab shows one bordered group, "Supported: newest release line only" (checkbox with a one-line explanation); ticking it reveals the required "Support policy link" field. The product page then names the policy as a link in its meta line, and the Support ends hover gives the backend's provenance sentence in place of "Source:". The "Old release lines stay maintained" opt-out under Advanced shows for charts as well as software.
- **Edit:** tabs or sections on one page, kept in `?tab=`. Sticky Save bar with the unsaved flag, Discard, Save and More actions. Keyboard focus never drops to the page: Save is `aria-disabled` (not `disabled`) while saving, blocked or after a conflict, so it keeps focus and turns into Confirm save after a warning; on a 409 focus moves to Reload; after Discard it returns to Save. Rarely used fields go under Advanced. Previous / Next buttons move between records of the same list. The back link returns to the list with its view state (`usePreservedViewState`).
- **Leaving with unsaved changes** asks first. Half-done create flows are kept for the browser session and resume when reopened.
- **Delete:** under More actions. It always shows what it affects ("Used by 4 installations"). For something still in use, it offers a replacement or blocks the delete; it never leaves broken links.

## 7. States
- **Loading:** skeleton rows that keep the final dimensions. No spinners replacing whole pages.
- **Empty, three kinds, never confused:**
  - nothing yet: say what's missing and give the next step ("No services yet. Add the first, or import from Jira");
  - no matches: "No matches for these filters", with Clear filters;
  - failed: what failed and a Retry.
- **Result pages:** "Record not found" (404) and "Source unavailable" (502), each with a way back.
- **Evidence refresh results:** a notifications drawer opened from the sidebar's evidence status, listing failures and suggestions per product with links to fix them.
- Disabled, selected, active and error states keep the same size as the normal state.

## 8. Copy
- Headings name the task or result ("New product", "Support ends"). Buttons name the action and fit at narrow widths.
- In new UI copy, use spacing, labels or separate elements instead of middle dots (·) and em dashes as separators.
- No eyebrow label above a heading. No filler ("one place to track what matters", "clarity", "command center", "seamless").
- Remove subtitles, repeated headings and totals that add no information. Keep required guidance, warnings, field labels and accessible names.
- Plain-language names from D-29 ("Software set", "Support ends") stay.

## 9. Banned patterns (from No Slop UI, adapted)
| Don't | Do instead |
|---|---|
| Floating or rounded sidebar shell | Fixed sidebar, solid background, 1 px border |
| Hero section in the app | One clear title |
| Metric-card grid as the default layout | Content first; keep only metrics that inform a decision |
| Asymmetric "creative" layouts, dead space to look premium | Predictable grid/flex, 24–32 px padding |
| Glass or frosted panels, glow, gradient backgrounds, borders or text | Solid surfaces, 1 px borders |
| Cards nested to separate single fields | Spacing or a divider; a box only for a separate scope or action |
| Dramatic shadows (24 px+ blur) | At most `0 2px 8px rgba(0,0,0,.08)` |
| Pill buttons everywhere, gradient buttons | Solid or outlined, 6–10 px radius |
| Floating labels, animated underline inputs | Labels above fields, plain border, 2 px focus outline |
| Animated dropdowns, sliding or scaling modals | Plain list; centred dialog with a fade |
| Tabs with a sliding pill indicator | Underline indicator |
| Hover transforms, bounce, spring, scale, page-load animation | Colour, border or shadow change only |
| Decorative charts, fake activity, badges without data | Only real data |
| Segoe UI / Arial stacks, mixed serif and sans | IBM Plex Sans and Mono |
| Random colour combinations | The tokens in section 2 |

## 10. Review checklist (every UI change and milestone)
- **Fit:** uses existing components and tokens. It matches the neighbouring screen, or the difference is justified.
- **Workflow:** the main action and a recovery path (Discard, Back, Undo) work. Filtered, empty, failed and long-label states still make sense.
- **Same start:** compare before and after with the same data, filters, selection and viewport.
- **Layout:** stable sidebar and toolbar sizes, aligned icons and baselines, no overlap at narrow widths, no horizontal scrolling until the fit-to-width steps (§4) are used up, never a clipped column.
- **Accessibility:** text meets 4.5:1, visible focus everywhere, keyboard path through the flow, accessible names on icon buttons, status never colour-only.
- **States:** loading, empty, error, disabled and selected keep their dimensions.
- **Motion and style:** nothing from section 9; reduced motion respected.
- **Verdict:**
  - PASS: the applicable checks have evidence.
  - REVISE: a relevant check fails or an interaction is untested; name the smallest fix.

## 11. Sources
- [No Slop UI](https://no-slop-ui.dev) ([repo](https://github.com/LeoStehlik/no-slop-ui), MIT): banned patterns, fallback values, review checklist. Adopted as rules here; the skill itself is not installed.
- [PatternFly](https://www.patternfly.org/patterns/primary-detail/design-guidelines): filters, bulk selection, empty-state kinds, wizard review and success, notifications drawer.
- [Carbon status indicators](https://carbondesignsystem.com/patterns/status-indicator-pattern): status as colour, shape, icon and label.
- Ant Design: label/value layouts, result pages, step forms. daisyUI: paired semantic colour tokens. Open Props: scales for spacing, shadow and easing.
- [Refactoring UI](https://refactoringui.com/), [NN/g data tables](https://nngroup.com/articles/data-tables), [Linear's UI redesign](https://linear.app/blog/how-we-redesigned-the-linear-ui): hierarchy, density, a dimmed sidebar.
- [getdesign.md](https://cdn.jsdelivr.net/npm/getdesign@0.6.20/README.md): keeping a design file in the repo for coding agents.
