import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, currentLocation, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const SERVICE = {
  service_id: 'irrd',
  display_name: 'IRRD',
  team_id: 'unassigned',
  jira_component: 'irrd',
  customer_facing: 'not_assessed',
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
      chart_installations: [],
    },
  ],
  instances: [
    { instance_id: 'irrd-sea-instance', display_name: 'IRRD SEA', hosting_platform_id: 'sea-vm', component_profile_id: 'shared', environment: null },
    { instance_id: 'irrd-iad-instance', display_name: 'IRRD IAD', hosting_platform_id: 'iad-vm', component_profile_id: 'shared', environment: null },
  ],
  meta: { revision: 2, created_by: 'u', created_at: '', updated_by: 'u', updated_at: '' },
}

const PREVIEW = { target_type: 'service', target_id: 'irrd', operation: 'upsert', base_revision: 2, diffs: [], impacts: [] }

test('instances sharing software show one block; the all-or-one choice appears only after it changes', async () => {
  const api = mockApi({
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => [{ product_id: 'postgresql', display_name: 'PostgreSQL' }],
    'POST /changes/preview': () => PREVIEW,
  })
  renderApp('/edit/service/irrd?tab=software&instance=irrd-iad-instance')

  const block = await screen.findByRole('region', { name: 'Software on all instances' })
  expect(within(within(block).getByRole('list', { name: /^Instances in/ })).getAllByRole('listitem').map((l) => l.textContent)).toEqual([
    expect.stringContaining('IRRD SEA'),
    expect.stringContaining('IRRD IAD'),
  ])
  expect(within(block).getByText(/A change here applies to both instances. Before saving/)).toBeInTheDocument()
  expect(screen.queryByRole('group', { name: /Shared software of/ })).not.toBeInTheDocument()
  expect(screen.getByText('No unsaved changes')).toBeInTheDocument()

  const version = screen.getByLabelText('Version')
  await userEvent.clear(version)
  await userEvent.type(version, '15.20')
  expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: /Software/ })).toContainElement(screen.getByLabelText('has changes'))
  const choice = screen.getByRole('group', { name: /Shared software of IRRD SEA, IRRD IAD/ })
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

test('Customer-facing is set on the Details tab and saved through the preview', async () => {
  const api = mockApi({
    'GET /services/irrd': () => SERVICE,
    'POST /changes/preview': () => ({
      ...PREVIEW,
      diffs: [{ path: 'customer_facing', change_type: 'modified', old_value: 'not_assessed', new_value: 'yes' }],
    }),
  })
  renderApp('/edit/service/irrd')
  const field = await screen.findByLabelText('Customer-facing')
  await screen.findByRole('option', { name: 'Yes' })
  expect(field).toHaveValue('not_assessed')
  await userEvent.selectOptions(field, 'yes')
  expect(screen.getByRole('tab', { name: /Details/ })).toContainElement(screen.getByLabelText('has changes'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/changes/preview')).toHaveLength(1))
  const body = api.find('POST', '/changes/preview')[0].body as { payload: { customer_facing: string }; base_revision: number }
  expect(body.payload.customer_facing).toBe('yes')
  expect(body.base_revision).toBe(2)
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

test('new service: instance IDs follow their names, instances duplicate before saving, software is recorded once and split off when it differs', async () => {
  const api = mockApi({
    'GET /platforms': () => [
      { platform_id: 'iad-vm', display_name: 'irrd.iad' },
      { platform_id: 'sea-vm', display_name: 'irrd.sea' },
    ],
    'GET /products': () => [
      { product_id: 'alertmanager', display_name: 'Alertmanager' },
      { product_id: 'irrd', display_name: 'IRRd' },
      { product_id: 'postgresql', display_name: 'PostgreSQL' },
    ],
    'GET /ids/suggest': (c) => {
      const slug = (c.params.get('name') ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
      return { id: c.params.get('kind') === 'instance' ? `${slug}-instance` : slug }
    },
    'POST /changes/duplicate': (c) => {
      const req = c.body as { draft: { instances: { instance_id: string; display_name: string }[] }; instance_id: string }
      const src = req.draft.instances.find((i) => i.instance_id === req.instance_id)!
      return {
        target_type: 'service',
        target_id: '',
        base_revision: 0,
        draft: { ...req.draft, instances: [...req.draft.instances, { ...src, instance_id: 'irrd-iad-instance-2', display_name: `${src.display_name} (copy)` }] },
        review_paths: ['instances[irrd-iad-instance-2].display_name'],
      }
    },
  })
  renderApp('/edit/service/new?tab=instances')
  await userEvent.click(await screen.findByRole('button', { name: 'Add instance' }))
  const name = await screen.findByLabelText('Name of instance 1')
  await userEvent.clear(name)
  await userEvent.type(name, 'IRRd IAD')
  await waitFor(() => expect(screen.getByLabelText(/^ID of IRRd IAD/)).toHaveValue('irrd-iad-instance'))

  // Duplicate works on the unsaved draft and sends it to the backend.
  await userEvent.click(screen.getByRole('button', { name: 'Duplicate IRRd IAD' }))
  expect(await screen.findByDisplayValue('IRRd IAD (copy)')).toBeInTheDocument()
  expect(api.find('POST', '/changes/duplicate')[0].body).toMatchObject({ kind: 'instance', instance_id: 'irrd-iad-instance' })
  // No set column on the Instances step: software belongs to the next step.
  expect(screen.queryByRole('columnheader', { name: /Software set/ })).not.toBeInTheDocument()
  // The environment is picked from the Settings list (D-43).
  const env = screen.getByLabelText('Environment for IRRd IAD')
  expect(within(env).getAllByRole('option').map((o) => o.textContent)).toEqual(['Not set', 'production', 'staging', 'development', 'test'])
  await userEvent.selectOptions(env, 'production')
  expect(env).toHaveValue('production')
  const copy = screen.getByLabelText('Name of instance 2')
  await userEvent.clear(copy)
  await userEvent.type(copy, 'IRRd SEA')

  await userEvent.click(within(screen.getByRole('table', { name: 'Instances' })).getAllByRole('button', { name: 'Software' })[0])
  expect(currentLocation).toBe('/edit/service/new?tab=software&instance=irrd-iad-instance')
  const all = await screen.findByRole('region', { name: 'Software on all instances' })
  expect(screen.queryByRole('combobox', { name: /Software set/ })).not.toBeInTheDocument()

  // D-77: an empty set opens on the chooser; its Add software starts Installed directly.
  const chooser = within(all).getByRole('region', { name: 'What does this service run?' })
  expect(within(chooser).getAllByRole('listitem').map((l) => l.querySelector('p')?.textContent)).toEqual([
    'Container',
    'Helm chart',
    'Installed directly',
  ])
  expect(within(chooser).getByRole('button', { name: /Read a compose file/ })).toBeInTheDocument()
  // New rows start on "Choose a product"; the installation ID follows the product.
  await userEvent.click(within(chooser).getByRole('button', { name: 'Add software' }))
  expect(within(all).queryByRole('region', { name: 'What does this service run?' })).toBeNull()
  // The sections, built alike, in order: Containers, Helm charts, Installed directly.
  expect(within(all).getAllByRole('heading', { level: 4 }).map((h) => h.textContent)).toEqual([
    'Containers 0',
    'Helm charts 0',
    'Installed directly 1',
  ])
  await userEvent.click(within(within(all).getByRole('region', { name: 'Installed directly' })).getByRole('button', { name: 'Add software' }))
  // Advanced stays closed by default.
  expect(screen.getByText('Advanced').closest('details')).not.toHaveAttribute('open')
  await userEvent.click(screen.getByRole('checkbox', { name: 'Show installation and chart IDs' }))
  const products = within(all).getAllByLabelText('Product')
  expect(products.map((p) => (p as HTMLSelectElement).value)).toEqual(['', ''])
  expect(within(products[0]).getByRole('option', { name: 'Choose a product' })).toBeDisabled()
  await userEvent.selectOptions(products[0], 'irrd')
  await userEvent.selectOptions(products[1], 'postgresql')
  expect(within(all).getAllByLabelText('Installation ID').map((i) => (i as HTMLInputElement).value)).toEqual(['irrd', 'postgresql'])
  await userEvent.type(within(all).getAllByLabelText('Version')[0], '2.7.5')
  // The set is named from its instances automatically.
  expect(screen.getByLabelText('Set name (IRRd IAD, IRRd SEA)')).toHaveValue('IRRd IAD, IRRd SEA software')

  // Split SEA off from the one menu: it starts as a copy; IAD keeps the original.
  await userEvent.click(within(all).getByRole('button', { name: /Split an instance off/ }))
  await userEvent.click(await screen.findByRole('menuitem', { name: 'IRRd SEA' }))
  const sea = await screen.findByRole('region', { name: 'Software on IRRd SEA' })
  const iad = screen.getByRole('region', { name: 'Software on IRRd IAD' })
  expect(within(sea).getAllByLabelText('Version').map((v) => (v as HTMLInputElement).value)).toEqual(['2.7.5', ''])
  await userEvent.clear(within(sea).getAllByLabelText('Version')[0])
  await userEvent.type(within(sea).getAllByLabelText('Version')[0], '2.8.0')
  expect(within(iad).getAllByLabelText('Version')[0]).toHaveValue('2.7.5')
  expect(screen.getByLabelText('Set name (IRRd IAD)')).toHaveValue('IRRd IAD software')
  expect(screen.getByLabelText('Set name (IRRd SEA)')).toHaveValue('IRRd SEA software')

  // Put it back: one block again, the copy is gone.
  await userEvent.selectOptions(within(sea).getByLabelText('Same software as (IRRd SEA)'), within(sea).getByRole('option', { name: 'IRRd IAD' }))
  await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Use the same software' }))
  expect(await screen.findByRole('region', { name: 'Software on all instances' })).toBeInTheDocument()
  expect(screen.queryByLabelText('Set name (IRRd SEA)')).not.toBeInTheDocument()
  expect(screen.getAllByLabelText('Version')[0]).toHaveValue('2.7.5')
})

test('new service Review previews once and never again after Create (no "ID already in use" flash)', async () => {
  let saved = false
  const api = mockApi({
    'GET /ids/suggest': () => ({ id: 'edge' }),
    'GET /services': () => (saved ? [{ ...SERVICE, service_id: 'edge', display_name: 'Edge' }] : []),
    'GET /services/edge': () => ({ ...SERVICE, service_id: 'edge', display_name: 'Edge' }),
    'POST /changes/preview': () =>
      saved
        ? { ...PREVIEW, impacts: [{ code: 'id_taken', severity: 'blocking', message: 'This ID is already in use.', refs: ['edge'] }] }
        : { ...PREVIEW, diffs: [{ path: 'display_name', before: null, after: 'Edge' }] },
    'POST /changes/save': () => ((saved = true), { target_type: 'service', target_id: 'edge', revision: 1, impacts: [] }),
  })
  renderApp('/edit/service/new')
  await userEvent.type(await screen.findByLabelText('Name'), 'Edge')
  await waitFor(() => expect(screen.getByLabelText(/^ID/)).toHaveValue('edge'))
  await userEvent.click(within(screen.getByRole('list', { name: 'Steps' })).getByRole('button', { name: /Review/ }))
  expect(await screen.findByRole('region', { name: 'Changes' })).toBeInTheDocument()
  const before = api.find('POST', '/changes/preview').length
  expect(before).toBe(1)

  await userEvent.click(screen.getByRole('button', { name: 'Create' }))
  await waitFor(() => expect(currentLocation).toBe('/edit/service/edge'))
  // Create confirms the preview on screen; the saved request is never previewed again.
  expect(api.find('POST', '/changes/preview')).toHaveLength(before)
  expect(screen.queryByText(/already in use/)).not.toBeInTheDocument()
})

test('Helm charts belong to the software block: shared by its instances, copied on split, replaced on Same software as', async () => {
  const CHART = { chart_installation_id: 'nginx', product_id: 'ingress-nginx', chart_version: '4.4.4', release_name: 'ingress-nginx', namespace: 'irrd', repo_url_override: null }
  const shared = { ...SERVICE, component_profiles: [{ ...SERVICE.component_profiles[0], chart_installations: [CHART] }] }
  mockApi({
    'GET /services/irrd': () => shared,
    'GET /ids/suggest': () => ({ id: 'irrd-sea-software' }),
    'GET /products': () => [
      { product_id: 'postgresql', display_name: 'PostgreSQL' },
      { product_id: 'ingress-nginx', display_name: 'ingress-nginx', package_type: 'helm-chart' },
    ],
  })
  renderApp('/edit/service/irrd?tab=software')
  const all = await screen.findByRole('region', { name: 'Software on all instances' })
  // One Helm charts section for the block, not one per instance.
  expect(within(all).getAllByRole('region', { name: 'Chart installations' })).toHaveLength(1)
  expect(within(all).getByLabelText('Chart ingress-nginx')).toBeInTheDocument()
  // Split off is one real button for the set, not one per instance or link text.
  const split = within(all).getByRole('button', { name: /Split an instance off/ })
  expect(split).toHaveClass('border-border', 'bg-background')
  expect(within(all).queryByRole('button', { name: /runs different versions/ })).toBeNull()

  await userEvent.click(split)
  await userEvent.click(await screen.findByRole('menuitem', { name: 'IRRD SEA' }))
  // Split sets keep Same software as; a set with one instance has no split menu.
  const sea = await screen.findByRole('region', { name: 'Software on IRRD SEA' })
  const iad = screen.getByRole('region', { name: 'Software on IRRD IAD' })
  expect(within(sea).queryByRole('button', { name: /Split an instance off/ })).toBeNull()
  // The copy has the chart too, under a new ID; IAD keeps the original.
  expect(within(sea).getByLabelText('Chart ingress-nginx')).toBeInTheDocument()
  expect(within(iad).getByLabelText('Chart ingress-nginx')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('checkbox', { name: 'Show installation and chart IDs' }))
  expect(within(sea).getByRole('textbox', { name: 'Chart installation ID' })).toHaveValue('nginx-irrd-sea-instance')
  // A saved chart installation's ID is read-only text with a copy button, not a field.
  expect(within(iad).queryByRole('textbox', { name: 'Chart installation ID' })).not.toBeInTheDocument()
  expect(within(iad).getByRole('button', { name: 'Copy ID nginx' })).toBeInTheDocument()

  // Putting it back replaces its own list, so it asks first.
  await userEvent.selectOptions(within(sea).getByLabelText('Same software as (IRRD SEA)'), within(sea).getByRole('option', { name: 'IRRD IAD' }))
  const dialog = await screen.findByRole('dialog', { name: 'Same software as IRRD IAD' })
  expect(dialog).toHaveTextContent('IRRD SEA will run what IRRD IAD runs, including Helm charts.')
  expect(dialog).toHaveTextContent('1 software entry and a Helm chart (ingress-nginx)')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Use the same software' }))
  const merged = await screen.findByRole('region', { name: 'Software on all instances' })
  expect(within(merged).queryByRole('textbox', { name: 'Chart installation ID' })).not.toBeInTheDocument()
  expect(within(merged).getAllByRole('button', { name: /^Copy ID / }).map((b) => b.getAttribute('aria-label'))).toEqual(['Copy ID nginx'])
})

test('an instance value from before the list shows as not on the list', async () => {
  mockApi({ 'GET /services/irrd': () => ({ ...SERVICE, instances: [{ ...SERVICE.instances[0], environment: 'prod' }, SERVICE.instances[1]] }) })
  renderApp('/edit/service/irrd?tab=instances')
  const env = await screen.findByLabelText('Environment for IRRD SEA')
  expect(env).toHaveValue('prod')
  expect(within(env).getByRole('option', { name: 'prod (not on the list)' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'the Environments list in Settings' })).toHaveAttribute('href', '/settings#environments')
})

test("an empty set's chooser adds a Helm chart; Add container with no builds shows Containers' catalog note", async () => {
  const empty = { ...SERVICE, component_profiles: [{ ...SERVICE.component_profiles[0], installations: [], chart_installations: [] }] }
  mockApi({
    'GET /services/irrd': () => empty,
    'GET /ids/suggest': () => ({ id: 'irrd-rrdp' }),
    'GET /images/builds': () => [],
    'GET /products': () => [{ product_id: 'rrdp-chart', display_name: 'RRDP', package_type: 'helm-chart', chart_name: 'rrdp' }],
  })
  renderApp('/edit/service/irrd?tab=software')
  const all = await screen.findByRole('region', { name: 'Software on all instances' })
  const chooser = within(all).getByRole('region', { name: 'What does this service run?' })
  await userEvent.click(within(chooser).getByRole('button', { name: 'Add chart' }))
  const charts = await within(all).findByRole('region', { name: 'Chart installations' })
  expect(await within(charts).findByRole('heading', { name: 'Helm charts 1' })).toBeInTheDocument()
  expect(within(charts).getByLabelText('Chart rrdp')).toBeInTheDocument()
  const containers = within(all).getByRole('region', { name: 'Containers' })
  expect(within(containers).getByText(/No image builds in the catalog yet/)).toBeInTheDocument()
  expect(within(containers).getByRole('button', { name: 'Add container' })).toBeDisabled()
  expect(within(within(all).getByRole('region', { name: 'Installed directly' })).getByText('Nothing installed on the host outside a container or chart.')).toBeInTheDocument()
})

test('saved IDs read as text with a copy button; only a new instance gets an ID field', async () => {
  mockApi({ 'GET /services/irrd': () => SERVICE, 'GET /ids/suggest': () => ({ id: 'irrd-new-instance' }) })
  renderApp('/edit/service/irrd?tab=instances')
  expect(await screen.findByRole('button', { name: `Copy ID ${SERVICE.instances[0].instance_id}` })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: `Copy ID ${SERVICE.instances[1].instance_id}` })).toBeInTheDocument()
  expect(screen.queryByRole('textbox', { name: /^ID of / })).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Add instance' }))
  expect(await screen.findAllByRole('textbox', { name: /^ID of / })).toHaveLength(1)
})

test("a saved service's ID is text on the Details tab", async () => {
  mockApi({ 'GET /services/irrd': () => SERVICE })
  renderApp('/edit/service/irrd')
  expect(await screen.findByRole('button', { name: 'Copy ID irrd' })).toBeInTheDocument()
  expect(screen.queryByRole('textbox', { name: /^ID/ })).not.toBeInTheDocument()
})
