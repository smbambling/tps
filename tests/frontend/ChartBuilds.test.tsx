import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { EvaluatedBaseImage, EvaluatedInstallation } from '@/api/types'
import { withBaseImages } from '@/lib/installations'

import { ASSESSMENT, inst, LABELS, mockApi, renderApp } from './helpers'

// D-73 (M56): Helm charts deploy builds: a chart's build sits in the chart over its contents;
// the editor picks builds from the catalog; Discover lists images with no build apart.

beforeEach(() => sessionStorage.clear())

const row = (over: Record<string, unknown>) => inst(over) as unknown as EvaluatedInstallation
const image = (over: Record<string, unknown>) => ({ installation_id: 'prom', ...over }) as unknown as EvaluatedBaseImage

test("a chart's build follows the chart and its plain components, its contents one level under it", () => {
  const rows = [
    row({ installation_id: 'pg' }),
    row({ installation_id: 'kps', kind: 'chart' }),
    row({ installation_id: 'am', owner_chart_installation_id: 'kps' }),
    row({ installation_id: 'go', kind: 'runtime_dependency', parent_installation_id: 'am' }),
    row({ installation_id: 'prom/prometheus', image_installation_id: 'prom' }),
    row({ installation_id: 'other', kind: 'chart' }),
  ]
  const entries = withBaseImages(rows, [image({ owner_chart_installation_id: 'kps' })])
  expect(entries.map((e) => [e.type === 'installation' ? e.inst.installation_id : e.ref.installation_id, e.depth])).toEqual([
    ['pg', 0],
    ['kps', 0],
    ['am', 1],
    ['go', 2],
    ['prom', 1],
    ['prom/prometheus', 2],
    ['other', 0],
  ])
})

const install = (over: Record<string, unknown>) => ({
  installation_id: 'prom',
  product_id: 'prometheus-image',
  recorded_version: 'v3.17.0',
  provenance: 'chart-default',
  evidence_validity: 'valid',
  owner_chart_installation_id: 'mon',
  chart_context: '|kps|96.9.5',
  is_os_layer: false,
  recorded_lifecycle_phase: null,
  runtime_dependencies: [],
  assessment: ASSESSMENT,
  ...over,
})

const SERVICE = {
  service_id: 'mon',
  display_name: 'Monitoring',
  team_id: 'unassigned',
  jira_component: null,
  assessment: ASSESSMENT,
  component_profiles: [
    {
      profile_id: 'p',
      display_name: 'P',
      installations: [install({})],
      chart_installations: [
        { chart_installation_id: 'mon', product_id: 'kps', chart_version: '96.9.5', release_name: 'mon', namespace: 'mon', repo_url_override: null },
      ],
    },
  ],
  instances: [{ instance_id: 'ocp', display_name: 'OCP', hosting_platform_id: 'k8s', component_profile_id: 'p', environment: null }],
  meta: { revision: 3, created_by: 'u', created_at: '', updated_by: 'u', updated_at: '' },
}

const PRODUCTS = [
  { product_id: 'kps', display_name: 'kube-prometheus-stack', package_type: 'helm-chart', chart_name: 'kube-prometheus-stack' },
  { product_id: 'grafana', display_name: 'Grafana', package_type: 'software' },
  { product_id: 'prometheus-image', display_name: 'prometheus', package_type: 'image', builds: [{ tag: 'v3.17.0' }, { tag: 'v3.18.0' }] },
  { product_id: 'nginx-image', display_name: 'nginx', package_type: 'image', builds: [{ tag: '1.27.5' }] },
  { product_id: 'empty-image', display_name: 'empty', package_type: 'image', builds: [] },
]

const LABELS_HELM = {
  ...LABELS,
  VersionProvenance: { 'chart-default': 'Chart default', 'helm-values': 'Imported values', manual: 'Manual' },
}

test('a chart build is picked from the catalog in the editor and in Add component', async () => {
  const added = structuredClone(SERVICE) as typeof SERVICE
  added.component_profiles[0].installations.push(install({ installation_id: 'nginx-image', product_id: 'nginx-image', recorded_version: '1.27.5', provenance: 'manual' }))
  const api = mockApi({
    'GET /labels': () => LABELS_HELM,
    'GET /services/mon': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /helm/add-component': () => ({ draft: added, review_paths: [], skipped: [] }),
  })
  renderApp('/edit/service/mon?tab=software')
  const chart = await screen.findByLabelText('Chart mon')
  const components = within(chart).getByLabelText('Chart components')
  expect(await within(components).findByText('prometheus')).toBeInTheDocument()
  expect(within(components).getByText('build')).toBeInTheDocument()

  await userEvent.click(within(components).getByRole('button', { name: 'Change build of prometheus' }))
  const pick = within(components).getByLabelText('Build of prom')
  expect(within(pick).getAllByRole('option').map((o) => o.textContent)).toEqual(['v3.17.0', 'v3.18.0'])
  await userEvent.selectOptions(pick, 'v3.18.0')
  expect(within(components).getByLabelText('Provenance: Manual')).toBeInTheDocument()

  await userEvent.click(within(chart).getByRole('button', { name: 'Add component' }))
  const picker = within(chart).getByLabelText('Component product')
  // Images with builds the chart doesn't deploy yet; never one with no builds.
  expect(within(picker).getAllByRole('option').map((o) => o.textContent)).toEqual(['Choose a product', 'Grafana', 'nginx'])
  await userEvent.selectOptions(picker, 'nginx-image')
  const add = within(chart).getByRole('button', { name: 'Add to chart' })
  expect(add).toBeDisabled() // a build is needed
  await userEvent.selectOptions(within(chart).getByLabelText('Component build'), '1.27.5')
  await userEvent.click(add)
  await waitFor(() => expect(api.find('POST', '/helm/add-component')).toHaveLength(1))
  expect(api.find('POST', '/helm/add-component')[0].body).toMatchObject({ product_id: 'nginx-image', version: '1.27.5' })
})

const candidate = (over: Record<string, unknown>) => ({
  candidate_id: 'image:prometheus.image',
  source: 'image',
  path: 'prometheus.image',
  name: 'prometheus',
  discovered_version: 'v3.17.0',
  version: 'v3.17.0',
  provenance: 'helm-values',
  product_ids: ['prometheus-image'],
  status: 'matched',
  note: null,
  existing_installation_id: null,
  existing_version: null,
  repository: 'quay.io/prometheus/prometheus',
  build_in_catalog: true,
  ...over,
})

test('Discover proposes builds with a checkbox and badge, and lists images with no build apart', async () => {
  const empty = structuredClone(SERVICE) as typeof SERVICE
  empty.component_profiles[0].installations = []
  const api = mockApi({
    'GET /labels': () => LABELS_HELM,
    'GET /services/mon': () => empty,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /helm/kept-read': () => null,
    'POST /helm/discover': () => ({
      chart_installation_id: 'mon',
      chart_name: 'kube-prometheus-stack',
      chart_version: '96.9.5',
      app_version: null,
      archive_url: 'https://charts.test/kps.tgz',
      chart_context: '|kps|96.9.5',
      candidates: [
        candidate({}),
        candidate({
          candidate_id: 'image:sidecar',
          path: 'sidecar.image',
          name: 'nginx',
          discovered_version: '1.25.3',
          version: '1.25.3',
          provenance: 'chart-default',
          product_ids: ['nginx-image'],
          status: 'build-not-in-catalog',
          note: '1.25.3 is not a build of nginx in the catalog',
          build_in_catalog: false,
        }),
      ],
      warnings: [],
      artifacthub: null,
      artifacthub_note: null,
      suggestions: [],
    }),
    'POST /helm/adopt': () => ({ draft: empty, review_paths: [], skipped: [] }),
  })
  renderApp('/edit/service/mon?tab=software')
  const chart = await screen.findByLabelText('Chart mon')
  await userEvent.click(within(chart).getByRole('button', { name: /Discover components/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Discover' }))
  const table = await screen.findByLabelText('Discovered candidates')
  expect(within(table).getByLabelText('Provenance: Imported values')).toBeInTheDocument()
  expect(within(table).getByLabelText('Build for prometheus')).toHaveValue('v3.17.0')
  expect(within(table).queryByLabelText(/Select nginx/)).toBeNull()

  const apart = screen.getByLabelText('Images with no build in the catalog')
  expect(within(apart).getByText('nginx')).toBeInTheDocument()
  expect(within(apart).getByRole('link', { name: 'Add the build in the Catalog' })).toHaveAttribute(
    'href',
    '/catalog/nginx-image?tab=builds',
  )

  const add = screen.getByRole('button', { name: 'Add selected to draft' })
  expect(add).toBeDisabled()
  await userEvent.click(within(table).getByLabelText('Select prometheus (prometheus.image)'))
  await userEvent.click(add)
  await waitFor(() => expect(api.find('POST', '/helm/adopt')).toHaveLength(1))
  const body = api.find('POST', '/helm/adopt')[0].body as { selections: { product_id: string; version_override: string | null }[] }
  expect(body.selections.map((s) => [s.product_id, s.version_override])).toEqual([['prometheus-image', 'v3.17.0']])
})
