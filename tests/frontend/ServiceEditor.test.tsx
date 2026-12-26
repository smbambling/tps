import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, currentLocation, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const SERVICE = {
  service_id: 'irrd',
  display_name: 'IRRD',
  team_id: 'unassigned',
  jira_component: 'irrd',
  assessment: ASSESSMENT,
  component_profiles: [
    {
      profile_id: 'shared',
      display_name: 'Shared',
      installations: [
        {
          installation_id: 'db',
          product_id: 'postgresql',
          recorded_version: '15.2',
          provenance: 'manual',
          evidence_validity: 'unverified',
          owner_chart_installation_id: null,
          is_os_layer: false,
          recorded_lifecycle_phase: null,
          runtime_dependencies: [],
          assessment: ASSESSMENT,
        },
      ],
    },
  ],
  instances: [
    { instance_id: 'irrd-sea-instance', display_name: 'IRRD SEA', hosting_platform_id: 'sea-vm', component_profile_id: 'shared', environments: [], chart_installations: [] },
    { instance_id: 'irrd-iad-instance', display_name: 'IRRD IAD', hosting_platform_id: 'iad-vm', component_profile_id: 'shared', environments: [], chart_installations: [] },
  ],
  meta: { revision: 2, created_by: 'u', created_at: '', updated_by: 'u', updated_at: '' },
}

const PREVIEW = { target_type: 'service', target_id: 'irrd', operation: 'upsert', base_revision: 2, diffs: [], impacts: [] }

test('?instance= preselects the instance; the shared-set choice appears only after the shared set changes', async () => {
  const api = mockApi({
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => [{ product_id: 'postgresql', display_name: 'PostgreSQL' }],
    'POST /changes/preview': () => PREVIEW,
  })
  renderApp('/edit/service/irrd?tab=software&instance=irrd-iad-instance')

  expect(await screen.findByLabelText('Instance')).toHaveValue('1')
  expect(screen.getByText(/Shared with IRRD SEA/)).toBeInTheDocument()
  expect(screen.queryByRole('group', { name: /Shared software set/ })).not.toBeInTheDocument()
  expect(screen.getByText('No unsaved changes')).toBeInTheDocument()

  const version = screen.getByLabelText('Version')
  await userEvent.clear(version)
  await userEvent.type(version, '15.20')
  expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: /Software/ })).toContainElement(screen.getByLabelText('has changes'))
  const choice = screen.getByRole('group', { name: /Shared software set/ })
  await userEvent.click(within(choice).getByLabelText(/Only IRRD IAD/))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))

  await waitFor(() => expect(api.find('POST', '/changes/preview')).toHaveLength(1))
  const body = api.find('POST', '/changes/preview')[0].body as {
    shared_profile_choices: unknown[]
    base_revision: number
  }
  expect(body.base_revision).toBe(2)
  expect(body.shared_profile_choices).toEqual([
    { profile_id: 'shared', scope: 'this_instance', instance_id: 'irrd-iad-instance' },
  ])
})

test('tabs keep their place in the URL; Discard restores the saved record', async () => {
  mockApi({ 'GET /services/irrd': () => SERVICE })
  renderApp('/edit/service/irrd')
  expect(await screen.findByLabelText('Name')).toHaveValue('IRRD')
  await userEvent.click(screen.getByRole('tab', { name: 'Instances' }))
  await waitFor(() => expect(currentLocation).toBe('/edit/service/irrd?tab=instances'))
  const name = screen.getByLabelText('Name of instance 1')
  await userEvent.type(name, ' X')
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(screen.getByLabelText('Name of instance 1')).toHaveValue('IRRD SEA')
  expect(screen.getByText('No unsaved changes')).toBeInTheDocument()
})

test('leaving with unsaved changes asks first', async () => {
  mockApi({ 'GET /services/irrd': () => SERVICE })
  renderApp('/edit/service/irrd')
  await userEvent.type(await screen.findByLabelText('Name'), ' X')
  await userEvent.click(screen.getByRole('link', { name: 'Catalog' }))
  expect(await screen.findByRole('alertdialog', { name: 'Leave without saving?' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Keep editing' }))
  expect(currentLocation).toBe('/edit/service/irrd')
  await userEvent.click(screen.getByRole('link', { name: 'Catalog' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Discard changes' }))
  await waitFor(() => expect(currentLocation).toBe('/catalog'))
})

test('duplicate opens the backend draft with review highlights', async () => {
  const api = mockApi({
    'GET /services': () => [SERVICE],
    'POST /changes/duplicate': () => ({
      target_type: 'service',
      target_id: 'irrd-2',
      base_revision: 0,
      draft: { ...SERVICE, meta: undefined, service_id: 'irrd-2', display_name: 'IRRD (copy)', jira_component: null },
      review_paths: ['display_name', 'service_id', 'jira_component'],
    }),
  })
  renderApp('/inventory')
  await userEvent.click(await screen.findByRole('button', { name: 'Actions for IRRD' }))
  await userEvent.click(await screen.findByRole('menuitem', { name: 'Duplicate' }))
  await userEvent.click(screen.getByLabelText(/Separate component/))
  await userEvent.click(screen.getByRole('button', { name: 'Duplicate' }))

  expect(await screen.findByDisplayValue('IRRD (copy)')).toBeInTheDocument()
  expect(api.find('POST', '/changes/duplicate')[0].body).toMatchObject({ kind: 'service', source_id: 'irrd', jira_component: 'separate' })
  expect(screen.getAllByText('Review').length).toBeGreaterThanOrEqual(3)
  expect(screen.getByLabelText(/^ID/)).toHaveValue('irrd-2')
})
