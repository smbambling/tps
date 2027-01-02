import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { currentLocation, homeView, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

/** Labels load with the page; Risk by criticality's head needs them. */
const ready = () => screen.findByRole('columnheader', { name: /Supported/ })

test('Summary opens with Roadmap at a glance: no headline, summary line or cards (D-46, D-53, D-55)', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Summary')
  expect(document.title).toBe('Summary | TPS')
  const regions = screen.getAllByRole('region').map((r) => r.getAttribute('aria-labelledby'))
  expect(regions[0]).toBe('home-glance')
  // D-55: no headline link to Where to focus, no summary line (or its Missing data link).
  expect(screen.queryByRole('link', { name: /critical record/ })).toBeNull()
  expect(screen.queryByRole('link', { name: /^9 EOL/ })).toBeNull()
  expect(screen.queryByText(/installations have support dates/)).toBeNull()
  // D-46: no summary cards and no Needs attention on Summary; D-53: Where to focus is on Priorities.
  expect(screen.queryByRole('link', { name: /^EOL: \d+ of \d+/ })).toBeNull()
  expect(screen.queryByRole('region', { name: /needs attention/i })).toBeNull()
  expect(screen.queryByRole('region', { name: /^Where to focus/ })).toBeNull()
  expect(screen.queryByRole('region', { name: /completed work by month/i })).toBeNull()
})

test('Roadmap at a glance: past end, four quarters and later, Past end opens Where to focus, the quarters the Support roadmap (D-53, D-56)', async () => {
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'ops' }))
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^Roadmap at a glance/ })
  const tiles = within(panel).getAllByRole('listitem')
  expect(tiles.map((t) => t.textContent)).toEqual([
    'Past end10records2 versions',
    'Q10No support ends',
    'Q21recordOpenShift 4.20, Apr 21',
    'Q30No support ends',
    'Q42recordsPostgreSQL 15, Nov 11 and 1 more',
    '2028+0No support ends',
  ])
  const past = within(panel).getByRole('link', { name: 'Past end: 10 records (8 platforms, 2 services). 2 versions' })
  // D-56: Past end opens Where to focus; the quarters the Support roadmap.
  expect(past).toHaveAttribute('href', '/priorities?team_id=ops&focus_page=&focus_expanded=&focus_kind=&focus_q=&focus_rule=&focus_exploited=#where-to-focus')
  expect(within(tiles[0]).getByText('10')).toHaveClass('text-error')
  expect(within(tiles[2]).getByText('1')).toHaveClass('text-warning')
  expect(within(panel).getByRole('link', { name: 'Support roadmap on Priorities' })).toHaveAttribute(
    'href',
    '/priorities?team_id=ops&roadmap_quarters=#support-roadmap',
  )
  // D-53: Support ends and Platforms most at risk are gone.
  expect(screen.queryByRole('region', { name: /^Support ends/ })).toBeNull()
  expect(screen.queryByRole('region', { name: /^Platforms most at risk/ })).toBeNull()
})

test('Customer-facing exposure keeps service software and host platforms apart, in the backend\'s order', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = await screen.findByRole('region', { name: /^Customer-facing exposure/ })
  // D-53: it replaces Status by service.
  expect(screen.queryByRole('region', { name: /^Status by service/ })).toBeNull()
  expect(panel).toHaveTextContent('2 of 3 services')
  // Two head rows (M81): the groups, then Support and CVEs under each.
  const rows = within(panel).getAllByRole('row').slice(2)
  // The backend's order: criticality first, so RRDP (Critical) leads IRRd though IRRd is EOL.
  // The name alone (2027-01-02, user): no criticality after it; it is in the name's hover.
  expect(rows.map((r) => within(r).getByRole('rowheader').textContent)).toEqual(['RRDP', 'IRRd'])
  await userEvent.hover(within(rows[0]).getByRole('link', { name: 'RRDP' }))
  expect(await screen.findByText('Criticality: Critical')).toBeInTheDocument()
  const [rrdp, irrd] = rows
  expect(within(irrd).getByRole('link', { name: 'IRRd' })).toHaveAttribute('href', '/services/irrd')
  // Service software's Support: the service's own band and count, the versions in the hover.
  expect(
    within(irrd).getByLabelText(
      'EOL: PostgreSQL 9.0 ended 2015-10-08, Python 3.9 in python:3.9.18-slim ended 2025-10-31. Unknown: IRRd 4.2, no date.',
    ),
  ).toHaveTextContent('2 EOL')
  expect(within(rrdp).getByLabelText('Unknown: RRDP 1.0, no date, nginx 1.20, no date.')).toHaveTextContent('2 Unknown')
  // Host platforms: hosts past end of all hosts, never folded into the service's status.
  expect(within(rrdp).getByLabelText('a-vm: nothing past end. b-vm: CentOS 7.9 ended 2024-06-30.')).toHaveTextContent('1 of 2 EOL')
  expect(rrdp).not.toHaveTextContent(/\bEOL\b.*\bEOL\b/)
  expect(within(rrdp).getByLabelText('Unknown: RRDP 1.0, no date, nginx 1.20, no date.')).not.toHaveTextContent('EOL')
})

test('a service whose worst band is No end yet reads as a muted note in the exposure panels (D-79)', async () => {
  const base = homeView()
  const rrdp = {
    ...base.customer_facing.rows[0],
    support_ends_band: 'open',
    software: { red_count: 0, amber_count: 0, green_count: 1, gray_count: 0, open_count: 1, confirmed_update_count: 0 },
    versions: [
      { name: 'nginx 1.30', support_ends_band: 'open', support_end_date: null, text: 'nginx 1.30 in nginx:1.30.7, no date' },
      { name: 'RRDP 1.0', support_ends_band: 'green', support_end_date: '2028-01-01', text: 'RRDP 1.0 ends 2028-01-01' },
    ],
  }
  mockApi({ 'GET /report/home': () => homeView({ customer_facing: { ...base.customer_facing, rows: [rrdp] } }) })
  renderApp('/')
  await ready()
  const panel = await screen.findByRole('region', { name: /^Customer-facing exposure/ })
  const cell = within(panel).getByLabelText('No end yet: nginx 1.30 in nginx:1.30.7, no date. Supported: RRDP 1.0 ends 2028-01-01.')
  // A note, not a status flag: the word at every width, no shape, muted.
  // The word stands where the shape is, the count after it, as on the other rows.
  expect(cell).toHaveTextContent('No end yet 1')
  expect(cell).toHaveClass('text-text-muted')
  expect(cell).not.toHaveClass('text-text')
  expect(cell.querySelector('svg')).toBeNull()
  expect(within(cell).getByText('No end yet')).not.toHaveClass('@max-2xl:sr-only')
})

test('Customer-facing exposure with no service marked says so and links to Services', async () => {
  const none = homeView()
  mockApi({
    'GET /report/home': () => ({
      ...none,
      customer_facing: { rows: [], service_count: 3, not_assessed_count: 2 },
    }),
  })
  renderApp('/?team_id=ops')
  await ready()
  const panel = await screen.findByRole('region', { name: /^Customer-facing exposure/ })
  expect(panel).toHaveTextContent(
    "No service is marked customer-facing; 2 of 3 services are Not assessed. Set it on each service's Details tab.",
  )
  expect(within(panel).getByRole('link', { name: 'Open Services' }).getAttribute('href')).toMatch(/^\/services\?/)
  expect(within(panel).queryByRole('table')).toBeNull()
})

test('empty states: nothing yet, no matches for a team, failed with Retry', async () => {
  const none = homeView()
  const empty = { ...none, summary: { ...none.summary, record_count: 0 } }
  mockApi({ 'GET /report/home': () => empty })
  const { unmount } = renderApp('/')
  expect(await screen.findByText('No platforms or services yet')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open Inventory' })).toHaveAttribute('href', '/inventory')
  unmount()

  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'ops' }))
  mockApi({ 'GET /report/home': () => empty })
  const second = renderApp('/')
  expect(await screen.findByText('No matches for these filters')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  second.unmount()

  mockApi({ 'GET /report/home': () => ({ status: 500, body: { detail: 'boom' } }) })
  renderApp('/')
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load Summary')
  expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
})

test('Risk by criticality counts records by criticality and band; each count opens the list filtered (D-53)', async () => {
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'ops' }))
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^Risk by criticality/ })
  const [head, ...rows] = within(panel).getAllByRole('row')
  // D-98: risk rises to the right, as on the risk matrix and the TPS mark.
  expect(head).toHaveTextContent('CriticalityNo end yetSupportedUnknownEnds soonEOL')
  expect(rows.map((r) => r.textContent)).toEqual([
    'Critical00102',
    'High00005',
    'Moderate01000',
    'Low00000',
    'Not assessed00011',
  ])
  // A mixed cell opens Platforms (as the summary line does); its name gives both counts.
  expect(within(panel).getByRole('link', { name: '2 Critical EOL: 1 platform, 1 service' })).toHaveAttribute(
    'href',
    '/platforms?status=red&team_id=ops&q=&page=&criticality=critical&software=&version=&category=&upgrades=&updates=',
  )
  expect(within(panel).getByRole('link', { name: '1 Critical Unknown: 0 platforms, 1 service' })).toHaveAttribute(
    'href',
    '/services?status=gray&team_id=ops&q=&page=&criticality=critical&software=&version=&upgrades=&updates=&customer_facing=',
  )
  expect(within(panel).getByRole('link', { name: '1 Moderate Supported: 1 platform, 0 services' })).toHaveAttribute(
    'href',
    '/platforms?status=green&team_id=ops&q=&page=&criticality=moderate&software=&version=&category=&upgrades=&updates=',
  )
  // Zero is muted text, never a link.
  expect(within(rows[3]).queryByRole('link')).toBeNull()
  // D-98 (10F): moderate, high and extreme cells with records fill with the band's colour; low
  // cells (records or not) and empty ones keep its tint; Not assessed stays plain.
  const cellOf = (row: number, col: number) => rows[row].querySelectorAll('td')[col]
  expect(cellOf(0, 4)).toHaveClass('bg-mark-extreme')
  expect(within(cellOf(0, 4)).getByRole('link')).toHaveClass('text-mark-on-extreme', 'font-semibold')
  expect(cellOf(0, 2)).toHaveClass('bg-mark-high')
  expect(within(cellOf(0, 2)).getByRole('link')).toHaveClass('text-mark-on')
  expect(cellOf(0, 3)).toHaveClass('bg-mark-high-subtle')
  expect(cellOf(2, 1)).toHaveClass('bg-mark-low-subtle')
  expect(within(cellOf(2, 1)).getByRole('link')).not.toHaveClass('font-semibold')
  expect(cellOf(3, 4)).toHaveClass('bg-mark-moderate-subtle')
  expect(cellOf(4, 4).className).not.toMatch(/bg-mark/)
  expect(within(cellOf(4, 4)).getByRole('link')).toHaveClass('text-error')
  expect(within(panel).getByRole('link', { name: 'Assess them on Missing data' })).toHaveAttribute('href', '/missing-data')
})

test('Unplanned work gives the latest three months with the three before, a link to Completed work (D-53)', async () => {
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'ops' }))
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^Unplanned work/ })
  const link = within(panel).getByRole('link')
  expect(link).toHaveAttribute('href', '/work?team_id=ops&q=&work_type=all')
  expect(link).toHaveTextContent('29%5 of 17 tickets, Oct–Dec 2026')
  expect(link).toHaveTextContent('Jul–Sep 2026: 19% (3 of 16)')
})

test('Unplanned work with no tickets says so and links to the Jira import', async () => {
  const none = (a: string, b: string) => ({ first_month: a, last_month: b, unplanned_count: 0, ticket_count: 0, unplanned_percent: 0 })
  mockApi({
    'GET /report/home': () =>
      homeView({ unplanned: { latest: none('2026-10-01', '2026-12-01'), previous: none('2026-07-01', '2026-09-01') } }),
  })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^Unplanned work/ })
  expect(panel).toHaveTextContent('No tickets resolved Jul–Dec 2026.')
  expect(within(panel).getByRole('link', { name: 'Import from Jira' })).toHaveAttribute('href', '/jira')
})

test('By team: each team opens Priorities for it; Unassigned names its records with links to their Details tab (D-53)', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^By team/ })
  // D-91 §1: the header is "Unplanned", the window in its hover.
  expect(within(panel).getByRole('columnheader', { name: 'Unplanned share of tickets resolved Oct–Dec 2026. Jira not imported yet.' })).toHaveTextContent(
    /^Unplanned$/,
  )
  const rows = within(panel).getAllByRole('row').slice(1)
  expect(rows.map((r) => r.textContent)).toEqual([
    'Ops87131% 5 of 16',
    'Network100No tickets',
    'Unassigned22033% 1 of 3',
  ])
  expect(within(panel).getByRole('link', { name: /^Ops: 8 records, 7 EOL, 1 Ends soon/ })).toHaveAttribute(
    'href',
    '/priorities?team_id=ops&focus_page=&focus_expanded=&focus_kind=&focus_q=&focus_rule=&focus_exploited=#where-to-focus',
  )
  expect(within(rows[0]).getByText('7')).toHaveClass('text-error')
  expect(within(rows[1]).getAllByText('0')[0]).toHaveClass('text-text-muted')
  expect(panel).toHaveTextContent("Unassigned: irrd-sjc and irrd.sea have no owning team. Set one on each record's Details tab.")
  expect(within(panel).getByRole('link', { name: 'irrd-sjc' })).toHaveAttribute('href', '/edit/platform/irrd-sjc-vm')
  expect(within(panel).getByRole('link', { name: 'irrd.sea' })).toHaveAttribute('href', '/edit/service/irrd-sea')
})

test('Summary rows: Roadmap at a glance, then Customer-facing beside Internal-facing exposure, then Risk by criticality beside By team, compact (D-93)', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const regions = screen
    .getAllByRole('region')
    .map((r) => r.getAttribute('aria-labelledby'))
    .filter(Boolean)
  expect(regions).toEqual([
    'home-glance',
    'home-unplanned',
    'home-customer-facing',
    'home-internal-facing',
    'home-risk',
    'home-teams',
  ])
  // The exposure panels share a row (halves from 1280) at the standard 40 px rows; Risk by
  // criticality and By team share the row below, compact.
  const facing = screen.getByRole('region', { name: /^Customer-facing exposure/ })
  const internal = screen.getByRole('region', { name: /^Internal-facing exposure/ })
  expect(facing.parentElement).toBe(internal.parentElement)
  expect(facing.parentElement).toHaveClass('xl:grid-cols-2')
  expect(within(facing).getAllByRole('row')[2].querySelector('td')).toHaveClass('h-10')
  const risk = screen.getByRole('region', { name: /^Risk by criticality/ })
  expect(risk.parentElement).toBe(screen.getByRole('region', { name: /^By team/ }).parentElement)
  expect(risk.parentElement).toHaveClass('xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]')
  expect(within(risk).getAllByRole('row')[1].querySelector('td')).toHaveClass('h-8')
  const teams = screen.getByRole('region', { name: /^By team/ })
  expect(within(teams).getAllByRole('row')[1].querySelector('td')).toHaveClass('h-8')
})

test("the exposure panels' CVE columns render the backend's counts with links to the filtered Vulnerabilities page (D-91 §3)", async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^Customer-facing exposure/ })
  // M81: a two-level head, the groups over Support and CVEs, each sub-head named with its group.
  expect(within(panel).getAllByRole('columnheader').map((h) => h.textContent)).toEqual([
    'Service',
    'Service software',
    'Host platforms',
    'Support',
    'CVEs',
    'Support',
    'CVEs',
  ])
  expect(within(panel).getByLabelText(/^Service software support: The worst support status/)).toBeInTheDocument()
  expect(within(panel).getByLabelText(/^Host platforms CVEs: /)).toBeInTheDocument()
  expect(within(panel).getByRole('columnheader', { name: 'Service software' })).toHaveAttribute('colspan', '2')
  const [rrdp, irrd] = within(panel).getAllByRole('row').slice(2)
  const own = within(irrd).getByRole('link', { name: /^2 CVEs in NVD's range on IRRd's service software/ })
  expect(own).toHaveTextContent('2in range')
  expect(own.getAttribute('aria-label')).toContain("Can't tell: 1 (CVE-2025-0001). Vulnerabilities read 2027-01-01.")
  expect(own).toHaveAttribute('href', '/vulnerabilities?where=service%3Airrd&q=&exploited=&critical=&outside=&open=')
  const host = within(irrd).getByRole('link', { name: /^30 CVEs in NVD's range on the platforms IRRd runs on, 16 exploited/ })
  // The triangle and the exploited count; at most five IDs in the hover.
  expect(host).toHaveTextContent('30in range16')
  expect(host.querySelector('[data-shape="triangle"]')).not.toBeNull()
  expect(host.getAttribute('aria-label')).toContain('CVE-2026-1004 and 11 more')
  expect(host).toHaveAttribute('href', '/vulnerabilities?where=hosts%3Airrd&q=&exploited=&critical=&outside=&open=')
  expect(within(irrd).getByRole('link', { name: '1 not checked: IRRd not mapped to NVD' })).toHaveAttribute(
    'href',
    '/vulnerabilities?where=service%3Airrd&q=&exploited=&critical=&outside=&open=#not-checked',
  )
  // Nothing mapped: only "N not checked"; before a read: "Not read yet", never 0.
  expect(within(rrdp).getByRole('link', { name: '2 not checked: RRDP, nginx not mapped to NVD' })).toBeInTheDocument()
  expect(within(rrdp).getByRole('link', { name: 'Not read yet: refresh vulnerabilities for the platforms RRDP runs on' })).toHaveAttribute(
    'href',
    '/vulnerabilities?where=hosts%3Arrdp&q=&exploited=&critical=&outside=&open=',
  )
  // Not assessed: in neither list, a link to Missing data.
  expect(within(panel).getByRole('link', { name: '1 not assessed' })).toHaveAttribute('href', '/missing-data#missing-customer-facing')
})

test('Internal-facing exposure shows the first 5, then Show all N, kept in view state (D-91 §2)', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^Internal-facing exposure/ })
  expect(panel).toHaveTextContent('6 of 9 services')
  const names = () => within(panel).getAllByRole('rowheader').map((r) => within(r).getByRole('link').textContent)
  expect(names()).toEqual(['DNS', 'NTP', 'MAIL', 'GIT', 'WIKI'])
  expect(within(panel).getAllByText('No software').length).toBe(5)
  await userEvent.click(within(panel).getByRole('button', { name: 'Show all 6' }))
  expect(names()).toHaveLength(6)
  expect(currentLocation).toContain('internal_all=1')
  expect(within(panel).getByRole('button', { name: 'Show the first 5' })).toHaveAttribute('aria-expanded', 'true')
})

test('Internal-facing exposure with no service marked No says so', async () => {
  mockApi({ 'GET /report/home': () => homeView({ internal_facing: { rows: [], service_count: 3, not_assessed_count: 0 } }) })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^Internal-facing exposure/ })
  expect(panel).toHaveTextContent("No service is marked internal-facing (Customer-facing No). Set it on each service's Details tab.")
})

test("the header names the assessment date, then each source's last read; Not yet when none (D-92 §1)", async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const header = screen.getByRole('heading', { level: 1 }).nextElementSibling
  expect(header).toHaveTextContent(
    'Assessed 2026-12-24Evidence refreshed 2026-12-20Vulnerabilities read 2027-01-01Jira imported Not yet',
  )
  // No warning tone while the rebuild is fine.
  expect(screen.getByText('Assessed').closest('.text-warning')).toBeNull()
  // Panels built on the Jira import give its date in their hover.
  expect(screen.getByRole('region', { name: /^Unplanned work/ }).querySelector('[aria-label]')).toHaveAttribute(
    'aria-label',
    expect.stringContaining('Jira not imported yet.'),
  )
})

test('the Jira import date is in the hovers of Unplanned work and By team (D-92 §1)', async () => {
  mockApi({
    'GET /report/home': () =>
      homeView({
        read_dates: { evidence: null, vulnerabilities: null, jira: '2026-12-28T10:00:00Z', rebuild_failed: false, rebuild_warning: null },
      }),
  })
  renderApp('/')
  await ready()
  expect(screen.getByRole('region', { name: /^Unplanned work: .*Jira imported 2026-12-28\.$/ })).toBeInTheDocument()
  const teams = screen.getByRole('region', { name: /^By team/ })
  expect(within(teams).getByLabelText(/^Unplanned share of tickets resolved .*\. Jira imported 2026-12-28\.$/)).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 1 }).nextElementSibling).toHaveTextContent('Evidence refreshed Not yet')
})

test('after a failed rebuild the Assessed date is in the warning tone with the warning in its hover (D-92 §3)', async () => {
  const warning = 'Rebuild failed; showing the previous snapshot (bad data)'
  mockApi({
    'GET /report/home': () =>
      homeView({
        read_dates: { evidence: null, vulnerabilities: null, jira: null, rebuild_failed: true, rebuild_warning: warning },
      }),
  })
  renderApp('/')
  await ready()
  const assessed = screen.getByLabelText(`${warning}.`)
  expect(assessed).toHaveTextContent('Assessed 2026-12-24')
  expect(assessed.querySelector('.text-warning')).not.toBeNull()
  expect(assessed.querySelector('[data-shape="triangle"]')).not.toBeNull()
})

test("a CVE count names a product whose last read failed, with the read kept (D-92 §2)", async () => {
  const base = homeView()
  const rows = base.customer_facing.rows.map((r: Record<string, unknown>) =>
    r.service_id === 'irrd'
      ? {
          ...r,
          own_cves: {
            ...(r.own_cves as Record<string, unknown>),
            failed: [{ display_name: 'Python', message: 'NVD returned 503', kept_from: '2026-12-10T08:00:00Z' }],
          },
        }
      : r,
  )
  mockApi({ 'GET /report/home': () => ({ ...base, customer_facing: { ...base.customer_facing, rows } }) })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^Customer-facing exposure/ })
  const own = within(panel).getByRole('link', { name: /^2 CVEs in NVD's range on IRRd's service software/ })
  expect(own.getAttribute('aria-label')).toContain(
    'Python: last read failed (NVD returned 503), kept from the read of 2026-12-10.',
  )
})

test("a service's CVE hover adds the backend's sentence for the OS it leaves out (D-95)", async () => {
  const base = homeView()
  const note = 'Not counted: Debian 12, the OS of a container image (24 in range, 17 exploited).'
  const rows = base.customer_facing.rows.map((r: Record<string, unknown>) =>
    r.service_id === 'irrd'
      ? {
          ...r,
          own_cves: {
            ...(r.own_cves as Record<string, unknown>),
            os_left_out: [
              { product_id: 'debian', name: 'Debian 12', place: 'image', read: true, in_range: 24, exploited: 17 },
            ],
            os_left_out_note: note,
          },
        }
      : r,
  )
  mockApi({ 'GET /report/home': () => ({ ...base, customer_facing: { ...base.customer_facing, rows } }) })
  renderApp('/')
  await ready()
  const panel = screen.getByRole('region', { name: /^Customer-facing exposure/ })
  const own = within(panel).getByRole('link', { name: /^2 CVEs in NVD's range on IRRd's service software/ })
  // The count is the backend's (2, Debian's 24 not added); the sentence comes last.
  expect(own).toHaveTextContent(/^2/)
  expect(own.getAttribute('aria-label')?.endsWith(note)).toBe(true)
})
