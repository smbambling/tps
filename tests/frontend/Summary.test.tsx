import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { homeView, mockApi, renderApp } from './helpers'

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
  expect(past).toHaveAttribute('href', '/priorities?team_id=ops&focus_page=&focus_expanded=&focus_kind=&focus_q=&focus_rule=#where-to-focus')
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

test('Customer-facing exposure keeps own software and host platforms apart, in the backend\'s order', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = await screen.findByRole('region', { name: /^Customer-facing exposure/ })
  // D-53: it replaces Status by service.
  expect(screen.queryByRole('region', { name: /^Status by service/ })).toBeNull()
  expect(panel).toHaveTextContent('2 of 3 services')
  const rows = within(panel).getAllByRole('row').slice(1)
  // The backend's order: criticality first, so RRDP (Critical) leads IRRd though IRRd is EOL.
  expect(rows.map((r) => within(r).getByRole('rowheader').textContent)).toEqual(['RRDPCritical', 'IRRdHigh'])
  const [rrdp, irrd] = rows
  expect(within(irrd).getByRole('link', { name: 'IRRd' })).toHaveAttribute('href', '/services/irrd')
  // Own software: the service's own band and count, the versions in the hover.
  expect(
    within(irrd).getByLabelText(
      'EOL: PostgreSQL 9.0 ended 2015-10-08, Python 3.9 in python:3.9.18-slim ended 2025-10-31. Unknown: IRRd 4.2, no date.',
    ),
  ).toHaveTextContent('2 EOL')
  expect(within(rrdp).getByLabelText('Unknown: RRDP 1.0, no date, nginx 1.20, no date.')).toHaveTextContent('2 Unknown')
  // Host platforms: hosts past end of all hosts, never folded into the service's status.
  expect(within(rrdp).getByLabelText('a-vm: nothing past end. b-vm: CentOS 7.9 ended 2024-06-30.')).toHaveTextContent('1 of 2 EOL')
  expect(rrdp).not.toHaveTextContent(/\bEOL\b.*\bEOL\b/)
  expect(within(rrdp).queryByText('EOL', { exact: true })).toBeNull()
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
  expect(head).toHaveTextContent('CriticalityEOLEnds soonSupportedUnknown')
  expect(rows.map((r) => r.textContent)).toEqual([
    'Critical2001',
    'High5000',
    'Moderate0010',
    'Low0000',
    'Not assessed1100',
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
  expect(within(panel).getByRole('columnheader', { name: 'Unplanned, Oct–Dec 2026' })).toBeInTheDocument()
  const rows = within(panel).getAllByRole('row').slice(1)
  expect(rows.map((r) => r.textContent)).toEqual([
    'Ops87131% 5 of 16',
    'Network100No tickets',
    'Unassigned22033% 1 of 3',
  ])
  expect(within(panel).getByRole('link', { name: /^Ops: 8 records, 7 EOL, 1 Ends soon/ })).toHaveAttribute(
    'href',
    '/priorities?team_id=ops&focus_page=&focus_expanded=&focus_kind=&focus_q=&focus_rule=#where-to-focus',
  )
  expect(within(rows[0]).getByText('7')).toHaveClass('text-error')
  expect(within(rows[1]).getAllByText('0')[0]).toHaveClass('text-text-muted')
  expect(panel).toHaveTextContent("Unassigned: irrd-sjc and irrd.sea have no owning team. Set one on each record's Details tab.")
  expect(within(panel).getByRole('link', { name: 'irrd-sjc' })).toHaveAttribute('href', '/edit/platform/irrd-sjc-vm')
  expect(within(panel).getByRole('link', { name: 'irrd.sea' })).toHaveAttribute('href', '/edit/service/irrd-sea')
})
