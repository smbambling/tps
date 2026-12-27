import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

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
  const items = all ? OTHER_ITEMS : [DEFAULT_ITEM]
  return {
    meta: { ...META, teams: [{ team_id: 'ops', display_name: 'Ops' }] },
    kind: params.get('kind'),
    summary: SUMMARY,
    platform_rollup: ROLLUP,
    service_rollup: ROLLUP,
    installation_rollup: ROLLUP,
    focus_all: all,
    focus_count: all ? 3 : 1,
    focus_page: { page: Number(params.get('focus_page') ?? 1), page_size: 10, total: all ? 12 : 1 },
    where_to_focus: items,
    needs_attention_count: 1,
    needs_attention: [{ item_type: 'service', item_id: 'irrd', display_name: 'IRRD', findings: [finding] }],
  }
}

test('Home asks the backend for other rules and focus pages; both are kept in view state', async () => {
  const api = mockApi({ 'GET /report/home': (c) => home(c.params) })
  renderApp('/')
  const section = await screen.findByRole('region', { name: /where to focus/i })
  expect(await within(section).findByText('Critical with lifecycle risk')).toBeInTheDocument()
  expect(within(section).queryByText('Heavy Jira activity')).toBeNull()
  expect(within(section).getByText(/in Needs attention/)).toBeInTheDocument()

  await userEvent.click(within(section).getByRole('checkbox', { name: 'Show other rules' }))
  expect(await within(section).findByText('Heavy Jira activity')).toBeInTheDocument()
  expect(within(section).getByText('4 of 8 (50%)')).toBeInTheDocument()
  expect(within(section).getByText('QUIET')).toBeInTheDocument()
  expect(within(section).getByText('3')).toBeInTheDocument()
  expect(api.find('GET', '/report/home').at(-1)!.params.get('focus_all')).toBe('true')

  await userEvent.click(within(section).getByRole('button', { name: 'Next' }))
  expect(api.find('GET', '/report/home').at(-1)!.params.get('focus_page')).toBe('2')
  expect(JSON.parse(sessionStorage.getItem('tps:view:home')!)).toMatchObject({ focus_all: '1', focus_page: '2' })
})

test('Home filters by record kind beside Team; changing it returns to the first focus page', async () => {
  sessionStorage.setItem('tps:view:home', JSON.stringify({ focus_page: '2' }))
  const api = mockApi({ 'GET /report/home': (c) => home(c.params) })
  renderApp('/')
  await screen.findByRole('region', { name: /where to focus/i })
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Services' }))
  const last = api.find('GET', '/report/home').at(-1)!.params
  expect(last.get('kind')).toBe('service')
  expect(last.get('focus_page')).toBe('1')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Kind: Services')
  expect(JSON.parse(sessionStorage.getItem('tps:view:home')!)).toMatchObject({ kind: 'service' })
  await userEvent.click(screen.getByRole('button', { name: 'Remove filter Kind: Services' }))
  expect(api.find('GET', '/report/home').at(-1)!.params.get('kind')).toBeNull()
})

test('a link from Overview sets Home to its team and kind, with the default suggestions it counted', async () => {
  sessionStorage.setItem('tps:view:home', JSON.stringify({ kind: 'service', focus_all: '1', focus_page: '2' }))
  const api = mockApi({ 'GET /report/home': (c) => home(c.params) })
  renderApp('/?team_id=ops&kind=platform&focus_all=&focus_page=')
  await screen.findByRole('region', { name: /where to focus/i })
  const last = api.find('GET', '/report/home').at(-1)!.params
  expect([last.get('team_id'), last.get('kind'), last.get('focus_page')]).toEqual(['ops', 'platform', '1'])
  expect(last.get('focus_all')).toBeNull()
  expect(screen.getByRole('checkbox', { name: 'Show other rules' })).not.toBeChecked()
})
