import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, currentLocation, inst, META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

beforeEach(() => sessionStorage.clear())

function platform(id: string, over: Record<string, unknown> = {}) {
  return {
    platform_id: id,
    display_name: id.toUpperCase(),
    category: 'vm',
    platform_model: 'layered',
    expandable: true,
    team_id: 'ops',
    team_name: 'Ops',
    jira_component: null,
    installations: [inst()],
    assessment: ASSESSMENT,
    lifecycle_status: 'supported',
    support_ends_band: 'green',
    earliest_support_end_date: '2027-11-11',
    has_confirmed_update: false,
    unknown_evidence_count: 0,
    sort_key: [],
    ...over,
  }
}

const CARDS = SUMMARY.map((c) =>
  c.status === 'red' ? { ...c, count: 1, total: 2, names: ['ZETA-VM'], parts: [{ kind: 'platform' as const, count: 1 }] } : { ...c, total: 2 },
)

const view = {
  meta: META,
  summary: CARDS,
  status: null,
  platform_rollup: ROLLUP,
  installation_rollup: ROLLUP,
  needs_attention: [],
  where_to_focus: [],
  page: { page: 1, page_size: 50, total: 2 },
  rows: [
    // Backend order: deliberately not alphabetical.
    platform('zeta-vm', { lifecycle_status: 'eol', support_ends_band: 'red', installations: [inst({ installation_id: 'os', product_display_name: 'RHEL', recorded_version: '7.9', lifecycle_status: 'eol', support_ends_band: 'red', update_to: '7.10' })] }),
    platform('alpha-okd-cluster', { platform_model: 'integrated', expandable: false, installations: [inst({ installation_id: 'okd', product_display_name: 'OKD', recorded_version: '4.14' })] }),
  ],
}

test('platform rows keep backend order, expand only when expandable, and show updates inline', async () => {
  mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/overview/platforms')
  const table = await screen.findByRole('table')
  const rows = within(table).getAllByRole('row').slice(1)
  expect(rows[0]).toHaveTextContent('ZETA-VM')
  expect(rows[1]).toHaveTextContent('ALPHA-OKD-CLUSTER')

  // Integrated suite: no expander, version inline.
  expect(within(rows[1]).queryByRole('button', { name: /expand/i })).toBeNull()
  expect(rows[1]).toHaveTextContent('4.14')
  // Never colour alone: each status is a shape plus a word, named for screen readers.
  expect(await within(rows[0]).findByLabelText('Lifecycle: EOL')).toHaveTextContent('EOL')
  expect(within(rows[0]).getByLabelText('Support ends: EOL').querySelector('[data-shape="octagon"]')).not.toBeNull()

  await userEvent.click(within(rows[0]).getByRole('button', { name: /expand zeta-vm/i }))
  expect(screen.getByText('RHEL')).toBeInTheDocument()
  expect(screen.getByLabelText('update available to 7.10')).toHaveTextContent('→ 7.10')
  expect(screen.getByText('7.9')).toBeInTheDocument()
})

test('column explanations are exposed as tooltips with aria labels', async () => {
  mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/overview/platforms')
  await screen.findByRole('table')
  expect(screen.getByLabelText(/^Support ends: When upstream support ends/)).toBeInTheDocument()
  expect(screen.getByLabelText(/^Lifecycle: Upstream support phase/)).toBeInTheDocument()
})

test('team filter is sent to the API and expansion survives in the URL', async () => {
  const api = mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/overview/platforms')
  await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('team_id')).toBe('ops')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
  await userEvent.click(screen.getByRole('button', { name: /expand zeta-vm/i }))
  expect(JSON.parse(sessionStorage.getItem('tps:view:overview:platforms')!)).toMatchObject({ team_id: 'ops', open: 'zeta-vm' })
})

test('software tab shows only the most-at-risk version', async () => {
  mockApi({
    'GET /report/overview/software': () => ({
      meta: META,
      summary: SUMMARY,
      status: null,
      installation_rollup: ROLLUP,
      needs_attention: [],
      page: { page: 1, page_size: 50, total: 1 },
      rows: [
        {
          product_id: 'postgresql',
          display_name: 'PostgreSQL',
          package_type: 'software',
          has_source: false,
          installation_count: 3,
          most_at_risk: inst({ recorded_version: '10.4', update_to: '10.23' }),
          installations: [],
        },
      ],
    }),
  })
  renderApp('/overview/software')
  const table = await screen.findByRole('table')
  const row = within(table).getAllByRole('row')[1]
  expect(row).toHaveTextContent('10.4')
  expect(row).toHaveTextContent('→ 10.23')
  expect(row).not.toHaveTextContent('+2')
  // A product with no source offers Add source, opening the catalog at its sources.
  expect(within(row).getByRole('link', { name: 'Add source' })).toHaveAttribute('href', '/catalog/postgresql?tab=sources')
})

test('a summary card filters the table by its status and shows as an active filter', async () => {
  const api = mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/overview/platforms')
  const card = await screen.findByRole('button', { name: /^EOL: 1 of 2 platforms/ })
  expect(card).toHaveTextContent('ZETA-VM')
  await userEvent.click(card)
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('status')).toBe('red')
  expect(currentLocation).toBe('/overview/platforms?status=red')
  expect(card).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'Remove filter Status: EOL' }))
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('status')).toBeNull()
})

test('switching tabs carries the status filter; sorting by name is plain and reversible', async () => {
  mockApi({
    'GET /report/overview/platforms': () => view,
    'GET /report/overview/services': () => ({ ...view, service_rollup: ROLLUP, rows: [], page: { page: 1, page_size: 50, total: 0 } }),
  })
  renderApp('/overview/platforms')
  const table = await screen.findByRole('table')
  await userEvent.click(within(table).getByRole('button', { name: /^Platform/ }))
  expect(within(table).getAllByRole('row')[1]).toHaveTextContent('ALPHA-OKD-CLUSTER')
  await userEvent.click(screen.getByRole('button', { name: /^EOL: 1 of 2/ }))
  await userEvent.click(screen.getByRole('tab', { name: 'Services' }))
  expect(currentLocation).toBe('/overview/services?status=red')
  expect(await screen.findByText('No matches for these filters')).toBeInTheDocument()
})
