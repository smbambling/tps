import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ENVIRONMENTS, mockApi, renderApp } from './helpers'

const IN_USE = {
  ...ENVIRONMENTS,
  revision: 2,
  in_use: [
    {
      value: 'prod',
      on_list: false,
      instances: [
        { service_id: 'irrd', service_name: 'IRRd', instance_id: 'sea', instance_name: 'SEA' },
        { service_id: 'irrd', service_name: 'IRRd', instance_id: 'iad', instance_name: 'IAD' },
      ],
    },
  ],
  service_revisions: { irrd: 4 },
}
const REPLACE_PREVIEW = {
  target_type: 'environments',
  target_id: 'environments',
  operation: 'upsert',
  base_revision: 0,
  diffs: [{ path: 'services[irrd].instances[sea].environment', change_type: 'modified', old_value: 'prod', new_value: 'production' }],
  impacts: [{ code: 'environment_replaced', severity: 'warning', message: '2 instances in IRRd move from “prod” to “production”.', affected_ids: ['sea', 'iad'] }],
}

test('Settings lists environments, saves edits and replaces an unlisted value after confirming', async () => {
  const api = mockApi({
    'GET /settings/environments': () => IN_USE,
    'POST /settings/environments/preview': () => ({ ...REPLACE_PREVIEW, base_revision: 2, impacts: [], diffs: [{ path: 'values', change_type: 'modified' }] }),
    'POST /settings/environments/save': () => ({ target_type: 'environments', target_id: 'environments', operation: 'upsert', revision: 3, preview: REPLACE_PREVIEW }),
    'POST /settings/environments/replace/preview': () => REPLACE_PREVIEW,
    'POST /settings/environments/replace/save': () => ({ target_type: 'environments', target_id: 'environments', operation: 'upsert', revision: null, preview: REPLACE_PREVIEW }),
  })
  renderApp('/settings#environments')
  const section = await screen.findByRole('region', { name: 'Environments' })
  expect(within(section).getAllByRole('textbox').map((i) => (i as HTMLInputElement).value)).toEqual(ENVIRONMENTS.values)

  // Reorder and add, then save through preview → save.
  await userEvent.click(within(section).getByRole('button', { name: 'Move staging up' }))
  await userEvent.click(within(section).getByRole('button', { name: 'Add environment' }))
  await userEvent.type(within(section).getByLabelText('Environment 5'), 'qa')
  await userEvent.click(within(section).getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/settings/environments/save')).toHaveLength(1))
  expect(api.find('POST', '/settings/environments/save')[0].body).toEqual({
    base_revision: 2,
    values: ['staging', 'production', 'development', 'test', 'qa'],
  })

  // In use: prod is not on the list; Replace with production asks first, then saves.
  const table = within(section).getByRole('table', { name: 'Environments in use' })
  expect(within(table).getByText('not on the list')).toBeInTheDocument()
  expect(within(table).getByText(/IRRd SEA, IRRd IAD/)).toBeInTheDocument()
  expect(within(table).getByRole('button', { name: 'Add to list' })).toBeInTheDocument()
  await userEvent.selectOptions(within(table).getByLabelText('Replace prod with'), 'production')
  await userEvent.click(within(table).getByRole('button', { name: 'Replace' }))
  expect(await within(table).findByText(/2 instances in IRRd move/)).toBeInTheDocument()
  expect(api.find('POST', '/settings/environments/replace/save')).toHaveLength(0)
  await userEvent.click(within(table).getByRole('button', { name: 'Confirm replace' }))
  await waitFor(() => expect(api.find('POST', '/settings/environments/replace/save')).toHaveLength(1))
  expect(api.find('POST', '/settings/environments/replace/save')[0].body).toEqual({
    from_value: 'prod',
    to_value: 'production',
    service_revisions: { irrd: 4 },
  })
})
