import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { currentLocation, META, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const ref = (kind: 'platform' | 'service', record_id: string, display_name: string) => ({ kind, record_id, display_name })
const rec = (kind: 'platform' | 'service', record_id: string, display_name: string, over: Record<string, unknown> = {}) => ({
  ...ref(kind, record_id, display_name),
  team_name: 'Operations',
  business_criticality: 'not_assessed',
  not_assessed: [],
  ...over,
})

function view(over: Record<string, unknown> = {}) {
  return {
    meta: META,
    q: null,
    support_dates: {
      count: 2,
      total: 2,
      installation_count: 3,
      installation_total: 20,
      versions: [
        { product_id: 'irrd', product_display_name: 'IRRd', version: '4.2', has_source: true, installation_count: 1, records: [ref('service', 'irrd', 'IRRd')] },
        {
          product_id: 'rrdp',
          product_display_name: 'RRDP',
          version: '1.0',
          has_source: false,
          installation_count: 2,
          records: [ref('platform', 'a-vm', 'a-vm'), ref('service', 'rrdp', 'RRDP')],
        },
      ],
    },
    criticality: {
      count: 1,
      total: 1,
      records: [rec('platform', 'iad-okd', 'iad-okd-primary', { not_assessed: ['Observability', 'Documentation'] })],
    },
    other_dimensions: {
      count: 1,
      total: 1,
      records: [rec('platform', 'prom1', 'prom1.iad', { business_criticality: 'high', not_assessed: ['Single point of failure'] })],
    },
    jira_component: { count: 0, total: 0, records: [] },
    customer_facing: {
      count: 1,
      total: 1,
      records: [{ kind: 'service', record_id: 'rrdp', display_name: 'RRDP', team_name: 'Operations' }],
    },
    base_image_distro: { count: 0, total: 0, records: [] },
    ...over,
  }
}

test('Missing data sits in the Manage sidebar with one section per group, each row linking to its fix', async () => {
  mockApi({ 'GET /report/missing-data': () => view() })
  renderApp('/missing-data')
  const manage = screen.getByRole('navigation', { name: 'Manage' })
  expect(within(manage).getByRole('link', { name: 'Missing data' })).toHaveAttribute('href', '/missing-data')
  expect(manage).toHaveTextContent(/Inventory.*Catalog.*Jira import.*Missing data/)
  const dates = await screen.findByRole('region', { name: /^No support dates/ })
  expect(document.title).toBe('Missing data | TPS')
  expect(within(dates).getByRole('heading')).toHaveTextContent(/No support dates\s*3/)
  expect(dates).toHaveTextContent('3 installations of 20, 2 versions')
  expect(within(dates).getByRole('link', { name: 'IRRd 4.2' })).toHaveAttribute('href', '/products/irrd')
  expect(within(dates).getByRole('link', { name: 'a-vm' })).toHaveAttribute('href', '/platforms/a-vm')
  // With a source, open it; with none, Find sources.
  expect(within(dates).getByRole('link', { name: 'Open the sources of IRRd' })).toHaveAttribute('href', '/catalog/irrd?tab=sources')
  expect(within(dates).getByRole('link', { name: 'Find sources for RRDP' })).toHaveAttribute('href', '/catalog/rrdp?tab=sources&find=1')

  const crit = screen.getByRole('region', { name: /^Business criticality Not assessed/ })
  expect(crit).toHaveTextContent('Observability, Documentation')
  expect(within(crit).getByRole('link', { name: 'Assess iad-okd-primary' })).toHaveAttribute('href', '/edit/platform/iad-okd?tab=assessment')
  const other = screen.getByRole('region', { name: /^High or Critical/ })
  // Fit to width (M45): Team hides first in a narrow panel, and says so.
  expect(within(other).getByRole('columnheader', { name: 'Team' })).toHaveClass('@max-xl:hidden')
  expect(other).toHaveTextContent('Team hidden to fit')
  expect(other).toHaveTextContent('High')
  expect(other).toHaveTextContent('Single point of failure')
  // An empty section says so.
  const jira = screen.getByRole('region', { name: /^No Jira component/ })
  expect(jira).toHaveTextContent('Nothing missing')
  expect(within(jira).getByRole('heading')).toHaveTextContent(/No Jira component\s*0/)
  // D-53: services with Customer-facing Not assessed, fixed on the Details tab.
  const facing = screen.getByRole('region', { name: /^Customer-facing Not assessed/ })
  expect(within(facing).getByRole('heading')).toHaveTextContent(/Customer-facing Not assessed\s*1/)
  expect(within(facing).getByRole('link', { name: 'Set Customer-facing for RRDP' })).toHaveAttribute('href', '/edit/service/rrdp')
})

test('a Jira gap links to the record editor; search goes to the backend and no matches offers Clear filters', async () => {
  const api = mockApi({
    'GET /report/missing-data': (c) =>
      c.params.get('q') === 'zzz'
        ? view({
            q: 'zzz',
            support_dates: { count: 0, total: 2, installation_count: 0, installation_total: 20, versions: [] },
            criticality: { count: 0, total: 1, records: [] },
            other_dimensions: { count: 0, total: 1, records: [] },
            customer_facing: { count: 0, total: 1, records: [] },
          })
        : c.params.get('q') === 'rrdp'
          ? view({ q: 'rrdp', criticality: { count: 0, total: 1, records: [] } })
          : view({ jira_component: { count: 1, total: 1, records: [rec('service', 'rrdp', 'RRDP')] } }),
  })
  renderApp('/missing-data')
  const jira = await screen.findByRole('region', { name: /^No Jira component/ })
  expect(within(jira).getByRole('link', { name: 'Set the Jira component of RRDP' })).toHaveAttribute('href', '/edit/service/rrdp')
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search missing data' }), 'rrdp')
  await screen.findByText('Search: rrdp')
  await screen.findByText('No matches in this section')
  expect(api.find('GET', '/report/missing-data').at(-1)?.params.get('q')).toBe('rrdp')
  expect(currentLocation).toContain('q=rrdp')
  // A section with gaps but none matching says so, not "Nothing missing".
  expect(screen.getByRole('region', { name: /^Business criticality Not assessed/ })).toHaveTextContent('No matches in this section')
  await userEvent.clear(screen.getByRole('searchbox', { name: 'Search missing data' }))
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search missing data' }), 'zzz')
  await screen.findByText('No matches for these filters')
  await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  expect(await screen.findByRole('region', { name: /^No support dates/ })).toBeInTheDocument()
})

test('Missing data shows skeletons while loading and Retry when it fails', async () => {
  let fail = true
  mockApi({ 'GET /report/missing-data': () => (fail ? { status: 500, body: { detail: 'boom' } } : view()) })
  renderApp('/missing-data')
  expect(screen.getAllByRole('status', { name: 'Loading' }).length).toBeGreaterThan(0)
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Could not load Missing data')
  fail = false
  await userEvent.click(within(alert).getByRole('button', { name: 'Retry' }))
  expect(await screen.findByRole('region', { name: /^No support dates/ })).toBeInTheDocument()
})

test('Evidence not updated by the last refresh lists what a failed source kept, with Refresh evidence per row (D-92 §2)', async () => {
  const kept = {
    product_id: 'rhel',
    display_name: 'RHEL',
    package_type: 'software',
    kind: 'lifecycle',
    source: 'endoflife:rhel',
    kept_from: '2026-12-10T08:00:00Z',
    failed_at: '2027-01-01T09:00:00Z',
    message: 'HTTP 503 from endoflife.date',
  }
  const api = mockApi({
    'GET /report/missing-data': () => view({ evidence_kept: { count: 1, total: 1, items: [kept] } }),
    'POST /evidence/refresh': () => ({
      run_id: 'r',
      started_at: '2027-01-01T10:00:00Z',
      finished_at: '2027-01-01T10:00:05Z',
      created_by: 'local',
      product_ids: ['rhel'],
      results: [{ source: 'endoflife:rhel', kind: 'lifecycle', product_ids: ['rhel'], ok: true, item_count: 3, message: null, advisory: null, note: null }],
      failed_count: 0,
      advisory_count: 0,
    }),
  })
  renderApp('/missing-data')
  const panel = await screen.findByRole('region', { name: /^Evidence not updated by the last refresh/ })
  expect(within(panel).getByRole('heading')).toHaveTextContent(/Evidence not updated by the last refresh\s*1/)
  expect(within(panel).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Product', 'Source', 'Kept from', 'Message', 'Fix'])
  expect(within(panel).getByRole('link', { name: 'RHEL' })).toHaveAttribute('href', '/products/rhel')
  expect(panel).toHaveTextContent('endoflife:rhel')
  expect(panel).toHaveTextContent('2026-12-10')
  expect(panel).toHaveTextContent('HTTP 503 from endoflife.date')
  await userEvent.click(within(panel).getByRole('button', { name: 'Refresh evidence for RHEL' }))
  await screen.findByText('Evidence refreshed for 1 product')
  expect(api.find('POST', '/evidence/refresh')[0].body).toEqual({ product_ids: ['rhel'] })
})

test('with nothing kept the panel says Nothing missing', async () => {
  mockApi({ 'GET /report/missing-data': () => view({ evidence_kept: { count: 0, total: 0, items: [] } }) })
  renderApp('/missing-data')
  expect(await screen.findByRole('region', { name: /^Evidence not updated by the last refresh/ })).toHaveTextContent('Nothing missing')
})
