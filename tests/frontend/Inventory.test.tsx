import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { META, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const platform = (id: string, name: string, category: string) => ({ platform_id: id, display_name: name, category, team_id: 'ops' })
const STATUSES = {
  meta: META,
  platforms: {
    'sea-vm': { lifecycle_status: 'eol', support_ends_band: 'red', earliest_support_end_date: '2024-06-30', has_confirmed_update: false },
  },
  services: {},
}

test('status column, category chips, labelled row actions', async () => {
  const api = mockApi({
    'GET /teams': () => [{ team_id: 'ops', display_name: 'Ops' }],
    'GET /platforms': () => [platform('sea-vm', 'SEA VM', 'vm'), platform('edge-k3s', 'Edge K3s', 'cluster')],
    'GET /services': () => [{ service_id: 'irrd', display_name: 'IRRD', team_id: 'ops', instances: [{ instance_id: 'irrd-sea', display_name: 'SEA' }] }],
    'GET /report/inventory-status': () => STATUSES,
    'POST /changes/duplicate': () => ({ status: 500, body: { detail: 'x' } }),
  })
  renderApp('/inventory')
  const platforms = await screen.findByRole('table', { name: 'Platforms' })
  const sea = await within(platforms).findByRole('row', { name: /SEA VM/ })
  expect(within(sea).getByRole('img', { name: 'Lifecycle: EOL' })).toBeInTheDocument()
  expect(sea).toHaveTextContent('2024-06-30')
  expect(within(platforms).getByRole('row', { name: /Edge K3s/ })).toHaveTextContent('Not in the report yet')
  expect(within(sea).getByText('VM')).toBeInTheDocument()

  // No repeated text buttons: an Edit icon and a ⋯ menu per row.
  expect(within(sea).getByRole('link', { name: 'Edit SEA VM' })).toHaveAttribute('href', '/edit/platform/sea-vm')
  expect(within(sea).queryByRole('button', { name: /^Duplicate/ })).not.toBeInTheDocument()
  await userEvent.click(within(sea).getByRole('button', { name: 'Actions for SEA VM' }))
  expect(await screen.findByRole('menuitem', { name: 'Duplicate' })).toBeInTheDocument()
  expect(screen.getByRole('menuitem', { name: 'View in report' })).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')

  await userEvent.click(screen.getByRole('button', { name: /Cluster/ }))
  expect(within(platforms).queryByRole('row', { name: /SEA VM/ })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Remove filter Category: Cluster' })).toBeInTheDocument()
  expect(api.find('GET', '/report/inventory-status')).toHaveLength(1)
})

test('Inventory offers Container image as a category chip (D-65)', async () => {
  mockApi({
    'GET /platforms': () => [platform('sea-vm', 'SEA VM', 'vm'), platform('ops-age-image', 'ops-age', 'image')],
    'GET /report/inventory-status': () => STATUSES,
  })
  renderApp('/inventory')
  const platforms = await screen.findByRole('table', { name: 'Platforms' })
  await within(platforms).findByRole('row', { name: /ops-age/ })
  await userEvent.click(screen.getByRole('button', { name: /Container image/ }))
  expect(within(platforms).queryByRole('row', { name: /SEA VM/ })).not.toBeInTheDocument()
  expect(within(platforms).getByRole('row', { name: /ops-age/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Remove filter Category: Container image' })).toBeInTheDocument()
})

test('each inventory table has settings to hide its optional columns, and instances truncate behind a tooltip (M22)', async () => {
  mockApi({
    'GET /teams': () => [{ team_id: 'ops', display_name: 'Ops' }],
    'GET /platforms': () => [platform('sea-vm', 'SEA VM', 'vm')],
    'GET /services': () => [
      { service_id: 'irrd', display_name: 'IRRD', team_id: 'ops', instances: [{ instance_id: 'irrd-sea', display_name: 'SEA' }, { instance_id: 'irrd-ams', display_name: 'AMS' }] },
    ],
    'GET /report/inventory-status': () => STATUSES,
  })
  renderApp('/inventory')
  const services = await screen.findByRole('table', { name: 'Services' })
  expect(within(services).getByLabelText('SEA, AMS')).toHaveAttribute('tabindex', '0')
  expect(services.querySelector('[title]')).toBeNull()
  const platforms = screen.getByRole('table', { name: 'Platforms' })
  expect(within(platforms).getByRole('columnheader', { name: 'Team' })).toBeInTheDocument()
  const [platformSettings] = screen.getAllByRole('button', { name: 'Table settings' })
  await userEvent.click(platformSettings)
  await userEvent.click(await screen.findByRole('menuitemcheckbox', { name: 'Team' }))
  await userEvent.keyboard('{Escape}')
  expect(within(platforms).queryByRole('columnheader', { name: 'Team' })).not.toBeInTheDocument()
  expect(within(services).getByRole('columnheader', { name: 'Team' })).toBeInTheDocument()
})

test('a failed inventory load says so with Retry instead of loading forever (M22)', async () => {
  mockApi({
    'GET /platforms': () => ({ status: 500, body: { detail: 'boom' } }),
    'GET /services': () => [],
    'GET /report/inventory-status': () => STATUSES,
  })
  renderApp('/inventory')
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Could not load platforms')
  expect(within(alert).getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  expect(screen.getAllByText(/^0 of 0$/)).toHaveLength(1) // services only: a list that did not load has no count
  expect(await screen.findByText('No services yet')).toBeInTheDocument()
})
