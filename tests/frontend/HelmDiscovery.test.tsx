import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, mockApi, renderApp } from './helpers'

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
  { product_id: 'pg-image', display_name: 'postgres', package_type: 'image', builds: [{ tag: '16.1' }, { tag: '16.3.0' }] },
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
      existing_version: null,
    }),
  ],
  warnings: ['Imported values do not prove what is actually running.'],
  artifacthub: null,
  artifacthub_note: null,
  suggestions: [],
}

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

// --- D-44 points 5 and 9 ---

const KEPT = {
  origin: 'download',
  source: 'https://charts.test/irrd-2.1.0.tgz',
  read_at: '2026-12-27T10:00:00Z',
  digest: 'abc',
  kept: true,
  note: null,
}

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
  expect(screen.getByRole('button', { name: 'Add selected' })).toBeDisabled()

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
    provenance: 'helm-values',
    product_ids: ['pg-image'],
    status: 'manual-override',
    note: 'Manual override is kept',
    existing_version: '16.1',
    build_in_catalog: true,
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
  await userEvent.click(screen.getByRole('button', { name: 'Add selected' }))
  await waitFor(() => expect(api.find('POST', '/helm/adopt')).toHaveLength(1))
  const body = api.find('POST', '/helm/adopt')[0].body as { selections: { use_discovered?: boolean }[] }
  expect(body.selections).toEqual([expect.objectContaining({ product_id: 'pg-image', use_discovered: true })])
})


test('Add software offers no Helm charts, and a chart has no Add component (D-76)', async () => {
  mockApi({
    'GET /services/irrd': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
  })
  renderApp('/edit/service/irrd?tab=software')
  const chart = await screen.findByLabelText('Chart irrd')
  expect(within(chart).queryByRole('button', { name: 'Add component' })).toBeNull()
  const software = screen.getAllByLabelText('Product')[0]
  expect(within(software).queryByRole('option', { name: 'IRRD chart' })).toBeNull()
})
