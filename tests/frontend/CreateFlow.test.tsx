import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, currentLocation, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const PLATFORM = {
  platform_id: 'sea-vm',
  display_name: 'SEA VM',
  category: 'vm',
  platform_model: 'layered',
  team_id: 'unassigned',
  jira_component: null,
  installations: [],
  assessment: ASSESSMENT,
  meta: { revision: 1, created_by: 'u', created_at: '', updated_by: 'u', updated_at: '' },
}
const PREVIEW = {
  target_type: 'platform',
  target_id: 'edge-vm',
  operation: 'upsert',
  base_revision: 0,
  diffs: [{ path: 'display_name', change_type: 'added', old_value: null, new_value: 'Edge' }],
  impacts: [],
}

test('new platform: step bar, Next names missing fields, Back keeps values, duplicate check, Review is the preview', async () => {
  const api = mockApi({
    'GET /platforms': () => [PLATFORM],
    'GET /ids/suggest': (c) => ({ id: c.params.get('kind') === 'platform' ? 'edge-vm' : 'edge' }),
    'POST /changes/preview': () => PREVIEW,
    'POST /changes/save': () => ({ target_type: 'platform', target_id: 'edge-vm', revision: 1, impacts: [] }),
  })
  renderApp('/edit/platform/new')
  const steps = await screen.findByRole('list', { name: 'Steps' })
  expect(within(steps).getAllByRole('button').map((b) => b.textContent)).toEqual([
    '1Details',
    '2Software',
    '3Assessment(optional)',
    '4Review',
  ])
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Fill in Name, ID first.')

  await userEvent.type(screen.getByLabelText('Name'), 'SEA VM')
  expect(await screen.findByText(/Already in your inventory/)).toBeInTheDocument()
  await userEvent.clear(screen.getByLabelText('Name'))
  await userEvent.type(screen.getByLabelText('Name'), 'Edge')
  await waitFor(() => expect(screen.queryByText(/Already in your inventory/)).not.toBeInTheDocument())
  await waitFor(() => expect(screen.getByLabelText(/^ID/)).toHaveValue('edge-vm'))

  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  expect(currentLocation).toBe('/edit/platform/new?tab=software')
  await userEvent.click(screen.getByRole('button', { name: 'Back' }))
  expect(screen.getByLabelText('Name')).toHaveValue('Edge')

  await userEvent.click(within(steps).getByRole('button', { name: /Review/ }))
  expect(await screen.findByRole('region', { name: 'Changes' })).toHaveTextContent('display_name')
  await userEvent.click(screen.getByRole('button', { name: 'Create' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  // After saving, the steps become the editor's tabs.
  await waitFor(() => expect(currentLocation).toBe('/edit/platform/edge-vm'))
})

test('a duplicate platform keeps its copied draft across steps; renaming it suggests a new ID', async () => {
  const OS = {
    installation_id: 'os',
    product_id: 'centos',
    recorded_version: '7.9',
    provenance: 'manual',
    evidence_validity: 'unverified',
    owner_chart_installation_id: null,
    is_os_layer: true,
    recorded_lifecycle_phase: null,
    runtime_dependencies: [],
    assessment: ASSESSMENT,
  }
  const source = { ...PLATFORM, platform_id: 'irrd-iad-vm', display_name: 'irrd.iad', team_id: 'ops', jira_component: 'irrd-iad', installations: [OS] }
  const api = mockApi({
    'GET /teams': () => [{ team_id: 'ops', display_name: 'Ops' }],
    'GET /platforms': () => [source],
    'GET /platforms/irrd-iad-vm': () => source,
    'GET /products': () => [{ product_id: 'centos', display_name: 'CentOS', package_type: 'os' }],
    'GET /ids/suggest': (c) => ({ id: c.params.get('kind') === 'platform' ? 'irrd-sjc-vm' : 'irrd-sjc' }),
    'POST /changes/duplicate': () => ({
      target_type: 'platform',
      target_id: 'irrd-iad-vm-2',
      base_revision: 0,
      draft: { ...source, meta: undefined, platform_id: 'irrd-iad-vm-2', display_name: 'irrd.iad (copy)', jira_component: null },
      review_paths: ['display_name', 'platform_id', 'jira_component'],
    }),
  })
  renderApp('/edit/platform/irrd-iad-vm')
  await screen.findByDisplayValue('irrd.iad')
  await userEvent.click(screen.getByRole('button', { name: 'More actions' }))
  await userEvent.click(await screen.findByRole('menuitem', { name: 'Duplicate…' }))
  await userEvent.click(screen.getByLabelText(/Separate component/))
  await userEvent.click(screen.getByRole('button', { name: 'Duplicate' }))
  const name = await screen.findByDisplayValue('irrd.iad (copy)')
  // The backend's ID stays until the copy is renamed.
  expect(screen.getByLabelText(/^ID/)).toHaveValue('irrd-iad-vm-2')
  expect(api.find('GET', '/ids/suggest')).toHaveLength(0)

  await userEvent.clear(name)
  await userEvent.type(name, 'irrd.sjc')
  await waitFor(() => expect(screen.getByLabelText(/^ID/)).toHaveValue('irrd-sjc-vm'))
  await waitFor(() => expect(screen.getByLabelText(/^Jira component/)).toHaveValue('irrd-sjc'))

  // Moving between steps used to drop the router state and reset to a blank platform.
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  expect(await screen.findByDisplayValue('7.9')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Back' }))
  expect(screen.getByLabelText('Name')).toHaveValue('irrd.sjc')
  expect(screen.getByLabelText(/^ID/)).toHaveValue('irrd-sjc-vm')
})

test('⌘K searches records and offers create actions', async () => {
  mockApi({ 'GET /platforms': () => [PLATFORM], 'GET /report/home': () => ({ status: 500, body: { detail: 'x' } }) })
  renderApp('/')
  await userEvent.keyboard('{Meta>}k{/Meta}')
  const input = await screen.findByRole('combobox', { name: 'Search platforms, services and products' })
  await userEvent.type(input, 'sea')
  const results = screen.getByRole('listbox', { name: 'Results' })
  expect(within(results).getAllByRole('option')).toHaveLength(1)
  await userEvent.keyboard('{Enter}')
  expect(currentLocation).toBe('/platforms/sea-vm')

  await userEvent.click(screen.getByRole('button', { name: /Search/ }))
  await userEvent.type(await screen.findByRole('combobox'), 'new pro')
  await userEvent.click(screen.getByRole('option', { name: /New product/ }))
  expect(currentLocation).toBe('/catalog/new')
})

test('editors move to the previous and next record of the inventory list and link to the report', async () => {
  mockApi({
    'GET /platforms': () => [PLATFORM, { ...PLATFORM, platform_id: 'iad-vm', display_name: 'IAD VM' }],
    'GET /platforms/sea-vm': () => PLATFORM,
  })
  renderApp('/edit/platform/sea-vm')
  expect(await screen.findByRole('heading', { name: 'SEA VM' })).toBeInTheDocument()
  const pager = await screen.findByRole('navigation', { name: 'Records' })
  expect(pager).toHaveTextContent('1 of 2')
  expect(within(pager).getByRole('link', { name: 'Next record' })).toHaveAttribute('href', '/edit/platform/iad-vm')
  expect(screen.getByRole('link', { name: 'View in report' })).toHaveAttribute('href', '/platforms/sea-vm')
})
