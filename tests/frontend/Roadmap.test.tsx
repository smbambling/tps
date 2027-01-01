import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { homeView, mockApi, prioritiesView, renderApp, ROADMAP } from './helpers'

beforeEach(() => sessionStorage.clear())

const open = async (path = '/priorities') => {
  mockApi({ 'GET /report/priorities': () => prioritiesView(), 'GET /report/home': () => homeView() })
  renderApp(path)
  return screen.findByRole('region', { name: /^Support roadmap/ })
}

test('the Support roadmap sits between the data gaps line and Where to focus, quarters from the backend, no Past end (D-54)', async () => {
  const panel = await open()
  const regions = screen.getAllByRole('region').map((r) => r.getAttribute('aria-labelledby'))
  expect(regions.indexOf('support-roadmap')).toBeLessThan(regions.indexOf('where-to-focus'))
  const heads = within(panel.querySelector('thead')!).getAllByRole('columnheader').map((h) => h.textContent)
  expect(heads).toEqual(['Row', 'Q1', 'Q2', 'Q3', 'Q4', '2028+', 'Support ends'])
  // Each layout's cells stay in the row with only their content hidden (M45): a hidden cell would
  // shift the cells after it into the wrong columns.
  const cells = within(panel.querySelector('thead')!).getAllByRole('columnheader')
  expect(cells[1]).toHaveClass('@max-3xl:*:hidden')
  expect(cells[6]).toHaveClass('@3xl:*:hidden')
  expect(panel.querySelectorAll('col')).toHaveLength(7)
  expect(panel).toHaveTextContent('Services1 service')
  expect(panel).toHaveTextContent('Platforms by OS and orchestration8 platforms')
  expect(panel).toHaveTextContent('software past its end is in Where to focus')
})

test('no support end ahead: one muted line instead of the table', async () => {
  mockApi({ 'GET /report/priorities': () => prioritiesView({ roadmap: { ...ROADMAP, services: [], platforms: [], platform_count: 0, service_count: 0 } }) })
  renderApp('/priorities')
  const panel = await screen.findByRole('region', { name: /^Support roadmap/ })
  expect(panel).toHaveTextContent('No support ends ahead. Software already past its end is in Where to focus.')
  expect(within(panel).queryByRole('table')).toBeNull()
})

test('a service row opens the service; its ends carry the versions in the hover', async () => {
  const panel = await open()
  const link = within(panel).getByRole('link', { name: 'IRRd: open the service' })
  expect(link).toHaveAttribute('href', '/services/irrd')
  const row = link.closest('tr')!
  expect(await within(row).findByText('High, 1 no date')).toBeInTheDocument()
  expect(row).not.toHaveTextContent('past end')
  // Another product than the row's: named in full, with its date.
  expect(within(row).getAllByLabelText('PostgreSQL 15: support ends 2027-11-11 on 1 instance')[0]).toHaveTextContent('PostgreSQL 15Nov 11')
})

test('platform rows group by OS and orchestration, open Platforms filtered to the software, and fold past two ends', async () => {
  sessionStorage.setItem('tps:view:priorities', JSON.stringify({ team_id: 'ops' }))
  const panel = await open()
  const rhel = within(panel).getByRole('link', { name: 'RHEL: open Platforms filtered to RHEL' })
  expect(rhel).toHaveAttribute('href', '/platforms?status=&team_id=ops&q=&page=&criticality=&software=rhel&version=&category=&upgrades=&updates=')
  expect(rhel.closest('tr')).toHaveTextContent('OS, 3 platforms, 1 of 3 no date')
  const os = within(panel).getByRole('link', { name: 'OpenShift: open Platforms filtered to OpenShift' }).closest('tr')!
  expect(os).toHaveTextContent('Orchestration, 4 platforms')
  // jsdom has no container queries: the folded cell renders too, after the quarter cells.
  // The row's own product shows its version only; two chips, then +1 with the rest in its hover.
  expect(within(os).getAllByLabelText('OpenShift 4.20: support ends 2027-04-21 on 1 platform')[0]).toHaveTextContent('4.20Apr 21')
  expect(within(os).getAllByLabelText('RHEL 9.4: support ends 2027-05-31 on 1 platform')[0]).toHaveTextContent('RHEL 9.4May 31')
  expect(within(os).getAllByLabelText('etcd 3.5: support ends 2027-06-01 on 1 platform')[0]).toHaveTextContent('+1')
  expect(within(os).getAllByLabelText('OpenShift 4.22: support ends 2029-03-01 on 2 platforms')[0]).toHaveTextContent('Mar 2029')
  // Other platforms is not a link: its hover names them.
  const other = within(panel).getByLabelText('Other platforms: appliance')
  expect(other.closest('a')).toBeNull()
  expect(within(other.closest('tr')!).getAllByLabelText('PostgreSQL 17: support ends 2029-11-08 on 1 platform')[0]).toHaveTextContent('Nov 2029')
})

test('Roadmap at a glance opens Priorities at the Support roadmap for the same team', async () => {
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'ops' }))
  const api = mockApi({ 'GET /report/priorities': () => prioritiesView(), 'GET /report/home': () => homeView() })
  renderApp('/')
  const glance = await screen.findByRole('region', { name: /^Roadmap at a glance/ })
  await userEvent.click(within(glance).getByRole('link', { name: /^Q2: 1 record/ }))
  expect(await screen.findByRole('region', { name: /^Support roadmap/ })).toBeInTheDocument()
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('team_id')).toBe('ops')
  // D-62: the tile's quarter is picked.
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('roadmap_quarters')).toBe('2027-Q2')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
})

test('Roadmap at a glance: Past end opens Where to focus on Priorities for the same team (D-56)', async () => {
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'ops' }))
  mockApi({ 'GET /report/priorities': () => prioritiesView(), 'GET /report/home': () => homeView() })
  renderApp('/')
  const glance = await screen.findByRole('region', { name: /^Roadmap at a glance/ })
  const past = within(glance).getByRole('link', { name: /^Past end: 10 records/ })
  expect(past).toHaveAttribute('href', '/priorities?team_id=ops&focus_page=&focus_expanded=&focus_kind=&focus_q=&focus_rule=&focus_exploited=#where-to-focus')
  expect(within(glance).getByRole('link', { name: /^Q2: 1 record/ })).toHaveAttribute('href', '/priorities?team_id=ops&roadmap_quarters=2027-Q2#support-roadmap')
  await userEvent.click(past)
  expect(await screen.findByRole('region', { name: /^Where to focus/ })).toBeInTheDocument()
})


// --- Quarter chips and the sort (D-62) ---

/** The backend narrows; the mock answers like it: only the picked columns, their ends, and the rows with one. */
function narrowed(params: URLSearchParams) {
  const keys = (params.get('roadmap_quarters') ?? '').split(',').filter(Boolean)
  const all = keys.length === 0
  const idx = ROADMAP.quarters.map((q, n) => (all || keys.includes(q.key) ? n : -1)).filter((n) => n >= 0)
  const later = all || keys.includes('later')
  const cut = (r: (typeof ROADMAP.services)[number]) => ({
    ...r,
    quarters: idx.map((n) => r.quarters[n]),
    later: later ? r.later : [],
  })
  const has = (r: ReturnType<typeof cut>) => r.later.length > 0 || r.quarters.some((c) => c.length > 0)
  const services = ROADMAP.services.map(cut).filter(has)
  const platforms = ROADMAP.platforms.map(cut).filter(has)
  return prioritiesView({
    roadmap: {
      ...ROADMAP,
      chips: ROADMAP.chips.map((c) => ({ ...c, picked: !all && keys.includes(c.key) })),
      sort: params.get('roadmap_sort') ?? 'default',
      quarters: idx.map((n) => ROADMAP.quarters[n]),
      later_shown: later,
      services,
      platforms,
      service_count: services.length,
      platform_count: platforms.reduce((n, r) => n + (r as unknown as { records: unknown[] }).records.length, 0),
    },
  })
}

const last = (api: ReturnType<typeof mockApi>) => api.find('GET', '/report/priorities').at(-1)!.params

const heads = (panel: HTMLElement) =>
  within(panel.querySelector('thead')!).getAllByRole('columnheader').map((h) => h.textContent)

test('a quarter chip toggles and is sent; only its column and rows show; All clears (D-62)', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => narrowed(c.params) })
  renderApp('/priorities')
  const panel = await screen.findByRole('region', { name: /^Support roadmap/ })
  const group = within(panel).getByRole('group', { name: 'Quarters' })
  expect(within(group).getAllByRole('button').map((b) => b.textContent)).toEqual(['All', 'Q1', 'Q2', 'Q3', 'Q4', '2028+'])
  expect(within(group).getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(within(group).getByRole('button', { name: 'Q2' }))
  expect(last(api).get('roadmap_quarters')).toBe('2027-Q2')
  await waitFor(() => expect(heads(panel)).toEqual(['Row', 'Q2', 'Support ends']))
  expect(within(group).getByRole('button', { name: 'Q2' })).toHaveAttribute('aria-pressed', 'true')
  expect(within(group).getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'false')
  // Only OpenShift ends in Q2 2027.
  expect(within(panel).getByRole('link', { name: /^OpenShift/ })).toBeInTheDocument()
  expect(within(panel).queryByRole('link', { name: /^IRRd/ })).toBeNull()
  expect(panel).toHaveTextContent('Platforms by OS and orchestration4 platforms')
  // A second chip adds its column, in timeline order.
  await userEvent.click(within(group).getByRole('button', { name: 'Q1' }))
  expect(last(api).get('roadmap_quarters')).toBe('2027-Q1,2027-Q2')
  await waitFor(() => expect(heads(panel)).toEqual(['Row', 'Q1', 'Q2', 'Support ends']))
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({ roadmap_quarters: '2027-Q1,2027-Q2' })
  // All clears the pick.
  await userEvent.click(within(group).getByRole('button', { name: 'All' }))
  expect(last(api).get('roadmap_quarters')).toBeNull()
  await waitFor(() => expect(heads(panel)).toEqual(['Row', 'Q1', 'Q2', 'Q3', 'Q4', '2028+', 'Support ends']))
})

test('picking every column is All', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => narrowed(c.params) })
  renderApp('/priorities?roadmap_quarters=2027-Q1,2027-Q2,2027-Q3,2027-Q4')
  const panel = await screen.findByRole('region', { name: /^Support roadmap/ })
  const group = within(panel).getByRole('group', { name: 'Quarters' })
  await waitFor(() => expect(within(group).getByRole('button', { name: 'Q4' })).toHaveAttribute('aria-pressed', 'true'))
  await userEvent.click(within(group).getByRole('button', { name: '2028+' }))
  expect(last(api).get('roadmap_quarters')).toBeNull()
})

test('later alone shows only the later column', async () => {
  mockApi({ 'GET /report/priorities': (c) => narrowed(c.params) })
  renderApp('/priorities?roadmap_quarters=later')
  const panel = await screen.findByRole('region', { name: /^Support roadmap/ })
  await waitFor(() => expect(heads(panel)).toEqual(['Row', '2028+', 'Support ends']))
})

test('no ends in the picked quarter: the narrowed empty line', async () => {
  mockApi({ 'GET /report/priorities': (c) => narrowed(c.params) })
  renderApp('/priorities?roadmap_quarters=2027-Q3')
  const panel = await screen.findByRole('region', { name: /^Support roadmap/ })
  expect(await within(panel).findByText('No support ends in Q3.')).toBeInTheDocument()
  expect(within(panel).queryByRole('table')).toBeNull()
  expect(within(panel).getByRole('group', { name: 'Quarters' })).toBeInTheDocument()
})

test('the sort is sent and kept; a team change keeps the quarters and the sort', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => narrowed(c.params) })
  renderApp('/priorities?roadmap_quarters=2027-Q2')
  const panel = await screen.findByRole('region', { name: /^Support roadmap/ })
  const sort = within(panel).getByRole('combobox', { name: 'Sort the Support roadmap' })
  expect(sort).toHaveValue('default')
  expect(last(api).get('roadmap_sort')).toBeNull()
  await userEvent.selectOptions(sort, 'soonest')
  expect(last(api).get('roadmap_sort')).toBe('soonest')
  await waitFor(() => expect(sort).toHaveValue('soonest'))
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({ roadmap_sort: 'soonest' })
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  await waitFor(() => expect(last(api).get('team_id')).toBe('ops'))
  expect([last(api).get('roadmap_quarters'), last(api).get('roadmap_sort')]).toEqual(['2027-Q2', 'soonest'])
})
