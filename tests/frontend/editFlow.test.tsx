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

const saved = () => ({ target_type: 'platform', target_id: 'sea-vm', operation: 'upsert', revision: 4, preview: preview() })

test('Save with no warnings previews and saves straight away', async () => {
  const api = mockApi({
    'GET /platforms/sea-vm': () => PLATFORM,
    'POST /changes/preview': () => preview(),
    'POST /changes/save': saved,
  })
  renderApp('/edit/platform/sea-vm')
  await editName()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  expect(api.find('POST', '/changes/preview')).toHaveLength(1)
  const body = api.find('POST', '/changes/save')[0].body as { base_revision: number; payload: { display_name: string } }
  expect(body.base_revision).toBe(3)
  expect(body.payload.display_name).toBe('SEA 2')
  expect(screen.queryByRole('region', { name: 'Check before saving' })).toBeNull()
})

test('Show changes lists Path | Current | Proposed without saving', async () => {
  const api = mockApi({ 'GET /platforms/sea-vm': () => PLATFORM, 'POST /changes/preview': () => preview() })
  renderApp('/edit/platform/sea-vm')
  await editName()
  await userEvent.click(screen.getByRole('button', { name: 'More actions' }))
  await userEvent.click(await screen.findByRole('menuitem', { name: 'Show changes' }))
  const panel = await screen.findByRole('region', { name: 'Changes' })
  expect(within(panel).getByRole('columnheader', { name: 'Path' })).toBeInTheDocument()
  expect(within(panel).getByRole('columnheader', { name: 'Current' })).toBeInTheDocument()
  expect(within(panel).getByRole('columnheader', { name: 'Proposed' })).toBeInTheDocument()
  expect(within(panel).getByText('SEA 2')).toBeInTheDocument()
  expect(api.find('POST', '/changes/save')).toHaveLength(0)
})

test('warnings show a review first; Confirm save saves the previewed request', async () => {
  const warning = { code: 'shared', severity: 'warning', message: 'Also changes IRRD AMS.', affected_ids: ['irrd-ams'] }
  const api = mockApi({
    'GET /platforms/sea-vm': () => PLATFORM,
    'POST /changes/preview': () => preview([warning]),
    'POST /changes/save': saved,
  })
  renderApp('/edit/platform/sea-vm')
  await editName()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  const panel = await screen.findByRole('region', { name: 'Check before saving' })
  expect(within(panel).getByText(/Also changes IRRD AMS/)).toBeInTheDocument()
  // The keyboard path: focus stays on the button, which now reads Confirm save (M22).
  expect(screen.getByRole('button', { name: 'Confirm save' })).toHaveFocus()
  expect(api.find('POST', '/changes/save')).toHaveLength(0)
  await userEvent.click(screen.getByRole('button', { name: 'Confirm save' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  expect(api.find('POST', '/changes/preview')).toHaveLength(1)
})

test('an ID that names another product warns with its path and saves on Confirm save (D-52)', async () => {
  const warning = {
    code: 'id_names_other_product',
    severity: 'warning',
    message: 'ID alertmanager is used for Docker, but it names Alertmanager. To rename it, show the installation IDs under Advanced.',
    affected_ids: ['installations[alertmanager].installation_id'],
  }
  const api = mockApi({
    'GET /platforms/sea-vm': () => PLATFORM,
    'POST /changes/preview': () => preview([warning]),
    'POST /changes/save': saved,
  })
  renderApp('/edit/platform/sea-vm')
  await editName()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  const panel = await screen.findByRole('region', { name: 'Check before saving' })
  expect(within(panel).getByText(/ID alertmanager is used for Docker/)).toBeInTheDocument()
  expect(within(panel).getByText(/installations\[alertmanager\]\.installation_id/)).toBeInTheDocument()
  expect(api.find('POST', '/changes/save')).toHaveLength(0)
  await userEvent.click(screen.getByRole('button', { name: 'Confirm save' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
})

test('blocking impacts are shown and disable Save', async () => {
  const api = mockApi({
    'GET /platforms/sea-vm': () => PLATFORM,
    'POST /changes/preview': () =>
      preview([{ code: 'unknown_team', severity: 'blocking', message: 'Team x does not exist.', affected_ids: ['x'] }]),
  })
  renderApp('/edit/platform/sea-vm')
  await editName()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('region', { name: "Can't save yet" })).toHaveTextContent(/Team x does not exist/)
  // aria-disabled, so keyboard focus stays on it (M22); clicking does nothing.
  const save = screen.getByRole('button', { name: 'Save' })
  expect(save).toHaveAttribute('aria-disabled', 'true')
  expect(save).toHaveFocus()
  await userEvent.click(save)
  expect(api.find('POST', '/changes/save')).toHaveLength(0)
})

test('a 409 shows "This record changed. Reload it." and never retries', async () => {
  const api = mockApi({
    'GET /platforms/sea-vm': () => PLATFORM,
    'POST /changes/preview': () => preview(),
    'POST /changes/save': () => ({
      status: 409,
      body: { detail: { message: 'This record changed. Reload it.', current_revision: 4 } },
    }),
  })
  renderApp('/edit/platform/sea-vm')
  await editName()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('This record changed. Reload it.')
  expect(screen.getByRole('button', { name: 'Save' })).toHaveAttribute('aria-disabled', 'true')
  // Focus moves to the way out (M22).
  expect(within(alert).getByRole('button', { name: 'Reload' })).toHaveFocus()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(api.find('POST', '/changes/save')).toHaveLength(1)
})

test('ID is editable before the first save and read-only text after', async () => {
  mockApi({ 'GET /platforms/sea-vm': () => PLATFORM })
  renderApp('/edit/platform/sea-vm')
  // Locked: no field, the ID as text with a copy button.
  expect(await screen.findByRole('button', { name: 'Copy ID sea-vm' })).toBeInTheDocument()
  expect(screen.queryByRole('textbox', { name: /^ID/ })).not.toBeInTheDocument()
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
  renderApp('/edit/platform/okd?tab=software')
  expect(await screen.findByRole('heading', { name: 'Suite software' })).toBeInTheDocument()
  await userEvent.click(await screen.findByRole('button', { name: /add suite product/i }))
  await userEvent.selectOptions(screen.getByLabelText('Product'), 'openshift')
  await userEvent.type(screen.getByLabelText('Version'), '4.14.8')
  expect(screen.getByLabelText('Product')).toHaveValue('openshift')
  expect(screen.getByLabelText('Version')).toHaveValue('4.14.8')
})

test('an empty catalog says where to add products', async () => {
  mockApi({ 'GET /platforms/sea-vm': () => PLATFORM })
  renderApp('/edit/platform/sea-vm?tab=software')
  expect(await screen.findByText(/The catalog is empty/)).toBeInTheDocument()
})

test('a layered platform records its OS in one picker and other layers below', async () => {
  const api = mockApi({
    'GET /platforms/sea-vm': () => PLATFORM,
    'GET /products': () => [
      { product_id: 'rhel', display_name: 'RHEL', package_type: 'software' },
      { product_id: 'k3s', display_name: 'K3s', package_type: 'software' },
    ],
    'POST /changes/preview': () => preview(),
    'POST /changes/save': saved,
  })
  renderApp('/edit/platform/sea-vm?tab=software')
  await screen.findByRole('option', { name: 'RHEL' })
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Operating system' }), 'rhel')
  await userEvent.type(screen.getByLabelText('OS version'), '9.4')
  const layers = screen.getByRole('region', { name: 'Software on this platform' })
  await userEvent.click(within(layers).getByRole('button', { name: /add layer/i }))
  await userEvent.selectOptions(within(layers).getByLabelText('Product'), 'k3s')
  expect(screen.getByRole('tab', { name: /Software/ })).toContainElement(screen.getByLabelText('has changes'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/changes/preview')).toHaveLength(1))
  const payload = (api.find('POST', '/changes/preview')[0].body as { payload: { installations: unknown[] } }).payload
  expect(payload.installations).toMatchObject([
    { product_id: 'rhel', recorded_version: '9.4', is_os_layer: true },
    { product_id: 'k3s', is_os_layer: false },
  ])
})

test('Discard restores the record and keeps focus in the save bar (M22)', async () => {
  mockApi({ 'GET /platforms/sea-vm': () => PLATFORM })
  renderApp('/edit/platform/sea-vm')
  await editName()
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(await screen.findByLabelText('Name')).toHaveValue('SEA')
  expect(screen.getByRole('button', { name: 'Save' })).toHaveFocus()
})

const stored = (over: Record<string, unknown>) => ({
  installation_id: 'x',
  product_id: 'x',
  recorded_version: null,
  provenance: 'manual',
  evidence_validity: 'unverified',
  owner_chart_installation_id: null,
  is_os_layer: false,
  recorded_lifecycle_phase: null,
  runtime_dependencies: [],
  assessment: ASSESSMENT,
  ...over,
})
const dep = (dependency_id: string, product_id: string) => ({
  dependency_id,
  product_id,
  recorded_version: null,
  provenance: 'manual',
  recorded_lifecycle_phase: null,
})
const ID_PRODUCTS = ['rhel', 'centos', 'docker', 'go', 'python'].map((p) => ({ product_id: p, display_name: p.toUpperCase(), package_type: 'software' }))

async function savedInstallations(api: ReturnType<typeof mockApi>) {
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/changes/preview')).toHaveLength(1))
  return (api.find('POST', '/changes/preview')[0].body as { payload: { installations: Record<string, unknown>[] } }).payload.installations
}

test('changing the OS product renames a default installation ID and keeps a hand-typed one', async () => {
  for (const [id, expected] of [['rhel', 'centos-2'], ['os-main', 'os-main']] as const) {
    sessionStorage.clear()
    const api = mockApi({
      'GET /platforms/sea-vm': () => ({
        ...PLATFORM,
        installations: [stored({ installation_id: id, product_id: 'rhel', is_os_layer: true }), stored({ installation_id: 'centos', product_id: 'docker' })],
      }),
      'GET /products': () => ID_PRODUCTS,
      'POST /changes/preview': () => preview(),
      'POST /changes/save': saved,
    })
    const { unmount } = renderApp('/edit/platform/sea-vm?tab=software')
    await screen.findAllByRole('option', { name: 'CENTOS' })
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Operating system' }), 'centos')
    const installations = await savedInstallations(api)
    expect(installations[0]).toMatchObject({ product_id: 'centos', installation_id: expected, is_os_layer: true })
    unmount()
  }
})

test('changing a runtime dependency product renames a default dependency ID and keeps a hand-typed one', async () => {
  const api = mockApi({
    'GET /platforms/sea-vm': () => ({
      ...PLATFORM,
      installations: [
        stored({
          installation_id: 'docker',
          product_id: 'docker',
          runtime_dependencies: [dep('go', 'go'), dep('python', 'python'), dep('py-main', 'python')],
        }),
      ],
    }),
    'GET /products': () => ID_PRODUCTS,
    'POST /changes/preview': () => preview(),
    'POST /changes/save': saved,
  })
  renderApp('/edit/platform/sea-vm?tab=software')
  await screen.findAllByRole('option', { name: 'GO' })
  const runtimes = () => screen.getAllByLabelText('Runtime product')
  await userEvent.selectOptions(runtimes()[0], 'python')
  await userEvent.selectOptions(runtimes()[2], 'go')
  const installations = await savedInstallations(api)
  expect(installations[0].runtime_dependencies).toMatchObject([
    { dependency_id: 'python-2', product_id: 'python' },
    { dependency_id: 'python', product_id: 'python' },
    { dependency_id: 'py-main', product_id: 'go' },
  ])
})
