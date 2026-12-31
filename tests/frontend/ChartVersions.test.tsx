import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { EvaluatedBaseImage, EvaluatedInstallation } from '@/api/types'
import { withBaseImages } from '@/lib/installations'

import { ASSESSMENT, inst, LABELS, mockApi, renderApp } from './helpers'

// D-76 (M61): a chart's images come from its catalog version; the editor overrides builds;
// Discover records a version's images in the catalog first (D-73's report placement kept).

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
      installations: [],
      chart_installations: [
        {
          chart_installation_id: 'mon',
          product_id: 'kps',
          chart_version: '96.9.5',
          release_name: 'mon',
          namespace: 'mon',
          repo_url_override: null,
          image_builds: {},
        },
      ],
    },
  ],
  instances: [{ instance_id: 'ocp', display_name: 'OCP', hosting_platform_id: 'k8s', component_profile_id: 'p', environment: null }],
  meta: { revision: 3, created_by: 'u', created_at: '', updated_by: 'u', updated_at: '' },
}

const KPS = {
  product_id: 'kps',
  display_name: 'kube-prometheus-stack',
  package_type: 'helm-chart',
  chart_name: 'kube-prometheus-stack',
  chart_versions: [
    {
      version: '96.9.5',
      images: [{ name: 'prometheus', build: { product_id: 'prometheus-image', tag: 'v3.17.0' }, subchart: null }],
      release_date: null,
    },
  ],
  meta: { revision: 4 },
}
const PRODUCTS = [
  KPS,
  { product_id: 'grafana', display_name: 'Grafana', package_type: 'software' },
  { product_id: 'prometheus-image', display_name: 'prometheus', package_type: 'image', builds: [{ tag: 'v3.17.0' }, { tag: 'v3.18.0' }] },
  { product_id: 'nginx-image', display_name: 'nginx', package_type: 'image', builds: [{ tag: '1.27.5' }] },
]

const LABELS_HELM = {
  ...LABELS,
  VersionProvenance: { 'chart-default': 'Chart default', 'helm-values': 'Imported values', manual: 'Manual' },
}

const PREVIEW = { target_type: 'service', target_id: 'mon', operation: 'upsert', base_revision: 3, diffs: [{ path: 'x', change_type: 'modified', old_value: 1, new_value: 2 }], impacts: [] }

test("the chart's images come from its catalog version, each with a Build select for the service's own build", async () => {
  const api = mockApi({
    'GET /labels': () => LABELS_HELM,
    'GET /services/mon': () => SERVICE,
    'GET /products': () => PRODUCTS,
    // D-86: a chart image's Build select lists the catalog's builds (a copy by its digest).
    'GET /images/builds': () =>
      ['v3.17.0', 'v3.18.0'].map((tag) => ({
        product_id: 'prometheus-image', image_name: 'prometheus', source: 'external', tag, digest: null,
        label: tag, reference: `prometheus:${tag}`, build_date: null, contents: [], chain_problem: null,
      })),
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /changes/preview': () => PREVIEW,
    'POST /changes/save': () => ({ target_type: 'service', target_id: 'mon', revision: 4, impacts: [] }),
  })
  renderApp('/edit/service/mon?tab=software')
  const chart = await screen.findByLabelText('Chart mon')
  const images = await within(chart).findByLabelText('Chart images')
  expect(within(images).getAllByText('prometheus')).toHaveLength(2) // its name in the chart, and the image
  expect(within(images).getByLabelText('Provenance: Chart default')).toBeInTheDocument()
  // Add component is gone (D-76): a chart's images are its catalog version's.
  expect(within(chart).queryByRole('button', { name: 'Add component' })).toBeNull()
  const pick = within(images).getByLabelText('Build of prometheus')
  expect(within(pick).getAllByRole('option').map((o) => o.textContent)).toEqual(['Default (v3.17.0)', 'v3.18.0', 'New build…'])
  await userEvent.selectOptions(pick, 'v3.18.0')
  expect(within(images).getByLabelText('Provenance: Manual')).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/changes/preview')).toHaveLength(1))
  const payload = (api.find('POST', '/changes/preview')[0].body as { payload: typeof SERVICE }).payload
  expect(payload.component_profiles[0].chart_installations[0].image_builds).toEqual({
    prometheus: { tag: 'v3.18.0', provenance: 'manual' },
  })
})

test('a version the catalog lacks says so; the select offers the catalog versions', async () => {
  const other = structuredClone(SERVICE)
  other.component_profiles[0].chart_installations[0].chart_version = '97.0.0'
  mockApi({
    'GET /labels': () => LABELS_HELM,
    'GET /services/mon': () => other,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
  })
  renderApp('/edit/service/mon?tab=software')
  const chart = await screen.findByLabelText('Chart mon')
  expect(
    await within(chart).findByText(/kube-prometheus-stack 97.0.0 is not a version in the catalog yet/),
  ).toBeInTheDocument()
  // D-76 (M62): the Version select lists the catalog's versions, then New chart version….
  const pick = within(chart).getByLabelText('Chart version')
  expect(within(pick).getAllByRole('option').map((o) => o.textContent)).toEqual([
    '97.0.0 (not in the catalog)',
    '96.9.5',
    'New chart version…',
  ])
})

const candidate = (over: Record<string, unknown>) => ({
  candidate_id: 'image:prometheus.image',
  source: 'image',
  path: 'prometheus.image',
  name: 'prometheus',
  discovered_version: 'v3.18.0',
  version: 'v3.18.0',
  provenance: 'chart-default',
  product_ids: ['prometheus-image'],
  status: 'matched',
  note: null,
  existing_version: 'v3.17.0',
  repository: 'quay.io/prometheus/prometheus',
  build_in_catalog: true,
  ...over,
})

const DISCOVERY = {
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
      product_ids: ['nginx-image'],
      status: 'build-not-in-catalog',
      note: '1.25.3 is not a build of nginx in the catalog',
      build_in_catalog: false,
    }),
    candidate({
      candidate_id: 'image:grafana',
      path: 'charts/grafana:image',
      name: 'grafana',
      discovered_version: '13.4.1',
      version: '13.4.1',
      product_ids: ['grafana'],
      status: 'not-image',
      note: 'Matches software, not a container image',
      repository: 'docker.io/grafana/grafana',
      build_in_catalog: null,
    }),
  ],
  warnings: [],
  artifacthub: null,
  artifacthub_note: null,
  suggestions: [],
}

const discoverApi = (save: () => unknown) =>
  mockApi({
    'GET /labels': () => LABELS_HELM,
    'GET /services/mon': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'POST /helm/kept-read': () => null,
    'POST /helm/discover': () => DISCOVERY,
    'POST /helm/adopt': () => ({
      draft: SERVICE,
      review_paths: [],
      skipped: [],
      product: { ...KPS, meta: undefined },
      product_base_revision: 4,
      product_review_paths: ['chart_versions[96.9.5].images[prometheus].build'],
    }),
    'POST /changes/save': save,
  })

test("Discover ticks builds only, lists software and missing builds apart, and saves the chart's version first", async () => {
  const api = discoverApi(() => ({ target_type: 'software_product', target_id: 'kps', revision: 5, impacts: [] }))
  renderApp('/edit/service/mon?tab=software')
  const chart = await screen.findByLabelText('Chart mon')
  await userEvent.click(within(chart).getByRole('button', { name: /Discover components/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Discover' }))
  const table = await screen.findByLabelText('Discovered candidates')
  expect(within(table).getByLabelText('Provenance: Chart default')).toBeInTheDocument()
  expect(within(table).getByLabelText('Build for prometheus')).toHaveValue('v3.18.0')
  expect(within(table).queryByLabelText(/Select nginx/)).toBeNull()
  expect(within(table).queryByLabelText(/Select grafana/)).toBeNull()

  const apart = screen.getByLabelText('Images with no build in the catalog')
  expect(within(apart).getByRole('link', { name: 'Add the build in the Catalog' })).toHaveAttribute(
    'href',
    '/catalog/nginx-image?tab=builds',
  )
  const software = screen.getByLabelText('Software, not container images')
  expect(within(software).getByRole('link', { name: 'Add its image in the Catalog' })).toHaveAttribute(
    'href',
    `/catalog/new?type=image&image=${encodeURIComponent('docker.io/grafana/grafana')}`,
  )

  const add = screen.getByRole('button', { name: 'Add selected' })
  expect(add).toBeDisabled()
  await userEvent.click(within(table).getByLabelText('Select prometheus (prometheus.image)'))
  await userEvent.click(add)
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  const body = api.find('POST', '/helm/adopt')[0].body as { selections: { product_id: string; version_override: string | null }[] }
  expect(body.selections.map((s) => [s.product_id, s.version_override])).toEqual([['prometheus-image', 'v3.18.0']])
  const saved = api.find('POST', '/changes/save')[0].body as { target_type: string; target_id: string; base_revision: number }
  expect([saved.target_type, saved.target_id, saved.base_revision]).toEqual(['software_product', 'kps', 4])
  await waitFor(() => expect(screen.queryByLabelText('Discovered candidates')).not.toBeInTheDocument())
})

test("a stale chart product says to reload and keeps the dialog open", async () => {
  discoverApi(() => ({ status: 409, body: { detail: 'Stale revision' } }))
  renderApp('/edit/service/mon?tab=software')
  const chart = await screen.findByLabelText('Chart mon')
  await userEvent.click(within(chart).getByRole('button', { name: /Discover components/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Discover' }))
  const table = await screen.findByLabelText('Discovered candidates')
  await userEvent.click(within(table).getByLabelText('Select prometheus (prometheus.image)'))
  await userEvent.click(screen.getByRole('button', { name: 'Add selected' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('This record changed. Reload it.')
})
