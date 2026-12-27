import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, LABELS, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const install = (over: Record<string, unknown>) => ({
  installation_id: 'db',
  product_id: 'postgresql',
  recorded_version: '16.1',
  provenance: 'manual',
  evidence_validity: 'unverified',
  owner_chart_installation_id: null,
  chart_context: null,
  is_os_layer: false,
  recorded_lifecycle_phase: null,
  runtime_dependencies: [],
  assessment: ASSESSMENT,
  ...over,
})

const SERVICE = {
  service_id: 'irrd',
  display_name: 'IRRD',
  team_id: 'unassigned',
  jira_component: 'irrd',
  assessment: ASSESSMENT,
  component_profiles: [
    {
      profile_id: 'p',
      display_name: 'P',
      installations: [
        install({}),
        install({ installation_id: 'irrd', product_id: 'irrd', recorded_version: '4.4.0', provenance: 'chart-default', evidence_validity: 'stale-chart-context', owner_chart_installation_id: 'irrd-release' }),
      ],
      chart_installations: [
        { chart_installation_id: 'irrd-release', product_id: 'irrd-chart', chart_version: '2.1.0', release_name: 'irrd', namespace: 'irrd', repo_url_override: null },
      ],
    },
  ],
  instances: [
    {
      instance_id: 'sea',
      display_name: 'SEA',
      hosting_platform_id: 'k8s',
      component_profile_id: 'p',
      environment: null,
    },
  ],
  meta: { revision: 3, created_by: 'u', created_at: '', updated_by: 'u', updated_at: '' },
}

const PRODUCTS = [
  { product_id: 'irrd-chart', display_name: 'IRRD chart', package_type: 'helm-chart', chart_name: 'irrd' },
  { product_id: 'irrd', display_name: 'IRRD app', package_type: 'software' },
  { product_id: 'postgresql', display_name: 'PostgreSQL', package_type: 'software' },
  { product_id: 'pg-alt', display_name: 'Postgres', package_type: 'software' },
]

const candidate = (over: Record<string, unknown>) => ({
  candidate_id: 'chart:',
  source: 'chart',
  path: 'Chart.yaml',
  name: 'irrd',
  discovered_version: '4.4.2',
  version: '4.4.2',
  provenance: 'chart-default',
  product_ids: ['irrd'],
  status: 'matched',
  note: null,
  existing_installation_id: 'irrd',
  existing_version: '4.4.0',
  ...over,
})

const DISCOVERY = {
  chart_installation_id: 'irrd-release',
  chart_name: 'irrd',
  chart_version: '2.1.0',
  app_version: '4.4.2',
  archive_url: 'https://charts.test/irrd-2.1.0.tgz',
  chart_context: 'https://charts.test|irrd|2.1.0',
  candidates: [
    candidate({}),
    candidate({
      candidate_id: 'image:charts/postgresql:image',
      source: 'image',
      path: 'charts/postgresql:image',
      name: 'postgresql',
      discovered_version: '16.3.0',
      version: null,
      provenance: 'helm-values',
      product_ids: ['pg-alt', 'postgresql'],
      status: 'ambiguous',
      note: 'Matches 2 catalog products',
      existing_installation_id: null,
      existing_version: null,
    }),
  ],
  warnings: ['Imported values do not prove what is actually running.'],
  artifacthub: null,
  artifacthub_note: null,
  suggestions: [],
}

test('chart components live inside the chart; discovery needs explicit selection', async () => {
  const labels = { ...LABELS, VersionProvenance: { 'chart-default': 'Chart default', 'helm-values': 'Imported values', manual: 'Manual' }, EvidenceValidity: { 'stale-chart-context': 'Stale chart context' } }
  const adopted = structuredClone(SERVICE) as typeof SERVICE
  adopted.component_profiles[0].installations[1].recorded_version = '4.4.2'
  const api = mockApi({
    'GET /labels': () => labels,
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /helm/discover': () => DISCOVERY,
    'POST /helm/adopt': () => ({ draft: adopted, review_paths: ['component_profiles[p].installations[irrd].recorded_version'], skipped: [] }),
  })
  renderApp('/edit/service/irrd?tab=software')

  const chart = await screen.findByLabelText('Chart irrd')
  const components = within(chart).getByLabelText('Chart components')
  expect(await within(components).findByText('IRRD app')).toBeInTheDocument()
  expect(await within(components).findByText('Stale chart context')).toBeInTheDocument()
  expect(within(components).getByLabelText('Provenance: Chart default')).toBeInTheDocument()
  // the chart-owned installation is not in the independent software list
  expect(screen.getAllByLabelText('Version')).toHaveLength(1)

  await userEvent.click(within(chart).getByRole('button', { name: /Discover components/ }))
  await userEvent.upload(screen.getByLabelText('Values file'), new File(['image:\n  tag: 1\n'], 'values.yaml'))
  await userEvent.click(screen.getByRole('button', { name: 'Discover' }))
  const table = await screen.findByLabelText('Discovered candidates')
  expect(within(table).getByLabelText('Provenance: Imported values')).toBeInTheDocument()
  expect(within(table).getByText(/Ambiguous/)).toBeInTheDocument()
  const add = screen.getByRole('button', { name: 'Add selected to draft' })
  expect(add).toBeDisabled() // nothing is selected automatically

  await userEvent.click(within(table).getByLabelText('Select irrd (Chart.yaml)'))
  await userEvent.click(within(table).getByLabelText('Select postgresql (charts/postgresql:image)'))
  await userEvent.selectOptions(within(table).getByLabelText('Product for postgresql'), 'postgresql')
  await userEvent.type(within(table).getByLabelText('Version for postgresql'), '16.3.0')
  await userEvent.click(screen.getByLabelText('Link db to this chart'))
  await userEvent.click(add)

  await waitFor(() => expect(api.find('POST', '/helm/adopt')).toHaveLength(1))
  const body = api.find('POST', '/helm/adopt')[0].body as {
    chart_context: string
    selections: { product_id: string; version_override: string | null }[]
    link_installation_ids: string[]
    profile_id: string
  }
  // Discovery and adoption address the chart's software set (D-42).
  expect(body.profile_id).toBe('p')
  expect(api.find('POST', '/helm/discover')[0].body).toMatchObject({ profile_id: 'p', chart_installation_id: 'irrd-release' })
  expect(body.chart_context).toBe('https://charts.test|irrd|2.1.0')
  expect(body.selections.map((s) => [s.product_id, s.version_override])).toEqual([
    ['irrd', '4.4.2'],
    ['postgresql', '16.3.0'],
  ])
  expect(body.link_installation_ids).toEqual(['db'])
  expect(await screen.findByLabelText('Version of irrd')).toHaveValue('4.4.2')
  expect(screen.getByLabelText('Version of irrd')).toHaveClass('ring-2')
})

test('chart components read as text, explain Unknown versions, and unlink in bulk', async () => {
  const labels = { ...LABELS, VersionProvenance: { 'chart-default': 'Chart default', manual: 'Manual' } }
  const svc = structuredClone(SERVICE) as typeof SERVICE
  const owned = svc.component_profiles[0].installations[1]
  owned.recorded_version = null as unknown as string
  svc.component_profiles[0].installations.push({ ...owned, installation_id: 'irrd2', product_id: 'postgresql', recorded_version: '16.1' })
  const api = mockApi({
    'GET /labels': () => labels,
    'GET /services/irrd': () => svc,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /changes/preview': () => ({ target_type: 'service', target_id: 'irrd', operation: 'upsert', base_revision: 2, diffs: [{ path: 'x', change_type: 'changed', old_value: 1, new_value: 2 }], impacts: [] }),
    'POST /changes/save': () => ({ target_type: 'service', target_id: 'irrd', revision: 3, impacts: [] }),
  })
  renderApp('/edit/service/irrd?tab=software')
  const components = await screen.findByLabelText('Chart components')
  expect(await within(components).findByLabelText(/^Unknown version: Discovery couldn't pick one version/)).toBeInTheDocument()
  expect(within(components).getByText('16.1')).toBeInTheDocument()
  expect(within(components).queryByRole('textbox')).not.toBeInTheDocument()
  await userEvent.click(within(components).getByRole('button', { name: 'Change version of PostgreSQL' }))
  expect(within(components).getByLabelText('Version of irrd2')).toHaveValue('16.1')

  await userEvent.click(within(components).getByLabelText('Select IRRD app'))
  expect(screen.getByText('selected').parentElement).toHaveTextContent('1 selected')
  await userEvent.click(screen.getByRole('button', { name: 'Select all 2 matching' }))
  expect(screen.getByText('selected').parentElement).toHaveTextContent('2 selected')
  await userEvent.click(screen.getByRole('button', { name: 'Unlink selected' }))
  expect(screen.queryByLabelText('Chart components')).not.toBeInTheDocument()
  expect(screen.getAllByLabelText('Version')).toHaveLength(3)

  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/changes/preview')).toHaveLength(1))
  const payload = (api.find('POST', '/changes/preview')[0].body as { payload: { component_profiles: { installations: { owner_chart_installation_id: string | null }[] }[] } }).payload
  expect(payload.component_profiles[0].installations.every((i) => i.owner_chart_installation_id === null)).toBe(true)
})

const suggestion = (over: Record<string, unknown>) => ({
  suggestion_id: 'prometheus',
  candidate_ids: ['image:server.image'],
  found: 'quay.io/prometheus/prometheus',
  draft: {
    product_id: 'prometheus',
    display_name: 'Prometheus',
    purpose: 'Found by Discover in the irrd 2.1.0 chart.',
    package_type: 'software',
      lifecycle_source: 'endoflife:prometheus',
    release_source: 'endoflife:prometheus',
    extended_support_purchased: false,
    manual_lifecycle: [],
    chart_repo_url: null,
    chart_name: null,
    candidate_product_ids: [],
  },
  source: 'endoflife',
  source_note: 'endoflife.date lists prometheus: support dates and releases.',
  declared: true,
  selected: true,
  selection_note: null,
  similar_product_ids: [],
  similar_note: null,
  ...over,
})

test('Not in catalog: suggestions start ticked as the backend says and add through preview → save', async () => {
  const unmatched = candidate({
    candidate_id: 'image:server.image',
    source: 'image',
    path: 'server.image',
    name: 'prometheus',
    product_ids: [],
    status: 'unmatched',
    existing_installation_id: null,
    existing_version: null,
  })
  const first = {
    ...DISCOVERY,
    candidates: [unmatched],
    warnings: [],
    artifacthub: {
      key: 'acme/irrd',
      version: '2.1.0',
      page_url: 'https://artifacthub.io/packages/helm/acme/irrd',
      deprecated: false,
      images: ['quay.io/prometheus/prometheus:v3.1.0'],
      source_links: [],
    },
    artifacthub_note: null,
    suggestions: [
      suggestion({
        source: 'chart-links',
        draft: { ...suggestion({}).draft, lifecycle_source: null, release_source: 'github:prometheus/prometheus' },
        anitya_source: 'anitya:6527',
        anitya_note: 'release-monitoring.org tracks prometheus/prometheus (prometheus), outside the GitHub quota.',
      }),
      suggestion({
        suggestion_id: 'configreloader',
        found: 'quay.io/prometheus-operator/config-reloader',
        draft: { ...suggestion({}).draft, product_id: 'config-reloader', display_name: 'Config Reloader' },
        selected: false,
        selection_note: 'A helper image with nothing to track on its own.',
      }),
    ],
  }
  const second = {
    ...first,
    candidates: [{ ...unmatched, product_ids: ['prometheus'], status: 'matched' }],
    suggestions: [],
  }
  let calls = 0
  const api = mockApi({
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /helm/discover': () => (calls++ === 0 ? first : second),
    'POST /changes/preview': () => ({ target_type: 'software_product', target_id: 'prometheus', operation: 'upsert', base_revision: 0, diffs: [], impacts: [] }),
    'POST /changes/save': () => ({ target_type: 'software_product', target_id: 'prometheus', operation: 'upsert', revision: 1, preview: {} }),
  })
  renderApp('/edit/service/irrd?tab=software')
  const chart = await screen.findByLabelText('Chart irrd')
  await userEvent.click(within(chart).getByRole('button', { name: /Discover components/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Discover' }))

  const section = await screen.findByLabelText('Not in catalog')
  expect(screen.getByLabelText('Declared on Artifact Hub')).toHaveTextContent('quay.io/prometheus/prometheus:v3.1.0')
  expect(within(section).getByLabelText('Add Prometheus to the catalog')).toBeChecked()
  expect(within(section).getByLabelText('Add Config Reloader to the catalog')).not.toBeChecked()
  expect(within(section).getAllByText('A helper image with nothing to track on its own.').length).toBeGreaterThan(0)
  // Long cells truncate behind focusable tooltips, never a bare title (DESIGN §4).
  expect(within(section).getByLabelText('quay.io/prometheus-operator/config-reloader')).toHaveAttribute('tabindex', '0')
  expect(within(section).getByLabelText(/^release-monitoring.org: release-monitoring.org tracks/)).toHaveAttribute('tabindex', '0')
  expect(screen.getByRole('dialog').querySelector('[title]')).toBeNull()
  await userEvent.clear(within(section).getByLabelText('Name for quay.io/prometheus/prometheus'))
  await userEvent.type(within(section).getByLabelText('Name for quay.io/prometheus/prometheus'), 'Prometheus Server')

  // D-34: the Anitya project is offered unticked; ticking it uses it instead.
  const useAnitya = within(section).getByLabelText('Use anitya:6527 for Prometheus Server')
  expect(useAnitya).not.toBeChecked()
  await userEvent.click(useAnitya)

  await userEvent.click(within(section).getByRole('button', { name: 'Add 1 to catalog' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  const req = api.find('POST', '/changes/preview')[0].body as {
    target_id: string
    base_revision: number
    payload: { display_name: string; release_source: string }
  }
  expect([req.target_id, req.base_revision, req.payload.display_name]).toEqual(['prometheus', 0, 'Prometheus Server'])
  expect(req.payload.release_source).toBe('anitya:6527')
  // Discover re-matches after the save; the suggestion is gone.
  await waitFor(() => expect(api.find('POST', '/helm/discover')).toHaveLength(2))
  await waitFor(() => expect(screen.queryByLabelText('Not in catalog')).not.toBeInTheDocument())
})

// --- D-44 points 4, 5 and 9 ---

const KEPT = {
  origin: 'download',
  source: 'https://charts.test/irrd-2.1.0.tgz',
  read_at: '2026-12-27T10:00:00Z',
  digest: 'abc',
  kept: true,
  note: null,
}

test('the stale badge on a chart component explains itself in a focusable tooltip', async () => {
  mockApi({
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
  })
  renderApp('/edit/service/irrd?tab=software')
  const chart = await screen.findByLabelText('Chart irrd')
  const stale = within(chart).getByLabelText(/: the chart version or repository changed since this version was discovered/)
  expect(stale).toHaveAttribute('tabindex', '0')
  expect(chart.querySelector('[title]')).toBeNull()
})

test('a version already read offers its components from the kept copy, and Read again bypasses it', async () => {
  const api = mockApi({
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /helm/kept-read': () => KEPT,
    'POST /helm/discover': (c) => ({
      ...DISCOVERY,
      read: { ...KEPT, kept: !(c.body as { read_again: boolean }).read_again },
    }),
  })
  renderApp('/edit/service/irrd?tab=software')
  const chart = await screen.findByLabelText('Chart irrd')
  await userEvent.click(within(chart).getByRole('button', { name: /Discover components/ }))
  // Offered without selecting Discover; nothing is ticked.
  expect(await screen.findByText('Read 2026-12-27 from https://charts.test/irrd-2.1.0.tgz, kept copy')).toBeInTheDocument()
  expect(api.find('POST', '/helm/discover')[0].body).toMatchObject({ read_again: false, archive_base64: null })
  expect(screen.getByRole('button', { name: 'Add selected to draft' })).toBeDisabled()

  await userEvent.click(screen.getByRole('button', { name: 'Read again' }))
  await waitFor(() => expect(api.find('POST', '/helm/discover')).toHaveLength(2))
  expect(api.find('POST', '/helm/discover')[1].body).toMatchObject({ read_again: true })
  expect(await screen.findByText('Read 2026-12-27 from https://charts.test/irrd-2.1.0.tgz')).toBeInTheDocument()
})

test('an uploaded chart archive is sent instead of a download; Use discovered version replaces a version entered by hand', async () => {
  const byHand = candidate({
    candidate_id: 'image:image',
    source: 'image',
    path: 'image',
    name: 'postgresql',
    discovered_version: '16.3.0',
    version: '16.3.0',
    product_ids: ['postgresql'],
    status: 'manual-override',
    note: 'Manual override is kept',
    existing_installation_id: 'db',
    existing_version: '16.1',
  })
  const api = mockApi({
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /helm/kept-read': () => null,
    'POST /helm/discover': () => ({
      ...DISCOVERY,
      candidates: [byHand],
      read: { ...KEPT, origin: 'upload', source: 'irrd-2.1.0.tgz', kept: false },
    }),
    'POST /helm/adopt': () => ({ draft: SERVICE, review_paths: [], skipped: [] }),
  })
  renderApp('/edit/service/irrd?tab=software')
  const chart = await screen.findByLabelText('Chart irrd')
  await userEvent.click(within(chart).getByRole('button', { name: /Discover components/ }))
  // No repository URL: the upload section is open and says why.
  expect(await screen.findByText(/No chart repository URL: upload the chart archive below/)).toBeInTheDocument()
  await userEvent.upload(screen.getByLabelText('Chart archive'), new File(['tgz'], 'irrd-2.1.0.tgz'))
  await userEvent.click(screen.getByRole('button', { name: 'Discover' }))
  await waitFor(() => expect(api.find('POST', '/helm/discover')).toHaveLength(1))
  expect(api.find('POST', '/helm/discover')[0].body).toMatchObject({
    archive_base64: btoa('tgz'),
    archive_name: 'irrd-2.1.0.tgz',
  })

  const table = await screen.findByLabelText('Discovered candidates')
  const select = within(table).getByLabelText('Select postgresql (image)')
  expect(select).toBeDisabled() // a version entered by hand is kept unless replaced explicitly
  expect(within(table).getByLabelText('Version for postgresql')).toHaveValue('16.1')
  await userEvent.click(within(table).getByLabelText(/^Use discovered version 16.3.0 for postgresql/))
  expect(select).toBeChecked()
  expect(within(table).getByLabelText('Version for postgresql')).toHaveValue('16.3.0')
  await userEvent.click(screen.getByRole('button', { name: 'Add selected to draft' }))
  await waitFor(() => expect(api.find('POST', '/helm/adopt')).toHaveLength(1))
  const body = api.find('POST', '/helm/adopt')[0].body as { selections: { use_discovered?: boolean }[] }
  expect(body.selections).toEqual([expect.objectContaining({ product_id: 'postgresql', use_discovered: true })])
})

test('Add component offers catalog software the chart does not own; Add software offers no Helm charts', async () => {
  const added = structuredClone(SERVICE) as typeof SERVICE
  added.component_profiles[0].installations.push(
    install({ installation_id: 'postgresql', recorded_version: '16.4', owner_chart_installation_id: 'irrd-release' }),
  )
  const api = mockApi({
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /helm/add-component': () => ({ draft: added, review_paths: [], skipped: [] }),
  })
  renderApp('/edit/service/irrd?tab=software')
  const chart = await screen.findByLabelText('Chart irrd')
  await userEvent.click(within(chart).getByRole('button', { name: 'Add component' }))
  const picker = within(chart).getByLabelText('Component product')
  const offered = within(picker).getAllByRole('option').map((o) => o.textContent)
  expect(offered).toEqual(['Choose a product', 'PostgreSQL', 'Postgres']) // not the chart, not IRRD app (owned)
  expect(within(chart).getByRole('link', { name: /Add a product/ })).toHaveAttribute('href', '/catalog/new')
  await userEvent.selectOptions(picker, 'postgresql')
  await userEvent.type(within(chart).getByLabelText('Component version'), '16.4')
  await userEvent.click(within(chart).getByRole('button', { name: 'Add to chart' }))
  await waitFor(() => expect(api.find('POST', '/helm/add-component')).toHaveLength(1))
  expect(api.find('POST', '/helm/add-component')[0].body).toMatchObject({
    profile_id: 'p',
    chart_installation_id: 'irrd-release',
    product_id: 'postgresql',
    version: '16.4',
  })
  expect(await within(chart).findByText('PostgreSQL')).toBeInTheDocument()

  const software = screen.getAllByLabelText('Product')[0]
  expect(within(software).queryByRole('option', { name: 'IRRD chart' })).toBeNull()
})
