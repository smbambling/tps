import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, mockApi, renderApp } from './helpers'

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

test('?instance= preselects the instance and the shared-profile choice is sent', async () => {
  const api = mockApi({
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => [{ product_id: 'postgresql', display_name: 'PostgreSQL' }],
    'POST /changes/preview': () => ({ target_type: 'service', target_id: 'irrd', operation: 'upsert', base_revision: 2, diffs: [], impacts: [] }),
  })
  renderApp('/edit/service/irrd?instance=irrd-iad-instance')

  expect(await screen.findByRole('tab', { name: 'IRRD IAD' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByLabelText('Instance name')).toHaveValue('IRRD IAD')
  expect(screen.getByText(/Profile shared by IRRD SEA, IRRD IAD/)).toBeInTheDocument()

  const version = screen.getByLabelText('Version')
  await userEvent.clear(version)
  await userEvent.type(version, '15.20')
  await userEvent.click(screen.getByLabelText(/Only this instance/))
  await userEvent.click(screen.getByRole('button', { name: 'Review changes' }))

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
  await userEvent.click(await screen.findByRole('button', { name: 'Duplicate IRRD' }))
  await userEvent.click(screen.getByLabelText(/Separate component/))
  await userEvent.click(screen.getByRole('button', { name: 'Duplicate' }))

  expect(await screen.findByDisplayValue('IRRD (copy)')).toBeInTheDocument()
  expect(api.find('POST', '/changes/duplicate')[0].body).toMatchObject({ kind: 'service', source_id: 'irrd', jira_component: 'separate' })
  expect(screen.getAllByText('Review').length).toBeGreaterThanOrEqual(3)
  expect(screen.getByLabelText(/^ID/)).toHaveValue('irrd-2')
})
