import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { homeView, META, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const finding = {
  code: 'support_ended',
  installation_id: 'db',
  product_id: 'postgresql',
  product_display_name: 'PostgreSQL',
  recorded_version: '10.4',
  lifecycle_status: 'eol',
  support_ends_band: 'red',
  support_end_date: '2022-11-10',
  support_end_rule: 'vendor',
  instance_ids: ['irrd-sea', 'irrd-ams'],
  instance_names: ['IRRd SEA', 'IRRd AMS'],
  installation_count: 1,
}

const DEFAULT_ITEM = {
  item_type: 'service',
  item_id: 'irrd',
  display_name: 'IRRD',
  suggestions: [
    {
      rule: 'critical_lifecycle',
      default_visible: true,
      facts: [{ code: 'business_criticality', value: 'Critical' }],
      findings: [finding],
    },
  ],
}
const OTHER_ITEMS = [
  {
    ...DEFAULT_ITEM,
    suggestions: [
      ...DEFAULT_ITEM.suggestions,
      {
        rule: 'jira_strain',
        default_visible: false,
        facts: [
          { code: 'tickets', value: '8' },
          { code: 'unplanned', value: '4 of 8 (50%)' },
        ],
        findings: [],
      },
    ],
  },
  {
    item_type: 'service',
    item_id: 'quiet',
    display_name: 'QUIET',
    suggestions: [{ rule: 'assessment_gap', default_visible: false, facts: [{ code: 'tickets', value: '5' }], findings: [] }],
  },
]

/** The backend filters by "Show other rules" and pages; the mock answers like it. */
function home(params: URLSearchParams) {
  const all = params.get('focus_all') === 'true'
  return homeView({
    meta: { ...META, teams: [{ team_id: 'ops', display_name: 'Ops' }] },
    focus_all: all,
    focus_count: all ? 3 : 1,
    focus_page: { page: Number(params.get('focus_page') ?? 1), page_size: 5, total: all ? 12 : 1 },
    where_to_focus: all ? OTHER_ITEMS : [DEFAULT_ITEM],
  })
}

test('Overview asks the backend for other rules and focus pages; both are kept in view state', async () => {
  const api = mockApi({ 'GET /report/home': (c) => home(c.params) })
  renderApp('/')
  const section = await screen.findByRole('region', { name: /where to focus/i })
  expect(await within(section).findByText('Critical with lifecycle risk')).toBeInTheDocument()
  expect(within(section).queryByText('Heavy Jira activity')).toBeNull()
  // D-46: Needs attention left Overview, so each suggestion shows its findings.
  expect(within(section).getByText(/PostgreSQL 10\.4/)).toBeInTheDocument()
  expect(within(section).queryByText(/in Needs attention/)).toBeNull()
  expect(screen.getByRole('heading', { name: /Where to focus/ })).toHaveTextContent('1 suggestion')

  await userEvent.click(within(section).getByRole('checkbox', { name: 'Show other rules' }))
  expect(await within(section).findByText('Heavy Jira activity')).toBeInTheDocument()
  expect(within(section).getByText('4 of 8 (50%)')).toBeInTheDocument()
  expect(within(section).getByText('QUIET')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: /Where to focus/ })).toHaveTextContent('3 suggestions')
  expect(api.find('GET', '/report/home').at(-1)!.params.get('focus_all')).toBe('true')

  await userEvent.click(within(section).getByRole('button', { name: 'Next' }))
  expect(api.find('GET', '/report/home').at(-1)!.params.get('focus_page')).toBe('2')
  expect(JSON.parse(sessionStorage.getItem('tps:view:overview')!)).toMatchObject({ focus_all: '1', focus_page: '2' })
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

test('a link from a list page sets Overview to its team, with the default suggestions it counted', async () => {
  sessionStorage.setItem('tps:view:overview', JSON.stringify({ focus_all: '1', focus_page: '2' }))
  const api = mockApi({ 'GET /report/home': (c) => home(c.params) })
  renderApp('/?team_id=ops&focus_all=&focus_page=')
  await screen.findByRole('region', { name: /where to focus/i })
  const last = api.find('GET', '/report/home').at(-1)!.params
  expect([last.get('team_id'), last.get('focus_page')]).toEqual(['ops', '1'])
  expect(last.get('focus_all')).toBeNull()
  expect(screen.getByRole('checkbox', { name: 'Show other rules' })).not.toBeChecked()
})
