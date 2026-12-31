import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, currentLocation, inst, META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

// D-80: Updates available splits into same release line and newer release line.

beforeEach(() => sessionStorage.clear())

const CARDS = SUMMARY.map((c) =>
  c.status === 'update' ? { ...c, count: 3, total: 4, names: ['A', 'B', 'C'], same_line_count: 2, newer_line_count: 2 } : { ...c, total: 4 },
)

const RHEL_ITEM = {
  installation_id: 'os',
  product_display_name: 'RHEL',
  recorded_version: '8.10',
  update_to: null,
  update_basis: 'upstream',
  chart_version: null,
  newer_line_release: '10.3',
  unconfirmed: false,
  same_line: false,
  newer_line: true,
}

const platformsView = {
  meta: META,
  summary: CARDS,
  status: null,
  criticality: null,
  software: null,
  upgrades: false,
  platform_rollup: ROLLUP,
  installation_rollup: ROLLUP,
  focus_count: 0,
  page: { page: 1, page_size: 50, total: 1 },
  rows: [
    {
      platform_id: 'b',
      display_name: 'B',
      category: 'vm',
      platform_model: 'layered',
      expandable: true,
      team_id: 'ops',
      team_name: 'Ops',
      jira_component: null,
      installations: [inst({ installation_id: 'os', product_display_name: 'RHEL', recorded_version: '8.10', newer_line_release: '10.3', newer_line_update: true })],
      assessment: ASSESSMENT,
      lifecycle_status: 'supported',
      support_ends_band: 'green',
      earliest_support_end_date: '2029-05-31',
      has_confirmed_update: true,
      update_count: 1,
      updates: [RHEL_ITEM],
      unknown_evidence_count: 0,
      sort_key: [],
    },
  ],
}

test('the Updates available card shows its overlapping breakdown, each part filtering the list', async () => {
  const api = mockApi({ 'GET /report/overview/platforms': () => platformsView })
  renderApp('/platforms')
  await screen.findByRole('table')
  const summary = screen.getByLabelText('Summary')
  // The number still opens all updates.
  expect(within(summary).getByRole('button', { name: /^Updates available: 3 of 4 platforms/ })).toBeInTheDocument()
  const same = within(summary).getByRole('button', { name: /^2 platforms with an update in the same release line/ })
  expect(same).toHaveTextContent('2 same line')
  expect(same).toHaveTextContent('same release line')
  // The tooltip says the parts overlap, in one sentence, with no patch or security wording.
  const tip = within(summary).getByLabelText(/can add up to more than the total/)
  expect(tip.getAttribute('aria-label')).not.toMatch(/patch|security/i)
  await userEvent.click(same)
  await waitFor(() => expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('updates')).toBe('same_line'))
  expect(currentLocation).toContain('updates=same_line')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Updates: Same release line')
  expect(within(summary).getByRole('button', { name: /same release line. Clear filter/ })).toHaveAttribute('aria-pressed', 'true')
})

test('Updates is in the filter menu with a removable chip', async () => {
  const api = mockApi({ 'GET /report/overview/platforms': () => platformsView })
  renderApp('/platforms')
  await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Newer release line' }))
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('updates')).toBe('newer_line')
  const chips = screen.getByLabelText('Active filters')
  expect(chips).toHaveTextContent('Updates: Newer release line')
  await userEvent.click(within(chips).getByRole('button', { name: 'Remove filter Updates: Newer release line' }))
  await waitFor(() => expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('updates')).toBeNull())
})

test('a newer-release-line-only update reads in the parentheses style in the hover', async () => {
  mockApi({ 'GET /report/overview/platforms': () => platformsView })
  renderApp('/platforms')
  const rows = (await screen.findAllByRole('row')).slice(1)
  expect(within(rows[0]).getByRole('button', { name: '1 update for B: RHEL 8.10 (10.3)' })).toHaveTextContent('1 update')
})

test('Software offers Kind and Updates, each sent to the API', async () => {
  const api = mockApi({
    'GET /report/overview/software': () => ({
      meta: META,
      summary: CARDS,
      status: null,
      upgrades: false,
      installation_rollup: ROLLUP,
      focus_count: 0,
      page: { page: 1, page_size: 50, total: 0 },
      rows: [],
    }),
  })
  renderApp('/software?kind=helm-chart')
  await waitFor(() => expect(api.find('GET', '/report/overview/software').at(-1)!.params.get('kind')).toBe('helm-chart'))
  expect(await screen.findByLabelText('Active filters')).toHaveTextContent('Kind: Helm charts')
  // D-81: Kind is a row of quick chips (as on the Catalog), not a filter-menu group.
  expect(screen.getByRole('button', { name: /^Helm charts/ })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: /^Container images/ }))
  expect(api.find('GET', '/report/overview/software').at(-1)!.params.get('kind')).toBe('image')
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  expect(screen.queryByRole('menuitemradio', { name: 'Container images' })).toBeNull()
})
