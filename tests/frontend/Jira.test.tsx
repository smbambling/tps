import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'

import { mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const FILE = {
  filename: 'q1.csv',
  row_count: 3,
  ticket_count: 3,
  file_errors: [] as string[],
  issues: [{ row: 2, key: 'OPS-2', severity: 'warning', message: "Unknown work type 'Chores'; counted as unspecified." }],
}
const REPORT = {
  files: [FILE],
  row_count: 3,
  ticket_count: 3,
  new_count: 2,
  updated_count: 1,
  unchanged_count: 0,
  unattributed: [{ key: 'OPS-3', components: ['nowhere'], reason: 'no_matching_component' }],
  unknown_drivers: [{ value: 'Snacks', ticket_count: 1 }],
}
const STATUS = { ticket_count: 0, last_import: null, unattributed: [], unknown_drivers: [{ value: 'Snacks', ticket_count: 4 }] }
const DRIVERS = { values: ['Security', 'Incident'], revision: 1, updated_by: 'u', updated_at: null }
const PROJECTS = { projects: [{ key: 'OPS', purpose: 'Planned work' }, { key: 'OPSI', purpose: null }], field_ids: { work_type: null, drivers: null, implementors: null }, revision: 2, updated_by: 'u', updated_at: null }
const q = (query_id: string, title: string, jql: string) => ({ query_id, title, jql })
const GUIDE = {
  assessment_date: '2026-12-27',
  projects: PROJECTS.projects,
  components: [
    { record_type: 'service', record_id: 'irrd', display_name: 'IRRd', jira_component: 'irrd', seen: [{ project: 'OPS', last_seen: '2026-05-01' }], not_seen_in: ['OPSI'] },
    { record_type: 'platform', record_id: 'sea-vm', display_name: 'SEA VM', jira_component: null, seen: [], not_seen_in: [] },
  ],
  fields: [
    { field: 'work_type', name: 'Operations Portfolio Work Type', field_type: 'Select list (single choice)', jql_ref: '"Operations Portfolio Work Type"', values: [{ value: 'Feature', seen: [], not_seen_in: [] }, { value: 'Maintenance', seen: [], not_seen_in: [] }, { value: 'Unplanned', seen: [], not_seen_in: [] }] },
    { field: 'drivers', name: 'Operations Portfolio Drivers', field_type: 'Select list (multiple choices)', jql_ref: '"Operations Portfolio Drivers"', values: [{ value: 'Security', seen: [{ project: 'OPS', last_seen: null }], not_seen_in: ['OPSI'] }] },
    { field: 'implementors', name: 'Implementors', field_type: 'User picker (multiple users)', jql_ref: '"Implementors"', values: [] },
  ],
  setup_queries: [q('setup_components', 'Components', 'project in ("OPS", "OPSI") AND component in ("irrd")')],
  quality_queries: [q('quality_no_component', 'No component', 'project in ("OPS", "OPSI") AND component is EMPTY')],
  export_queries: [{ ...q('export_2026-01-01', 'Jan–Mar 2026', 'project in ("OPS", "OPSI") AND resolved >= "2026-01-01"'), first_day: '2026-01-01', last_day: '2026-03-31' }],
  export_columns: ['Key', 'Component/s'],
}

function routes(extra = {}) {
  return {
    'GET /jira/status': () => STATUS,
    'GET /jira/imports': () => [],
    'GET /jira/drivers': () => DRIVERS,
    'GET /jira/projects': () => PROJECTS,
    'GET /jira/guide': () => GUIDE,
    'POST /jira/imports/preview': () => REPORT,
    'POST /jira/imports': () => ({ import_id: 'i1', imported_at: '2026-12-24T10:00:00Z', created_by: 'u', report: REPORT }),
    ...extra,
  }
}

test('upload previews the report, then imports the same file', async () => {
  const api = mockApi(routes())
  renderApp('/jira')
  const file = new File(['Issue key,Component/s\nOPS-1,irrd\n'], 'q1.csv', { type: 'text/csv' })
  await userEvent.upload(await screen.findByLabelText('Jira CSV exports'), file)

  const preview = await screen.findByLabelText('Import preview')
  expect(within(preview).getByText(/3 tickets: 2 new, 1 updated, 0 unchanged/)).toBeInTheDocument()
  expect(within(preview).getByText('OPS-3')).toBeInTheDocument()
  expect(within(preview).getByText(/Snacks \(1\)/)).toBeInTheDocument()
  expect(within(preview).getByText(/Chores/)).toBeInTheDocument()
  expect(api.find('POST', '/jira/imports')).toHaveLength(0)

  await userEvent.click(screen.getByRole('button', { name: /Import$/ }))
  await waitFor(() => expect(api.find('POST', '/jira/imports')).toHaveLength(1))
  expect(api.find('POST', '/jira/imports')[0].body).toEqual({ files: [{ filename: 'q1.csv', content: 'Issue key,Component/s\nOPS-1,irrd\n' }] })
})

test('file picker shows the chosen file and clears it; stored drivers live in Settings', async () => {
  mockApi(routes())
  renderApp('/jira')
  expect(await screen.findByRole('button', { name: /Choose CSV files/ })).toBeInTheDocument()
  // The stored-tickets unknown-drivers notice moved to Settings.
  expect(screen.queryByText(/Snacks \(4\)/)).not.toBeInTheDocument()
  await userEvent.upload(screen.getByLabelText('Jira CSV exports'), new File(['x'], 'q1.csv'))
  const preview = await screen.findByLabelText('Import preview')
  expect(within(preview).getByRole('link', { name: 'Manage drivers in Settings' })).toHaveAttribute('href', '/settings#jira-drivers')
  expect(within(preview).getByText('Component not in inventory')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Remove q1.csv' }))
  expect(screen.queryByLabelText('Import preview')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Import$/ })).toBeDisabled()
})

test('file errors disable Import', async () => {
  mockApi(routes({ 'POST /jira/imports/preview': () => ({ ...REPORT, files: [{ ...FILE, file_errors: ['Missing column: Component/s.'] }], ticket_count: 0 }) }))
  renderApp('/jira')
  await userEvent.upload(await screen.findByLabelText('Jira CSV exports'), new File(['x'], 'x.csv'))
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

test('several files: one combined preview, errors named per file, one import (D-50)', async () => {
  const two = {
    ...REPORT,
    files: [FILE, { filename: 'q2.csv', row_count: 1, ticket_count: 0, file_errors: ['Missing column: Component/s.'], issues: [] }],
  }
  const api = mockApi(routes({ 'POST /jira/imports/preview': () => two }))
  renderApp('/jira')
  await userEvent.upload(await screen.findByLabelText('Jira CSV exports'), [
    new File(['a'], 'q1.csv'),
    new File(['b'], 'q2.csv'),
  ])
  const preview = await screen.findByLabelText('Import preview')
  expect(within(preview).getByText(/2 files, 3 rows, 3 tickets/)).toBeInTheDocument()
  expect(within(preview).getByRole('alert', { name: 'Errors in q2.csv' })).toHaveTextContent('q2.csv: Missing column')
  expect(within(preview).getByText(/q1.csv, row 2 \(OPS-2\)/)).toBeInTheDocument()
  expect(api.find('POST', '/jira/imports/preview')).toHaveLength(1)
  expect((api.find('POST', '/jira/imports/preview')[0].body as { files: { filename: string }[] }).files.map((f) => f.filename)).toEqual(['q1.csv', 'q2.csv'])
  expect(screen.getByRole('button', { name: /Import$/ })).toBeDisabled()
  // Removing the bad file previews again with the rest.
  mockApi(routes())
  await userEvent.click(screen.getByRole('button', { name: 'Remove q2.csv' }))
  await waitFor(() => expect(screen.getByRole('button', { name: /Import$/ })).toBeEnabled())
})

test('the Jira page lists setup, checks and exports in task order, each query with a copy button (D-50)', async () => {
  mockApi(routes())
  const writeText = vi.fn(() => Promise.resolve())
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
  renderApp('/jira')
  const setup = await screen.findByRole('region', { name: 'Jira setup' })
  const sections = screen.getAllByRole('region').map((r) => r.getAttribute('aria-label'))
  expect(sections.filter((n) => ['Jira setup', 'Before you export', 'Export', 'Upload CSV files'].includes(n ?? ''))).toEqual([
    'Jira setup',
    'Before you export',
    'Export',
    'Upload CSV files',
  ])
  const comps = within(setup).getByRole('table', { name: 'Components' })
  expect(within(comps).getByRole('link', { name: 'IRRd' })).toHaveAttribute('href', '/services/irrd')
  expect(within(comps).getByText('OPS 2026-05-01')).toBeInTheDocument()
  expect(within(comps).getByRole('link', { name: 'None, see Missing data' })).toHaveAttribute('href', '/missing-data')
  expect(within(setup).getByRole('table', { name: 'Operations Portfolio Drivers values' })).toHaveTextContent('OPS (no date)')
  expect(within(setup).getByLabelText('Components query')).toHaveTextContent('component in ("irrd")')
  await userEvent.click(within(setup).getByRole('button', { name: 'Copy query: Components' }))
  expect(writeText).toHaveBeenCalledWith('project in ("OPS", "OPSI") AND component in ("irrd")')
  expect(await screen.findByText('Copied')).toBeInTheDocument()
  const exp = screen.getByRole('region', { name: 'Export' })
  expect(within(exp).getByRole('heading', { name: 'Jan–Mar 2026' })).toBeInTheDocument()
  expect(within(exp).getByText('CSV').tagName).toBe('ABBR')
})

test('with no project keys the page asks for them instead of showing queries', async () => {
  mockApi(routes({ 'GET /jira/guide': () => ({ ...GUIDE, projects: [], setup_queries: [], quality_queries: [], export_queries: [] }) }))
  renderApp('/jira')
  const links = await screen.findAllByRole('link', { name: 'Set Jira projects in Settings' })
  expect(links).toHaveLength(3)
  expect(links[0]).toHaveAttribute('href', '/settings#jira-projects')
  expect(screen.queryByRole('button', { name: /Copy query/ })).not.toBeInTheDocument()
})

test('Jira projects: edit keys, save previews with the revision, and a 409 shows reload', async () => {
  const preview = { target_type: 'jira_projects', target_id: 'jira_projects', base_revision: 2, diffs: [{ path: 'projects', change_type: 'modified', old_value: null, new_value: null }], impacts: [] }
  const api = mockApi(
    routes({
      'POST /jira/projects/preview': () => preview,
      'POST /jira/projects/save': () => ({ status: 409, body: { detail: { message: 'This record changed. Reload it.' } } }),
    }),
  )
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Jira projects' })
  expect(within(section).getByLabelText('Project key 1')).toHaveValue('OPS')
  await userEvent.click(within(section).getByRole('button', { name: 'Remove OPSI' }))
  await userEvent.type(within(section).getByLabelText('Operations Portfolio Drivers'), 'cf[[10102]')
  await userEvent.click(within(section).getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('This record changed. Reload it.')).toBeInTheDocument()
  expect(api.find('POST', '/jira/projects/preview')[0].body).toEqual({
    base_revision: 2,
    projects: [{ key: 'OPS', purpose: 'Planned work' }],
    field_ids: { work_type: null, drivers: 'cf[10102]', implementors: null },
  })
})
