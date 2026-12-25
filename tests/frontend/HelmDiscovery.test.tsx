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
    },
  ],
  instances: [
    {
      instance_id: 'sea',
      display_name: 'SEA',
      hosting_platform_id: 'k8s',
      component_profile_id: 'p',
      environments: [],
      chart_installations: [
        { chart_installation_id: 'irrd-release', product_id: 'irrd-chart', chart_version: '2.1.0', release_name: 'irrd', namespace: 'irrd', repo_url_override: null },
      ],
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
  }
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
