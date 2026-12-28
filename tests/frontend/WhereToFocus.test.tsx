import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { homeView, META, mockApi, prioritiesView, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const chip = (label: string, text: string, over: Record<string, unknown> = {}) => ({
  installation_id: label.toLowerCase().replace(/\W+/g, '-'),
  label,
  support_ends_band: 'red',
  support_end_date: '2024-06-30',
  text,
  ...over,
})

const CENTOS = 'CentOS 7.9: Support ended (2024-06-30)'
const DOCKER = 'Docker 26.1.4: Support ended (2025-02-17)'
const PG = 'PostgreSQL 9.0.1: Support ended (2015-10-08) on IRRd IAD, IRRd SEA'

const row = (id: string, over: Record<string, unknown> = {}) => ({
  item_type: 'platform',
  item_id: id,
  display_name: id,
  business_criticality: 'high',
  rule: 'critical_lifecycle',
  chips: [chip('CentOS 7.9', CENTOS), chip('Docker 26.1', DOCKER, { support_end_date: '2025-02-17' })],
  oldest_end_date: '2024-06-30',
  oldest_months: 29,
  oldest_past: true,
  facts_text: null,
  why: [{ code: 'support_ended', support_ends_band: 'red', count: 2, text: '2 past end', versions: [CENTOS, DOCKER] }],
  tags: [],
  ...over,
})

const LIFECYCLE = Array.from({ length: 11 }, (_, n) => row(`vm${String(n + 1).padStart(2, '0')}`))
const IRRD = row('IRRd', {
  item_type: 'service',
  chips: [chip('PostgreSQL 9.0', PG)],
  why: [
    { code: 'support_ended', support_ends_band: 'red', count: 1, text: '1 past end', versions: [PG] },
    { code: 'support_ends_soon', support_ends_band: 'amber', count: 1, text: '1 ends soon', versions: ['Python 3.11: Support ends within 6 months (2027-04-01)'] },
  ],
  oldest_end_date: '2015-10-08',
  oldest_months: 134,
})
const IRRD_ALL = { ...IRRD, tags: [{ rule: 'jira_strain', text: 'Tickets: 17; Documentation: Basic' }] }
const RRDP = row('RRDP', {
  item_type: 'service',
  business_criticality: 'critical',
  rule: 'jira_strain',
  chips: [],
  why: [],
  oldest_end_date: null,
  oldest_months: null,
  oldest_past: false,
  facts_text: 'Tickets: 10; Documentation: Basic',
})

/** The backend groups, filters by "Show other rules", cuts to five and pages; the mock answers like it. */
function priorities(params: URLSearchParams) {
  const all = params.get('focus_all') === 'true'
  const expanded = params.get('focus_expanded') === 'true'
  const page = expanded ? Number(params.get('focus_page') ?? 1) : 1
  const records = [IRRD_ALL, ...LIFECYCLE].map((r) => (all ? r : { ...r, tags: [] }))
  const lifecycle = expanded ? (page === 1 ? records.slice(0, 10) : records.slice(10)) : records.slice(0, 5)
  const groups = [{ rule: 'critical_lifecycle', record_count: 12, rows: lifecycle }]
  if (all && page === 2) groups.push({ rule: 'jira_strain', record_count: 1, rows: [RRDP] })
  return prioritiesView({
    meta: { ...META, teams: [{ team_id: 'ops', display_name: 'Ops' }] },
    focus_all: all,
    focus_expanded: expanded,
    focus_count: all ? 13 : 12,
    focus_page: { page, page_size: expanded ? 10 : 5, total: all ? 13 : 12 },
    focus_groups: groups,
  })
}

test('Priorities lists the first five records grouped by rule, with Why, Oldest and record counts (D-51, D-53)', async () => {
  mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /where to focus/i })
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Priorities')
  expect(document.title).toBe('Priorities | TPS')
  expect(screen.getByRole('heading', { name: /Where to focus/ })).toHaveTextContent('12 records, most critical first')
  // The rule is a group heading with its count, never repeated per row.
  const group = (await within(section).findByText('Critical with lifecycle risk')).closest('th')!
  expect(group).toHaveAttribute('scope', 'colgroup')
  expect(group).toHaveTextContent('12 records')
  // Record, Criticality, Why, Oldest: no Software chips column (D-53).
  const head = within(section).getAllByRole('columnheader').map((h) => h.textContent)
  expect(head.slice(0, 4)).toEqual(['Record', 'Criticality', 'Why', 'Oldest'])
  expect(within(section).queryByRole('columnheader', { name: 'Software' })).toBeNull()
  expect(within(section).getAllByRole('row', { name: /^(vm\d+|IRRd)/ })).toHaveLength(5)
  // A Why count's accessible name is the versions; it is focusable.
  const why = within(section).getByLabelText(PG)
  expect(why).toHaveTextContent('1 past end')
  expect(why).toHaveAttribute('tabindex', '0')
  expect(within(section).getByText('1 ends soon')).toBeInTheDocument()
  expect(within(section).getAllByLabelText(`${CENTOS}; ${DOCKER}`)).toHaveLength(4)
  expect(within(section).getAllByText('Jun 2024, 29 mo')).toHaveLength(4)
  expect(section).toHaveTextContent('Showing the 5 most critical of 12 records')
  expect(within(section).queryByRole('navigation', { name: 'Pagination' })).toBeNull()
})

test('Show all pages at ten, Show other rules adds tags and groups; both are kept in view state', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /where to focus/i })
  await userEvent.click(within(section).getByRole('button', { name: 'Show all 12' }))
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('focus_expanded')).toBe('true')
  expect(await within(section).findAllByRole('row', { name: /^(vm\d+|IRRd)/ })).toHaveLength(10)

  await userEvent.click(within(section).getByRole('checkbox', { name: 'Show other rules' }))
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('focus_all')).toBe('true')
  expect(await within(section).findByLabelText('Heavy Jira activity: Tickets: 17; Documentation: Basic')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: /Where to focus/ })).toHaveTextContent('13 records')

  await userEvent.click(within(section).getByRole('button', { name: 'Next' }))
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('focus_page')).toBe('2')
  expect((await within(section).findByText('Heavy Jira activity')).closest('th')).toHaveTextContent('1 record')
  // A rule with no findings shows its facts in the Why cell.
  expect(within(section).getByText('Tickets: 10; Documentation: Basic')).toBeInTheDocument()
  expect(within(section).getByRole('row', { name: /RRDP/ })).toHaveTextContent('None')
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({
    focus_all: '1',
    focus_page: '2',
    focus_expanded: '1',
  })

  await userEvent.click(within(section).getByRole('button', { name: 'Show the first 5' }))
  const last = api.find('GET', '/report/priorities').at(-1)!.params
  expect([last.get('focus_expanded'), last.get('focus_page')]).toEqual([null, '1'])
})

test('Where to focus says why it is empty', async () => {
  mockApi({ 'GET /report/priorities': () => prioritiesView() })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /where to focus/i })
  expect(within(section).getByText(/No record has a default suggestion/)).toBeInTheDocument()
  expect(within(section).queryByRole('button', { name: /Show all/ })).toBeNull()
})

test('the data gaps line counts Missing data for the team, links to it and hides at 0 (D-53)', async () => {
  mockApi({ 'GET /report/priorities': () => prioritiesView() })
  const { unmount } = renderApp('/priorities')
  const line = await screen.findByRole('link', { name: /data gaps weaken this page/ })
  expect(line).toHaveAttribute('href', '/missing-data')
  expect(line).toHaveTextContent(
    '15 data gaps weaken this page: 4 versions without support dates, 2 records with criticality Not assessed, 9 critical records with other assessment gaps.Fix on Missing data',
  )
  // The line comes before Where to focus.
  const section = screen.getByRole('region', { name: /where to focus/i })
  expect(line.compareDocumentPosition(section) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  unmount()
  const none = { support_dates: 0, criticality: 0, other_dimensions: 0, jira_component: 0, total: 0 }
  mockApi({ 'GET /report/priorities': () => prioritiesView({ gaps: none }) })
  renderApp('/priorities')
  await screen.findByRole('region', { name: /where to focus/i })
  expect(screen.queryByRole('link', { name: /data gaps/ })).toBeNull()
})

test('Priorities filters by team only, its own view state; changing it returns to the first focus page', async () => {
  sessionStorage.setItem('tps:view:priorities', JSON.stringify({ focus_page: '2', focus_expanded: '1' }))
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'net' }))
  const api = mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities')
  await screen.findByRole('region', { name: /where to focus/i })
  // Summary's team is its own (D-53).
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('team_id')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  const last = api.find('GET', '/report/priorities').at(-1)!.params
  expect([last.get('team_id'), last.get('focus_page')]).toEqual(['ops', '1'])
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
  expect(JSON.parse(sessionStorage.getItem('tps:view:summary')!)).toEqual({ team_id: 'net' })
})

test('a link from a list page or the headline sets Priorities to its team, with the records it counted', async () => {
  sessionStorage.setItem('tps:view:priorities', JSON.stringify({ focus_all: '1', focus_page: '2', focus_expanded: '1' }))
  const api = mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities?team_id=ops&focus_all=&focus_page=&focus_expanded=#where-to-focus')
  await screen.findByRole('region', { name: /where to focus/i })
  const last = api.find('GET', '/report/priorities').at(-1)!.params
  expect([last.get('team_id'), last.get('focus_page')]).toEqual(['ops', '1'])
  expect(last.get('focus_all')).toBeNull()
  expect(last.get('focus_expanded')).toBeNull()
  expect(screen.getByRole('checkbox', { name: 'Show other rules' })).not.toBeChecked()
})

test('Summary\'s headline opens Where to focus on Priorities for the same team', async () => {
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'ops' }))
  mockApi({
    'GET /report/home': () =>
      homeView({ headline: { record_count: 12, rule: 'critical_lifecycle', rule_count: 12, text: '12 critical records have lifecycle risk' } }),
    'GET /report/priorities': (c) => priorities(c.params),
  })
  renderApp('/')
  await userEvent.click(await screen.findByRole('link', { name: '12 critical records have lifecycle risk' }))
  expect(await screen.findByRole('region', { name: /where to focus/i })).toBeInTheDocument()
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
})
