import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, inst, META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

// D-65: image platforms, base images and their contents.

beforeEach(() => sessionStorage.clear())

const META_REV = { revision: 2, created_by: 'u', created_at: '', updated_by: 'u', updated_at: '' }
const blank = { provenance: 'manual', evidence_validity: 'unverified', owner_chart_installation_id: null, recorded_lifecycle_phase: null, runtime_dependencies: [], assessment: ASSESSMENT }

const IMAGE = {
  platform_id: 'ops-age-image',
  display_name: 'ops-age',
  category: 'image',
  platform_model: 'layered',
  team_id: 'unassigned',
  jira_component: null,
  assessment: ASSESSMENT,
  meta: META_REV,
  installations: [
    { ...blank, installation_id: 'golang-image', product_id: 'golang-image', recorded_version: null, is_os_layer: false, base_image: { tag: '1.23-alpine3.20', registry: null, digest: null, role: 'build', stage_name: 'builder' } },
    { ...blank, installation_id: 'go', product_id: 'go', recorded_version: '1.23.4', is_os_layer: false, owner_image_installation_id: 'golang-image' },
    { ...blank, installation_id: 'alpine-image', product_id: 'alpine-image', recorded_version: null, is_os_layer: false, base_image: { tag: '3.20', registry: null, digest: null, role: 'final', stage_name: null } },
    { ...blank, installation_id: 'alpine', product_id: 'alpine', recorded_version: '3.20.3', is_os_layer: true, owner_image_installation_id: 'alpine-image' },
    { ...blank, installation_id: 'age', product_id: 'age', recorded_version: '1.2.1', is_os_layer: false },
  ],
}

const product = (product_id: string, display_name: string, package_type = 'software', image_repository: string | null = null) => ({
  product_id,
  display_name,
  package_type,
  image_repository,
})
const PRODUCTS = [
  product('golang-image', 'golang', 'image', 'docker.io/library/golang'),
  product('alpine-image', 'alpine', 'image', 'docker.io/library/alpine'),
  product('go', 'Go'),
  product('alpine', 'Alpine Linux'),
  product('age', 'age'),
]

test('the image editor shows Base images with their contents and Tools, and a 409 says reload', async () => {
  mockApi({
    'GET /platforms/ops-age-image': () => IMAGE,
    'GET /products': () => PRODUCTS,
    'POST /changes/preview': () => ({ target_type: 'platform', target_id: 'ops-age-image', operation: 'upsert', base_revision: 2, diffs: [{ path: 'installations[golang-image].base_image.tag', change_type: 'modified', old_value: '1.23-alpine3.20', new_value: '1.23-alpine3.21' }], impacts: [] }),
    'POST /changes/save': () => ({ status: 409, body: { detail: { message: 'This record changed. Reload it.', current_revision: 3 } } }),
  })
  renderApp('/edit/platform/ops-age-image?tab=software')
  const bases = await screen.findByRole('region', { name: 'Base images' })
  expect(screen.queryByRole('region', { name: 'Operating system' })).toBeNull()
  const build = await within(bases).findByRole('group', { name: 'Base image golang:1.23-alpine3.20' })
  expect(within(build).getByLabelText('Role')).toHaveValue('build')
  expect(within(build).getByLabelText('Stage name')).toHaveValue('builder')
  // No content marked as the distro: the hint to pin it.
  expect(within(build).getByRole('status')).toHaveTextContent('Pin the distro, such as -slim-bookworm')
  const final = within(bases).getByRole('group', { name: 'Base image alpine:3.20' })
  expect(within(final).queryByRole('status')).toBeNull()
  expect(within(final).getByLabelText('Distro')).toBeChecked()
  const tools = screen.getByRole('region', { name: 'Tools in this image' })
  expect(within(tools).getAllByLabelText('Product')).toHaveLength(1)
  expect(within(tools).getByLabelText('Version')).toHaveValue('1.2.1')

  // A container image is never offered as a tool.
  const options = within(within(tools).getByLabelText('Product')).getAllByRole('option').map((o) => o.textContent)
  expect(options).not.toContain('alpine')

  await userEvent.clear(within(build).getByLabelText('Tag'))
  await userEvent.type(within(build).getByLabelText('Tag'), '1.23-alpine3.21')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('This record changed. Reload it.')
})

test('Add content attaches the row to its base image', async () => {
  const api = mockApi({
    'GET /platforms/ops-age-image': () => IMAGE,
    'GET /products': () => PRODUCTS,
    'POST /changes/preview': () => ({ target_type: 'platform', target_id: 'ops-age-image', operation: 'upsert', base_revision: 2, diffs: [{ path: 'x', change_type: 'added', old_value: null, new_value: 1 }], impacts: [{ code: 'x', severity: 'warning', message: 'check', affected_ids: [] }] }),
  })
  renderApp('/edit/platform/ops-age-image?tab=software')
  const build = await screen.findByRole('group', { name: 'Base image golang:1.23-alpine3.20' })
  await userEvent.click(within(build).getByRole('button', { name: 'Add content' }))
  const selects = within(build).getAllByLabelText('Product')
  await userEvent.selectOptions(selects.at(-1)!, 'alpine')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  const body = api.find('POST', '/changes/preview')[0].body as { payload: { installations: { installation_id: string }[] } }
  const added = body.payload.installations.find((i) => i.installation_id === 'alpine-2')
  expect(added).toMatchObject({ product_id: 'alpine', owner_image_installation_id: 'golang-image' })
})

const evaluated = {
  platform_id: 'ops-age-image',
  display_name: 'OPS-AGE',
  category: 'image',
  platform_model: 'layered',
  expandable: true,
  team_id: 'ops',
  team_name: 'Ops',
  jira_component: null,
  assessment: ASSESSMENT,
  lifecycle_status: 'eol',
  support_ends_band: 'red',
  earliest_support_end_date: '2026-04-01',
  has_confirmed_update: false,
  update_count: 0,
  updates: [],
  unknown_evidence_count: 0,
  sort_key: [],
  installations: [
    inst({ installation_id: 'alpine', product_display_name: 'Alpine Linux', recorded_version: '3.20.3', is_os_layer: true, image_installation_id: 'alpine-image', image_role: 'final' }),
    inst({ installation_id: 'go', product_display_name: 'Go', recorded_version: '1.23.4', image_installation_id: 'golang-image', image_role: 'build' }),
    inst({ installation_id: 'age', product_display_name: 'age', recorded_version: '1.2.1' }),
  ],
  base_images: [
    { installation_id: 'alpine-image', product_id: 'alpine-image', product_display_name: 'alpine', repository: 'docker.io/library/alpine', tag: '3.20', registry: null, digest: null, role: 'final', stage_name: null, reference: 'alpine:3.20', full_reference: 'docker.io/library/alpine:3.20', content_ids: ['alpine'], distro_installation_id: 'alpine', distro_known: true, lifecycle_status: 'eol', support_ends_band: 'red', support_end_date: '2026-04-01' },
    { installation_id: 'golang-image', product_id: 'golang-image', product_display_name: 'golang', repository: 'docker.io/library/golang', tag: '1.23-alpine3.20', registry: null, digest: null, role: 'build', stage_name: 'builder', reference: 'golang:1.23-alpine3.20', full_reference: 'docker.io/library/golang:1.23-alpine3.20', content_ids: ['go'], distro_installation_id: null, distro_known: false, lifecycle_status: 'supported', support_ends_band: 'amber', support_end_date: '2026-08-01' },
  ],
}

test('Platforms: a Category filter, and an image row expands into its base images with their contents', async () => {
  const api = mockApi({
    'GET /report/overview/platforms': () => ({
      meta: META,
      summary: SUMMARY,
      status: null,
      platform_rollup: ROLLUP,
      installation_rollup: ROLLUP,
      focus_count: 0,
      page: { page: 1, page_size: 50, total: 1 },
      rows: [evaluated],
    }),
  })
  renderApp('/platforms')
  const table = await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Container image' }))
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('category')).toBe('image')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Category: Container image')

  await userEvent.click(within(table).getByRole('button', { name: /expand ops-age/i }))
  const rows = within(table).getAllByRole('row').slice(2).map((r) => r.textContent)
  // The image's name in the name column, its tag in Version.
  const ref = within(within(table).getAllByRole('row').slice(2)[0]).getAllByRole('cell').map((c) => c.textContent)
  expect(ref[1]).toBe('alpine')
  expect(ref.slice(2)).toContain('3.20')
  expect(rows[1]).toContain('Alpine Linux')
  expect(rows[1]).toContain('distro')
  expect(rows[2]).toMatch(/golang.*build stage.*builder.*1\.23-alpine3\.20/)
  expect(rows[3]).toContain('Go')
  expect(rows[4]).toContain('age')
})

test('Missing data lists base images with no known distro, each linking to the Software tab', async () => {
  const empty = { count: 0, total: 0, records: [] }
  mockApi({
    'GET /report/missing-data': () => ({
      meta: META,
      q: null,
      support_dates: { ...empty, installation_count: 0, installation_total: 0, versions: [] },
      criticality: empty,
      other_dimensions: empty,
      jira_component: empty,
      customer_facing: empty,
      base_image_distro: {
        count: 1,
        total: 1,
        records: [{ kind: 'platform', record_id: 'ops-age-image', display_name: 'ops-age', team_name: 'Ops', instance_names: [], installation_id: 'golang-image', reference: 'golang:1.23-alpine3.20', role: 'build', stage_name: 'builder' }],
      },
    }),
  })
  renderApp('/missing-data')
  const panel = await screen.findByRole('region', { name: /^Base image distro unknown/ })
  expect(within(panel).getByRole('heading')).toHaveTextContent(/Base image distro unknown\s*1/)
  expect(panel).toHaveTextContent('golang:1.23-alpine3.20')
  expect(within(panel).getByRole('link', { name: 'Record the distro of golang:1.23-alpine3.20 on ops-age' })).toHaveAttribute(
    'href',
    '/edit/platform/ops-age-image?tab=software',
  )
})

test('Software lists a base image with the images that use it, a build stage tagged (D-66 note)', async () => {
  const use = (owner: string, tag: string, role: 'final' | 'build') => ({
    owner_type: 'platform',
    owner_id: owner,
    owner_display_name: owner,
    service_id: null,
    service_display_name: null,
    team_id: 'ops',
    installation: inst({ installation_id: 'golang-image', kind: 'base_image', product_id: 'golang-image', product_display_name: 'golang', recorded_version: tag, image_installation_id: 'golang-image', image_role: role, support_ends_band: 'red', support_end_date: '2025-08-12', lifecycle_status: 'eol', currency_band: 'gray', lifecycle_note: 'From the products inside it: the earliest support end among them' }),
  })
  const row = {
    product_id: 'golang-image',
    display_name: 'golang',
    package_type: 'image',
    has_source: false,
    chart_deprecated: false,
    chart_page_url: null,
    newest_line_policy_url: null,
    installation_count: 1,
    most_at_risk: use('ops-age-image', '1.23-alpine3.20', 'build').installation,
    installations: [use('ops-age-image', '1.23-alpine3.20', 'build')],
  }
  mockApi({
    'GET /report/overview/software': () => ({
      meta: META,
      summary: SUMMARY,
      status: null,
      upgrades: false,
      installation_rollup: ROLLUP,
      focus_count: 0,
      page: { page: 1, page_size: 50, total: 1 },
      rows: [row],
    }),
  })
  renderApp('/software')
  const table = await screen.findByRole('table')
  const [, first] = within(table).getAllByRole('row')
  expect(first).toHaveTextContent('container image')
  expect(first).toHaveTextContent('1.23-alpine3.20')
  // A container image has no sources of its own: Edit, never "Add a source".
  expect(within(first).getByRole('link', { name: 'Edit golang' })).toHaveAttribute('href', '/catalog/golang-image')
  await userEvent.click(within(first).getByRole('button', { name: /expand golang/i }))
  const usage = within(table).getAllByRole('row')[2]
  expect(usage).toHaveTextContent('ops-age-image')
  expect(usage).toHaveTextContent('build stage')
})

test('Software marks an operating system product (D-67)', async () => {
  const i = inst({ installation_id: 'os', product_id: 'centos', product_display_name: 'CentOS', recorded_version: '7' })
  mockApi({
    'GET /report/overview/software': () => ({
      meta: META,
      summary: SUMMARY,
      status: null,
      upgrades: false,
      installation_rollup: ROLLUP,
      focus_count: 0,
      page: { page: 1, page_size: 50, total: 1 },
      rows: [
        { product_id: 'centos', display_name: 'CentOS', package_type: 'software', has_source: true, chart_deprecated: false, chart_page_url: null, operating_system: true, installation_count: 1, most_at_risk: i, installations: [] },
      ],
    }),
  })
  renderApp('/software')
  const table = await screen.findByRole('table')
  expect(within(table).getAllByRole('row')[1]).toHaveTextContent('operating system')
})
