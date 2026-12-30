import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { EvaluatedBaseImage } from '@/api/types'
import { BaseImageName } from '@/components/report/BaseImageName'
import { TooltipProvider } from '@/components/ui/tooltip'

import { ASSESSMENT, LABELS, mockApi, renderApp } from './helpers'

// D-76 (M62): chart versions in the catalog editor; New build… and New chart version… from
// the service editor, each saved to the catalog through its own preview → save.

beforeEach(() => sessionStorage.clear())

const META = { revision: 4, created_by: 'u', created_at: '', updated_by: 'u', updated_at: '' }
const product = (p: Record<string, unknown>) => ({
  purpose: '',
  package_type: 'software',
  lifecycle_source: null,
  release_source: null,
  extended_support_purchased: false,
  old_lines_maintained: false,
  newest_line_only: false,
  newest_line_policy_url: null,
  orchestration: false,
  operating_system: false,
  manual_lifecycle: [],
  chart_repo_url: null,
  chart_name: null,
  image_repository: null,
  image_source: 'external',
  builds: [],
  chart_versions: [],
  candidate_product_ids: [],
  meta: META,
  ...p,
})
const build = (tag: string) => ({
  tag,
  contents: [],
  base_build: null,
  added_software: [],
  build_stages: [],
  build_date: null,
  digest: null,
})

const RRDP = product({
  product_id: 'rrdp',
  display_name: 'RRDP',
  package_type: 'helm-chart',
  image_source: 'custom',
  chart_name: 'rrdp',
  chart_versions: [
    {
      version: '1.0.3',
      images: [{ name: 'nginx', build: { product_id: 'nginx-official-image', tag: '1.30.8' }, subchart: null }],
      release_date: null,
    },
  ],
})
const KPS = product({
  product_id: 'kps',
  display_name: 'kube-prometheus-stack',
  package_type: 'helm-chart',
  chart_repo_url: 'https://charts.test',
  chart_name: 'kube-prometheus-stack',
  release_source: 'artifacthub:prometheus-community/kube-prometheus-stack',
})
const NGINX = product({
  product_id: 'nginx-official-image',
  display_name: 'Nginx Official',
  package_type: 'image',
  image_repository: 'docker.io/library/nginx',
  builds: [build('1.30.8')],
})
const PROM = product({
  product_id: 'prometheus-image',
  display_name: 'prometheus',
  package_type: 'image',
  image_repository: 'quay.io/prometheus/prometheus',
  builds: [build('v3.18.0')],
})
const GRAFANA = product({
  product_id: 'grafana-image',
  display_name: 'Grafana',
  package_type: 'image',
  image_repository: 'docker.io/grafana/grafana',
})
const PRODUCTS = [RRDP, KPS, NGINX, PROM, GRAFANA]
const LABELS_HELM = { ...LABELS, VersionProvenance: { 'chart-default': 'Chart default', manual: 'Manual' } }
const PREVIEW = (target_id: string) => ({
  target_type: 'software_product',
  target_id,
  operation: 'upsert',
  base_revision: 4,
  diffs: [{ path: 'x', change_type: 'modified', old_value: 1, new_value: 2 }],
  impacts: [],
})

test("a chart's Details says where it comes from, and its Versions tab edits each version's images", async () => {
  const api = mockApi({
    'GET /labels': () => LABELS_HELM,
    'GET /products': () => PRODUCTS,
    'POST /changes/preview': () => PREVIEW('rrdp'),
    'POST /changes/save': () => ({ target_type: 'software_product', target_id: 'rrdp', revision: 5, impacts: [] }),
  })
  renderApp('/catalog/rrdp')
  const source = await screen.findByRole('group', { name: 'Source' })
  expect(within(source).getByRole('radio', { name: 'Custom' })).toBeChecked()
  expect(within(source).getByText(/Built by your team/)).toBeInTheDocument()

  await userEvent.click(screen.getByRole('tab', { name: /Versions/ }))
  const v103 = await screen.findByRole('group', { name: 'Version RRDP 1.0.3' })
  const images = within(v103).getByLabelText('Images of RRDP 1.0.3')
  const pickImage = within(images).getByLabelText('Image of nginx')
  // An image with no build yet is listed as such; picking it opens New build….
  expect(within(pickImage).getByRole('option', { name: 'Grafana (no builds yet)' })).toBeInTheDocument()
  expect(within(images).getByLabelText('Build of nginx')).toHaveValue('1.30.8')
  // A custom chart has no "Suggested from the chart".
  expect(within(v103).queryByText('Suggested from the chart')).toBeNull()

  await userEvent.click(screen.getByRole('button', { name: 'Add version' }))
  const blank = screen.getByRole('group', { name: 'Version RRDP' })
  await userEvent.type(within(blank).getByLabelText('Version'), '1.0.4')
  await userEvent.click(within(screen.getByRole('group', { name: 'Version RRDP 1.0.4' })).getByRole('button', { name: 'Add image' }))
  await userEvent.type(screen.getByLabelText('Name of image this image'), 'nginx')

  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  const payload = (api.find('POST', '/changes/save')[0].body as { payload: { chart_versions: unknown[] } }).payload
  expect(payload.chart_versions).toEqual([
    RRDP.chart_versions[0],
    {
      version: '1.0.4',
      release_date: null,
      images: [{ name: 'nginx', build: { product_id: 'nginx-official-image', tag: '1.30.8' }, subchart: null }],
    },
  ])
})

const SUGGESTED = {
  version: '96.10.0',
  read: { origin: 'download', source: 'https://charts.test/kps-96.10.0.tgz', read_at: '2026-12-30T10:00:00Z', digest: 'x', kept: false, note: null },
  read_note: null,
  artifacthub_url: 'https://artifacthub.io/packages/helm/prometheus-community/kube-prometheus-stack',
  artifacthub_note: null,
  suggestions: [
    {
      suggestion_id: 'chart:image',
      name: 'prometheus',
      source: 'chart',
      path: 'prometheus.image',
      repository: 'quay.io/prometheus/prometheus',
      tag: 'v3.18.0',
      subchart: null,
      provenance: 'chart-default',
      product_id: 'prometheus-image',
      status: 'ready',
      selected: true,
      note: null,
    },
    {
      suggestion_id: 'chart:charts/grafana:image',
      name: 'grafana',
      source: 'chart',
      path: 'charts/grafana:image',
      repository: 'docker.io/grafana/grafana',
      tag: '13.4.1',
      subchart: 'grafana',
      provenance: 'chart-default',
      product_id: 'grafana-image',
      status: 'build-not-in-catalog',
      selected: false,
      note: null,
    },
    {
      suggestion_id: 'artifacthub:ghcr.io/acme/sidecar',
      name: 'sidecar',
      source: 'artifacthub',
      path: null,
      repository: 'ghcr.io/acme/sidecar',
      tag: '2',
      subchart: null,
      provenance: 'chart-default',
      product_id: null,
      status: 'no-image',
      selected: false,
      note: null,
    },
  ],
}

test("an external chart version's images are suggested from the chart, ticked, with a provenance badge", async () => {
  const api = mockApi({
    'GET /labels': () => LABELS_HELM,
    'GET /products': () => PRODUCTS,
    'POST /helm/version-images': () => SUGGESTED,
  })
  renderApp('/catalog/kps?tab=versions')
  await userEvent.click(await screen.findByRole('button', { name: 'Add version' }))
  await userEvent.type(screen.getByLabelText('Version'), '96.10.0')
  const box = screen.getByRole('group', { name: 'Suggested from the chart 96.10.0' })
  await userEvent.click(within(box).getByRole('button', { name: /Read the chart/ }))
  const table = await within(box).findByLabelText('Suggested images for 96.10.0')
  expect(api.find('POST', '/helm/version-images')[0].body).toMatchObject({ version: '96.10.0', product: { product_id: 'kps' } })
  expect(within(table).getByLabelText('Add prometheus v3.18.0')).toBeChecked()
  expect(within(table).getByLabelText('Provenance: Chart default')).toBeInTheDocument()
  // A missing build is listed apart with New build…; an unknown image links to add it.
  const apart = within(box).getByRole('group', { name: 'Images with no such build in the catalog' })
  expect(within(apart).getByText('13.4.1 is not a build of Grafana')).toBeInTheDocument()
  expect(within(apart).getByRole('button', { name: 'New build…' })).toBeInTheDocument()
  expect(within(box).getByRole('link', { name: /Add its image in the Catalog/ })).toHaveAttribute(
    'href',
    `/catalog/new?type=image&image=${encodeURIComponent('ghcr.io/acme/sidecar')}`,
  )
  await userEvent.click(within(box).getByRole('button', { name: 'Add ticked' }))
  const images = screen.getByLabelText('Images of kube-prometheus-stack 96.10.0')
  expect(within(images).getByLabelText('Name of image prometheus')).toHaveValue('prometheus')
  expect(within(images).getByLabelText('Build of prometheus')).toHaveValue('v3.18.0')
})

const SERVICE = {
  service_id: 'rrdp-svc',
  display_name: 'RRDP',
  team_id: 'unassigned',
  jira_component: null,
  assessment: ASSESSMENT,
  component_profiles: [
    {
      profile_id: 'p',
      display_name: 'P',
      installations: [],
      containers: [],
      chart_installations: [
        {
          chart_installation_id: 'rrdp',
          product_id: 'rrdp',
          chart_version: '1.0.3',
          release_name: 'rrdp',
          namespace: 'rrdp',
          repo_url_override: null,
          image_builds: {},
        },
      ],
    },
  ],
  instances: [{ instance_id: 'k8s', display_name: 'K8s', hosting_platform_id: 'k8s', component_profile_id: 'p', environment: null }],
  meta: { ...META, revision: 3 },
}

const serviceApi = (save: (c: { body?: unknown }) => unknown) =>
  mockApi({
    'GET /labels': () => LABELS_HELM,
    'GET /services/rrdp-svc': () => SERVICE,
    'GET /products': () => PRODUCTS,
    'GET /platforms': () => [{ platform_id: 'k8s', display_name: 'K8s' }],
    'GET /images/builds': () => [],
    'POST /changes/preview': () => PREVIEW('rrdp'),
    'POST /changes/save': save,
  })

test('New chart version… saves the version to the catalog, then the service picks it unsaved', async () => {
  const api = serviceApi(() => ({ target_type: 'software_product', target_id: 'rrdp', revision: 5, impacts: [] }))
  renderApp('/edit/service/rrdp-svc?tab=software')
  const chart = await screen.findByLabelText('Chart rrdp')
  const pick = within(chart).getByLabelText('Chart version')
  await waitFor(() =>
    expect(within(pick).getAllByRole('option').map((o) => o.textContent)).toEqual(['1.0.3', 'New chart version…']),
  )
  await userEvent.selectOptions(pick, 'New chart version…')
  const dialog = await screen.findByRole('dialog', { name: 'New version of RRDP' })
  await userEvent.type(within(dialog).getByLabelText('Version'), '1.0.4')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Add image' }))
  await userEvent.type(within(dialog).getByLabelText('Name of image this image'), 'nginx')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Save to the catalog' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  const saved = api.find('POST', '/changes/save')[0].body as {
    target_type: string
    target_id: string
    base_revision: number
    payload: { chart_versions: { version: string }[] }
  }
  expect([saved.target_type, saved.target_id, saved.base_revision]).toEqual(['software_product', 'rrdp', 4])
  expect(saved.payload.chart_versions.map((v) => v.version)).toEqual(['1.0.3', '1.0.4'])
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  // Picked in the service draft, which stays unsaved.
  expect(within(chart).getByLabelText('Chart version')).toHaveValue('1.0.4')
  expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
})

test('New build… on a chart image saves the build, then sets the override; a stale image says to reload', async () => {
  let n = 0
  const api = serviceApi(() =>
    n++ === 0
      ? { status: 409, body: { detail: 'Stale revision' } }
      : { target_type: 'software_product', target_id: 'nginx-official-image', revision: 5, impacts: [] },
  )
  renderApp('/edit/service/rrdp-svc?tab=software')
  const chart = await screen.findByLabelText('Chart rrdp')
  const buildPick = await within(chart).findByLabelText('Build of nginx')
  await userEvent.selectOptions(buildPick, 'New build…')
  const dialog = await screen.findByRole('dialog', { name: 'New build of Nginx Official' })
  await userEvent.type(within(dialog).getByLabelText('Tag'), '1.30.9')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Save to the catalog' }))
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('This record changed. Reload it.')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Reload' }))
  await userEvent.click(within(dialog).getByRole('button', { name: 'Save to the catalog' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(2))
  const saved = api.find('POST', '/changes/save')[1].body as { target_id: string; payload: { builds: { tag: string }[] } }
  expect(saved.target_id).toBe('nginx-official-image')
  expect(saved.payload.builds.map((b) => b.tag)).toEqual(['1.30.8', '1.30.9'])
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  // The products mock still lacks 1.30.9, so the override shows as not in the catalog yet.
  expect(within(chart).getByLabelText('Build of nginx')).toHaveValue('1.30.9')
})

test("the report names a chart's image as in its version and marks the service's own build", () => {
  const image = {
    installation_id: 'chart:rrdp:nginx',
    reference: 'nginx:1.30.9',
    full_reference: 'docker.io/library/nginx:1.30.9',
    tag: '1.30.9',
    container: null,
    chart_image: 'web',
    chart_override: true,
  } as unknown as EvaluatedBaseImage
  render(
    <TooltipProvider>
      <BaseImageName image={image} />
    </TooltipProvider>,
  )
  expect(screen.getByText('web')).toBeInTheDocument()
  expect(screen.getByText('nginx')).toBeInTheDocument()
  expect(screen.getByText('own build')).toBeInTheDocument()
  expect(screen.getByText('image')).toBeInTheDocument()
})

test("a chart image named as its image shows the name once, with its kind", () => {
  const image = {
    installation_id: 'chart:rrdp:nginx',
    reference: 'nginx:1.30.9',
    full_reference: 'docker.io/library/nginx:1.30.9',
    tag: '1.30.9',
    container: null,
    chart_image: 'nginx',
    chart_override: false,
  } as unknown as EvaluatedBaseImage
  render(
    <TooltipProvider>
      <BaseImageName image={image} />
    </TooltipProvider>,
  )
  expect(screen.getAllByText('nginx')).toHaveLength(1)
  expect(screen.getByText('image')).toBeInTheDocument()
})
