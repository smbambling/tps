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

const PLATFORMS = {
  meta: META,
  summary: SUMMARY,
  status: null,
  criticality: null,
  software: null,
  upgrades: true,
  platform_rollup: ROLLUP,
  installation_rollup: ROLLUP,
  focus_count: 0,
  page: { page: 1, page_size: 50, total: 0 },
  rows: [],
}

test('Upgrades due is no panel of its own (D-56): Where to focus links every record with upgrade work to the lists', async () => {
  sessionStorage.setItem('tps:view:priorities', JSON.stringify({ team_id: 'ops' }))
  api = mockApi({ 'GET /report/priorities': () => prioritiesView(), 'GET /report/overview/platforms': () => PLATFORMS })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(screen.queryByRole('region', { name: /^Upgrades due/ })).toBeNull()
  expect(section).toHaveTextContent('Every record with upgrade work: 9 platforms, 2 services')
  expect(within(section).getByRole('link', { name: '2 services' })).toHaveAttribute(
    'href',
    '/services?status=&team_id=ops&q=&page=&criticality=&software=&version=&upgrades=1&updates=&customer_facing=',
  )
  const link = within(section).getByRole('link', { name: '9 platforms' })
  expect(link).toHaveAttribute('href', '/platforms?status=&team_id=ops&q=&page=&criticality=&software=&version=&category=&upgrades=1&updates=')
  await userEvent.click(link)
  await waitFor(() => expect(api.find('GET', '/report/overview/platforms')).not.toHaveLength(0))
  const call = api.find('GET', '/report/overview/platforms')[0]
  expect(call.params.get('upgrades')).toBe('true')
  expect(call.params.get('team_id')).toBe('ops')
  const chip = await screen.findByRole('button', { name: 'Remove filter Upgrades due' })
  await userEvent.click(chip)
  await waitFor(() => expect(currentLocation).not.toContain('upgrades=1'))
})

test('no record with upgrade work: no links line', async () => {
  mockApi({ 'GET /report/priorities': () => prioritiesView({ upgrade_platform_count: 0, upgrade_service_count: 0 }) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(section).not.toHaveTextContent('Every record with upgrade work')
})

test('Upgrades due in the list pages\' filter menu: Platforms per record, Software per version', async () => {
  api = mockApi({ 'GET /report/overview/platforms': () => PLATFORMS, 'GET /report/overview/software': () => SOFTWARE })
  renderApp('/platforms')
  await userEvent.click(await screen.findByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Records with upgrade work' }))
  await waitFor(() => expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('upgrades')).toBe('true'))
  expect(await screen.findByRole('button', { name: 'Remove filter Upgrades due' })).toBeInTheDocument()
})

test('Software offers its Upgrades due filter in the menu', async () => {
  api = mockApi({ 'GET /report/overview/software': () => SOFTWARE })
  renderApp('/software')
  await userEvent.click(await screen.findByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Versions that need upgrade work' }))
  await waitFor(() => expect(api.find('GET', '/report/overview/software').at(-1)!.params.get('upgrades')).toBe('true'))
})
