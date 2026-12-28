import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { homeView, META, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const chip = (label: string, text: string, over: Record<string, unknown> = {}) => ({
  installation_id: label.toLowerCase().replace(/\W+/g, '-'),
  label,
  support_ends_band: 'red',
  support_end_date: '2024-06-30',
  text,
  ...over,
})

const row = (id: string, over: Record<string, unknown> = {}) => ({
  item_type: 'platform',
  item_id: id,
  display_name: id,
  business_criticality: 'high',
  rule: 'critical_lifecycle',
  chips: [
    chip('CentOS 7.9', 'CentOS 7.9: Support ended (2024-06-30)'),
    chip('Docker 26.1', 'Docker 26.1.4: Support ended (2025-02-17)', { support_end_date: '2025-02-17' }),
  ],
  oldest_end_date: '2024-06-30',
  oldest_months: 29,
  oldest_past: true,
  facts_text: null,
  tags: [],
  ...over,
})

const LIFECYCLE = Array.from({ length: 9 }, (_, n) => row(`vm${n + 1}`))
const IRRD = row('IRRd', {
  item_type: 'service',
  chips: [chip('PostgreSQL 9.0', 'PostgreSQL 9.0.1: Support ended (2015-10-08) on IRRd IAD, IRRd SEA')],
  oldest_end_date: '2015-10-08',
  oldest_months: 134,
})
const IRRD_ALL = { ...IRRD, tags: [{ rule: 'jira_strain', text: 'Tickets: 17; Documentation: Basic' }] }
const RRDP = row('RRDP', {
  item_type: 'service',
  business_criticality: 'critical',
  rule: 'jira_strain',
  chips: [],
  oldest_end_date: null,
  oldest_months: null,
  oldest_past: false,
  facts_text: 'Tickets: 10; Documentation: Basic',
})

/** The backend groups, filters by "Show other rules" and pages; the mock answers like it. */
function home(params: URLSearchParams) {
  const all = params.get('focus_all') === 'true'
  const page = Number(params.get('focus_page') ?? 1)
  return homeView({
    meta: { ...META, teams: [{ team_id: 'ops', display_name: 'Ops' }] },
    headline: { record_count: 10, rule: 'critical_lifecycle', rule_count: 10, text: '10 critical records have lifecycle risk' },
    focus_all: all,
    focus_count: all ? 11 : 10,
    focus_page: { page, page_size: 10, total: all ? 11 : 10 },
    focus_groups:
      page === 2
        ? [{ rule: 'jira_strain', record_count: 1, rows: [RRDP] }]
        : [{ rule: 'critical_lifecycle', record_count: 10, rows: [...LIFECYCLE, all ? IRRD_ALL : IRRD] }],
  })
}

test('Where to focus is a table of records grouped by rule, with chips, oldest end and record counts (D-51)', async () => {
  mockApi({ 'GET /report/home': (c) => home(c.params) })
  renderApp('/')
  const section = await screen.findByRole('region', { name: /where to focus/i })
  // Counts are records, as the headline counts them.
  expect(screen.getByRole('heading', { name: /Where to focus/ })).toHaveTextContent('10 records')
  expect(screen.getByRole('link', { name: '10 critical records have lifecycle risk' })).toBeInTheDocument()
  // The rule is a group heading with its count, never repeated per row.
  const group = (await within(section).findByText('Critical with lifecycle risk')).closest('th')!
  expect(group).toHaveAttribute('scope', 'colgroup')
  expect(group).toHaveTextContent('10 records')
  expect(within(section).getAllByText('Critical with lifecycle risk')).toHaveLength(1)
  expect(within(section).getAllByRole('row', { name: /^vm\d/ })).toHaveLength(9)
  // A chip's accessible name is the full sentence; it is focusable.
  const pg = within(section).getByLabelText('PostgreSQL 9.0.1: Support ended (2015-10-08) on IRRd IAD, IRRd SEA')
  expect(pg).toHaveTextContent('PostgreSQL 9.0')
  expect(pg).toHaveAttribute('tabindex', '0')
  expect(within(section).getAllByLabelText('CentOS 7.9: Support ended (2024-06-30)')).toHaveLength(9)
  expect(within(section).getAllByText('Jun 2024, 29 mo')).toHaveLength(9)
  expect(within(section).getAllByText(/Oldest support end June 2024, 29 months ago/)).toHaveLength(9)
  expect(within(section).queryByText('Heavy Jira activity')).toBeNull()
  // 10 records fit one page: no paging.
  expect(within(section).queryByRole('navigation', { name: 'Pagination' })).toBeNull()
})

test('Show other rules adds tags and groups; both settings are kept in view state', async () => {
  const api = mockApi({ 'GET /report/home': (c) => home(c.params) })
  renderApp('/')
  const section = await screen.findByRole('region', { name: /where to focus/i })
  await userEvent.click(within(section).getByRole('checkbox', { name: 'Show other rules' }))
  expect(api.find('GET', '/report/home').at(-1)!.params.get('focus_all')).toBe('true')
  // The tag sits in the row (once per layout: a column when wide, in the Software cell when narrow).
  const tags = await within(section).findAllByLabelText('Heavy Jira activity: Tickets: 17; Documentation: Basic')
  expect(tags.length).toBeGreaterThan(0)
  expect(screen.getByRole('heading', { name: /Where to focus/ })).toHaveTextContent('11 records')

  await userEvent.click(within(section).getByRole('button', { name: 'Next' }))
  expect(api.find('GET', '/report/home').at(-1)!.params.get('focus_page')).toBe('2')
  expect((await within(section).findByText('Heavy Jira activity')).closest('th')).toHaveTextContent('1 record')
  // A rule with no findings shows its facts in the Software slot.
  expect(within(section).getByText('Tickets: 10; Documentation: Basic')).toBeInTheDocument()
  expect(within(section).getByRole('row', { name: /RRDP/ })).toHaveTextContent('None')
  expect(JSON.parse(sessionStorage.getItem('tps:view:overview')!)).toMatchObject({ focus_all: '1', focus_page: '2' })
})

test('Where to focus says why it is empty', async () => {
  mockApi({ 'GET /report/home': () => homeView({ focus_groups: [], focus_count: 0, headline: null }) })
  renderApp('/')
  const section = await screen.findByRole('region', { name: /where to focus/i })
  expect(within(section).getByText(/No record has a default suggestion/)).toBeInTheDocument()
})

test('Overview filters by team only; changing it returns to the first focus page (D-46)', async () => {
  sessionStorage.setItem('tps:view:overview', JSON.stringify({ focus_page: '2' }))
  const api = mockApi({ 'GET /report/home': (c) => home(c.params) })
  renderApp('/')
  await screen.findByRole('region', { name: /where to focus/i })
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  expect(screen.queryByRole('menuitemradio', { name: 'Services' })).toBeNull()
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  const last = api.find('GET', '/report/home').at(-1)!.params
  expect([last.get('team_id'), last.get('focus_page'), last.get('kind')]).toEqual(['ops', '1', null])
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
})

test('a link from a list page sets Overview to its team, with the records it counted', async () => {
  sessionStorage.setItem('tps:view:overview', JSON.stringify({ focus_all: '1', focus_page: '2' }))
  const api = mockApi({ 'GET /report/home': (c) => home(c.params) })
  renderApp('/?team_id=ops&focus_all=&focus_page=')
  await screen.findByRole('region', { name: /where to focus/i })
  const last = api.find('GET', '/report/home').at(-1)!.params
  expect([last.get('team_id'), last.get('focus_page')]).toEqual(['ops', '1'])
  expect(last.get('focus_all')).toBeNull()
  expect(screen.getByRole('checkbox', { name: 'Show other rules' })).not.toBeChecked()
})
