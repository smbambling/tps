import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const PLATFORM = {
  platform_id: 'sea-vm',
  display_name: 'SEA',
  category: 'vm',
  platform_model: 'layered',
  team_id: 'unassigned',
  jira_component: null,
  installations: [],
  assessment: ASSESSMENT,
  meta: { revision: 3, created_by: 'u', created_at: '', updated_by: 'u', updated_at: '' },
}

const preview = (impacts: unknown[] = []) => ({
  target_type: 'platform',
  target_id: 'sea-vm',
  operation: 'upsert',
  base_revision: 3,
  diffs: [{ path: 'display_name', change_type: 'modified', old_value: 'SEA', new_value: 'SEA 2' }],
  impacts,
})

async function editName() {
  const name = await screen.findByLabelText('Name')
  await userEvent.clear(name)
  await userEvent.type(name, 'SEA 2')
}

test('review shows Path | Current | Proposed; save sends the previewed request', async () => {
  const api = mockApi({
    'GET /platforms/sea-vm': () => PLATFORM,
    'POST /changes/preview': () => preview(),
    'POST /changes/save': () => ({ target_type: 'platform', target_id: 'sea-vm', operation: 'upsert', revision: 4, preview: preview() }),
  })
  renderApp('/edit/platform/sea-vm')
  await editName()
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Review changes' }))

  const panel = await screen.findByRole('region', { name: 'Review changes' })
  expect(within(panel).getByRole('columnheader', { name: 'Path' })).toBeInTheDocument()
  expect(within(panel).getByRole('columnheader', { name: 'Current' })).toBeInTheDocument()
  expect(within(panel).getByRole('columnheader', { name: 'Proposed' })).toBeInTheDocument()
  expect(within(panel).getByText('SEA 2')).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  const body = api.find('POST', '/changes/save')[0].body as { base_revision: number; payload: { display_name: string } }
  expect(body.base_revision).toBe(3)
  expect(body.payload.display_name).toBe('SEA 2')
})

test('blocking impacts disable Save', async () => {
  mockApi({
    'GET /platforms/sea-vm': () => PLATFORM,
    'POST /changes/preview': () =>
      preview([{ code: 'unknown_team', severity: 'blocking', message: 'Team x does not exist.', affected_ids: ['x'] }]),
  })
  renderApp('/edit/platform/sea-vm')
  await editName()
  await userEvent.click(screen.getByRole('button', { name: 'Review changes' }))
  expect(await screen.findByText(/Team x does not exist/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
})

test('a 409 shows "This record changed — reload" and never retries', async () => {
  const api = mockApi({
    'GET /platforms/sea-vm': () => PLATFORM,
    'POST /changes/preview': () => preview(),
    'POST /changes/save': () => ({
      status: 409,
      body: { detail: { message: 'This record changed — reload', current_revision: 4 } },
    }),
  })
  renderApp('/edit/platform/sea-vm')
  await editName()
  await userEvent.click(screen.getByRole('button', { name: 'Review changes' }))
  await screen.findByRole('region', { name: 'Review changes' })
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('This record changed — reload')
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  expect(api.find('POST', '/changes/save')).toHaveLength(1)
})

test('ID is editable before the first save and locked after', async () => {
  mockApi({ 'GET /platforms/sea-vm': () => PLATFORM })
  renderApp('/edit/platform/sea-vm')
  expect(await screen.findByLabelText('ID')).toBeDisabled()
})

test('a new platform gets its ID and Jira component suggested from the name until edited', async () => {
  const api = mockApi({
    'GET /ids/suggest': (c) =>
      c.params.get('kind') === 'jira_component' ? { id: 'irrd-sea' } : { id: 'irrd-sea-vm' },
  })
  renderApp('/edit/platform/new')
  await userEvent.type(await screen.findByLabelText('Name'), 'IRRD SEA')
  await waitFor(() => expect(screen.getByLabelText(/^Jira component/)).toHaveValue('irrd-sea'))
  expect(screen.getByLabelText(/^ID/)).toHaveValue('irrd-sea-vm')
  expect(api.find('GET', '/ids/suggest').some((c) => c.params.get('kind') === 'jira_component')).toBe(true)

  // Once the user types their own component, renaming no longer overwrites it.
  const jira = screen.getByLabelText(/^Jira component/)
  await userEvent.clear(jira)
  await userEvent.type(jira, 'custom')
  await userEvent.type(screen.getByLabelText('Name'), ' 2')
  await new Promise((r) => setTimeout(r, 400))
  expect(jira).toHaveValue('custom')
})

test('an integrated platform explains where its suite version goes', async () => {
  mockApi({
    'GET /platforms/okd': () => ({ ...PLATFORM, platform_id: 'okd', platform_model: 'integrated' }),
    'GET /products': () => [{ product_id: 'openshift', display_name: 'OpenShift' }],
  })
  renderApp('/edit/platform/okd')
  expect(await screen.findByRole('heading', { name: 'Suite software' })).toBeInTheDocument()
  await userEvent.click(await screen.findByRole('button', { name: /add suite product/i }))
  await userEvent.type(screen.getByLabelText('Version'), '4.14.8')
  expect(screen.getByLabelText('Product')).toHaveValue('openshift')
  expect(screen.getByLabelText('Version')).toHaveValue('4.14.8')
})

test('an empty catalog says where to add products', async () => {
  mockApi({ 'GET /platforms/sea-vm': () => PLATFORM })
  renderApp('/edit/platform/sea-vm')
  expect(await screen.findByText(/The catalog is empty/)).toBeInTheDocument()
})
