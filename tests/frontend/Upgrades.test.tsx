import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { currentLocation, inst, META, mockApi, prioritiesView, renderApp, ROLLUP, SUMMARY } from './helpers'

beforeEach(() => sessionStorage.clear())

const SOFTWARE = {
  meta: META,
  summary: SUMMARY,
  status: null,
  upgrades: true,
  installation_rollup: ROLLUP,
  focus_count: 0,
  page: { page: 1, page_size: 50, total: 1 },
  rows: [
    {
      product_id: 'centos',
      display_name: 'CentOS',
      package_type: 'software',
      has_source: true,
      installation_count: 3,
      most_at_risk: inst({ product_id: 'centos', recorded_version: '7.9' }),
      installations: [],
    },
  ],
}

let api: ReturnType<typeof mockApi>

const open = async (over: Record<string, unknown> = {}) => {
  api = mockApi({ 'GET /report/priorities': () => prioritiesView(over), 'GET /report/overview/software': () => SOFTWARE })
  renderApp('/priorities')
  return screen.findByRole('region', { name: /^Upgrades due/ })
}

test('Upgrades due closes Priorities, by band in the backend order with its counts (D-53)', async () => {
  const panel = await open()
  const regions = screen.getAllByRole('region').map((r) => r.getAttribute('aria-labelledby'))
  expect(regions.indexOf('where-to-focus')).toBeLessThan(regions.indexOf('upgrades-due'))
  expect(panel).toHaveTextContent('7 versions, most urgent first')
  await within(panel).findByText('Past support end or EOL')
  const groups = within(panel).getAllByRole('columnheader').filter((h) => h.getAttribute('scope') === 'colgroup')
  expect(groups.map((g) => g.textContent)).toEqual([
    'Past support end or EOL3 versions',
    'Support ends within 6 months1 version',
    'Likely unsupported1 version',
    'Other confirmed updates2 versions',
  ])
  const names = within(panel)
    .getAllByRole('rowheader')
    .map((h) => within(h).getAllByRole('link')[0].textContent)
  expect(names).toEqual(['CentOS', 'nginx', 'RHEL', 'IRRd', 'Prometheus'])
  expect(panel).toHaveTextContent('Showing the 5 most urgent of 7 versions')
})

test('a row: version, records, status with the months, and the target linking to its release page', async () => {
  const panel = await open()
  const row = (name: string) => within(panel).getByRole('link', { name }).closest('tr')!
  const centos = row('CentOS')
  expect(within(centos).getByRole('link', { name: 'CentOS' })).toHaveAttribute('href', '/products/centos')
  expect(centos).toHaveTextContent('7.9')
  expect((await within(centos).findAllByText('2 records, Critical'))[0]).toBeInTheDocument()
  expect(within(centos).getByLabelText('DB1, DB2')).toBeInTheDocument()
  expect(within(centos).getByText('Ended June 2024, 29 months ago')).toBeInTheDocument()
  expect(centos).toHaveTextContent('No newer release known')
  // EOL with no date; the target links to the backend's release page.
  const nginx = row('nginx')
  expect(nginx).toHaveTextContent('EOL, no date')
  expect(within(nginx).getByRole('link', { name: 'upgrade to 1.28.0, release page (opens in a new tab)' })).toHaveAttribute(
    'href',
    'https://nginx.org/1.28.0',
  )
  expect(within(row('RHEL')).getByText('Ends March 2027, 3 months from now')).toBeInTheDocument()
  // Likely unsupported: the diamond's word, the line in the hover; the leading v dropped.
  const irrd = row('IRRd')
  expect(irrd).toHaveTextContent('4.2.7')
  expect(irrd).not.toHaveTextContent('v4.2.7')
  expect(within(irrd).getByLabelText('4.2 line: no release in 14 months')).toHaveTextContent('Likely unsupported')
  // A chart's component: the chart that brings it, no link without a page.
  const prom = row('Prometheus')
  expect(within(prom).getByLabelText('chart 96.10.0 brings 3.18.0')).toHaveTextContent('→ 3.18.0')
  expect(prom).toHaveTextContent('Update available')
})

test('"All N upgrades on Software" opens Software filtered to the set, for the page team', async () => {
  sessionStorage.setItem('tps:view:priorities', JSON.stringify({ team_id: 'ops' }))
  const panel = await open()
  const link = within(panel).getByRole('link', { name: 'All 7 upgrades on Software' })
  expect(link).toHaveAttribute('href', '/software?status=&team_id=ops&q=&page=&upgrades=1')
  await userEvent.click(link)
  await waitFor(() => expect(api.find('GET', '/report/overview/software')).not.toHaveLength(0))
  const call = api.find('GET', '/report/overview/software')[0]
  expect(call.params.get('upgrades')).toBe('true')
  expect(call.params.get('team_id')).toBe('ops')
  // The chip removes the filter.
  const chip = await screen.findByRole('button', { name: 'Remove filter Upgrades due' })
  await userEvent.click(chip)
  await waitFor(() => expect(currentLocation).not.toContain('upgrades=1'))
})

test('no version due: one muted line and no link', async () => {
  const panel = await open({ upgrades: { count: 0, groups: [] } })
  expect(panel).toHaveTextContent('No installed version needs an upgrade.')
  expect(within(panel).queryByRole('link', { name: /on Software/ })).toBeNull()
})
