import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const REPORT = {
  filename: 'q1.csv',
  row_count: 3,
  ticket_count: 3,
  new_count: 2,
  updated_count: 1,
  unchanged_count: 0,
  file_errors: [],
  issues: [{ row: 2, key: 'OPS-2', severity: 'warning', message: "Unknown work type 'Chores'; counted as unspecified." }],
  unattributed: [{ key: 'OPS-3', components: ['nowhere'], reason: 'no_matching_component' }],
  unknown_drivers: [{ value: 'Snacks', ticket_count: 1 }],
}
const STATUS = { ticket_count: 0, last_import: null, unattributed: [], unknown_drivers: [{ value: 'Snacks', ticket_count: 4 }] }
const DRIVERS = { values: ['Security', 'Incident'], revision: 1, updated_by: 'u', updated_at: null }

function routes(extra = {}) {
  return {
    'GET /jira/status': () => STATUS,
    'GET /jira/imports': () => [],
    'GET /jira/drivers': () => DRIVERS,
    'POST /jira/imports/preview': () => REPORT,
    'POST /jira/imports': () => ({ import_id: 'i1', imported_at: '2026-12-24T10:00:00Z', created_by: 'u', report: REPORT }),
    ...extra,
  }
}

test('upload previews the report, then imports the same file', async () => {
  const api = mockApi(routes())
  renderApp('/jira')
  const file = new File(['Issue key,Component/s\nOPS-1,irrd\n'], 'q1.csv', { type: 'text/csv' })
  await userEvent.upload(await screen.findByLabelText('Jira CSV export'), file)

  const preview = await screen.findByLabelText('Import preview')
  expect(within(preview).getByText(/3 tickets: 2 new, 1 updated, 0 unchanged/)).toBeInTheDocument()
  expect(within(preview).getByText('OPS-3')).toBeInTheDocument()
  expect(within(preview).getByText(/Snacks \(1\)/)).toBeInTheDocument()
  expect(within(preview).getByText(/Chores/)).toBeInTheDocument()
  expect(api.find('POST', '/jira/imports')).toHaveLength(0)

  await userEvent.click(screen.getByRole('button', { name: /Import$/ }))
  await waitFor(() => expect(api.find('POST', '/jira/imports')).toHaveLength(1))
  expect(api.find('POST', '/jira/imports')[0].body).toEqual({ filename: 'q1.csv', content: 'Issue key,Component/s\nOPS-1,irrd\n' })
})

test('file picker shows the chosen file and clears it; stored drivers live in Settings', async () => {
  mockApi(routes())
  renderApp('/jira')
  expect(await screen.findByRole('button', { name: /Choose CSV file/ })).toBeInTheDocument()
  // The stored-tickets unknown-drivers notice moved to Settings.
  expect(screen.queryByText(/Snacks \(4\)/)).not.toBeInTheDocument()
  await userEvent.upload(screen.getByLabelText('Jira CSV export'), new File(['x'], 'q1.csv'))
  const preview = await screen.findByLabelText('Import preview')
  expect(within(preview).getByRole('link', { name: 'Manage drivers in Settings' })).toHaveAttribute('href', '/settings')
  expect(within(preview).getByText('Component not in inventory')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Clear q1.csv' }))
  expect(screen.queryByLabelText('Import preview')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Import$/ })).toBeDisabled()
})

test('file errors disable Import', async () => {
  mockApi(routes({ 'POST /jira/imports/preview': () => ({ ...REPORT, file_errors: ['Missing column: Component/s.'], ticket_count: 0 }) }))
  renderApp('/jira')
  await userEvent.upload(await screen.findByLabelText('Jira CSV export'), new File(['x'], 'x.csv'))
  expect(await screen.findByText('Missing column: Component/s.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Import$/ })).toBeDisabled()
})

test('drivers: add an unknown value, save, and a 409 shows reload', async () => {
  const preview = {
    target_type: 'jira_drivers',
    target_id: 'jira_drivers',
    operation: 'upsert',
    base_revision: 1,
    diffs: [{ path: 'values', change_type: 'modified', old_value: ['Security', 'Incident'], new_value: ['Security', 'Incident', 'Snacks'] }],
    impacts: [],
  }
  const api = mockApi(routes({ 'POST /jira/drivers/preview': () => preview, 'POST /jira/drivers/save': () => ({ status: 409, body: { detail: { message: 'This record changed. Reload it.' } } }) }))
  renderApp('/settings')
  await userEvent.click(await screen.findByRole('button', { name: /Snacks \(4\)/ }))
  expect(screen.getByLabelText('Driver 3')).toHaveValue('Snacks')
  await userEvent.click(within(screen.getByRole('region', { name: 'Jira drivers' })).getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('This record changed. Reload it.')).toBeInTheDocument()
  expect(api.find('POST', '/jira/drivers/preview')[0].body).toEqual({ base_revision: 1, values: ['Security', 'Incident', 'Snacks'] })
  expect(api.find('POST', '/jira/drivers/save')).toHaveLength(1)
})
