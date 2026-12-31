import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { currentLocation, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const PREVIEW = {
  target_type: 'software_product',
  target_id: 'longhorn',
  operation: 'upsert',
  base_revision: 0,
  diffs: [{ path: 'display_name', change_type: 'added', old_value: null, new_value: 'Longhorn' }],
  impacts: [],
}
const SAVED = { target_type: 'software_product', target_id: 'longhorn', revision: 1, impacts: [] }

const PRODUCT = {
  product_id: 'rhel',
  display_name: 'RHEL',
  purpose: 'OS',
  package_type: 'software',
  lifecycle_source: 'endoflife:rhel',
  release_source: null,
  extended_support_purchased: false,
  old_lines_maintained: false,
  newest_line_only: false,
  newest_line_policy_url: null,
  orchestration: false,
  manual_lifecycle: [
    { version_line: '7', phase: null, maintenance_from: null, support_end_date: '2028-06-30', source_url: null, note: null },
  ],
  chart_repo_url: null,
  chart_name: null,
  candidate_product_ids: [],
  meta: { revision: 2, created_by: 'u', created_at: null, updated_by: 'u', updated_at: null },
}
const BLANK_DRAFT = {
  product_id: '',
  display_name: '',
  purpose: '',
  package_type: 'software',
  lifecycle_source: null,
  release_source: null,
  extended_support_purchased: false,
  old_lines_maintained: false,
  newest_line_only: false,
  newest_line_policy_url: null,
  orchestration: false,
  manual_lifecycle: [],
  chart_repo_url: null,
  chart_name: null,
  candidate_product_ids: [],
}

const ENTRY = {
  product_id: 'rhel',
  display_name: 'RHEL',
  package_type: 'software',
  lifecycle_source: 'endoflife.date (rhel)',
  release_source: null,
  usage_count: 3,
  refresh: 'failed',
  refresh_message: 'endoflife.date rhel: HTTP 500',
  chart_deprecated: false,
  chart_page_url: null,
}

const IMAGE_ENTRY = {
  ...ENTRY,
  product_id: 'bind9-image',
  display_name: 'bind9',
  package_type: 'image',
  lifecycle_source: null,
  usage_count: 2,
  refresh: 'from_contents',
  refresh_message: null,
  image_source: 'external',
  image_repository: 'docker.io/internetsystemsconsortium/bind9',
  build_count: 2,
}
const CHART_ENTRY = {
  ...ENTRY,
  product_id: 'rrdp-chart',
  display_name: 'RRDP',
  package_type: 'helm-chart',
  lifecycle_source: null,
  refresh: 'no_sources',
  refresh_message: null,
  usage_count: 1,
  chart_source: 'custom',
  chart_reference: null,
  version_count: 3,
}

test('D-87: sections by kind, each with its count and own columns; the Kind chips pick one', async () => {
  mockApi({ 'GET /catalog/summary': () => [IMAGE_ENTRY, CHART_ENTRY, ENTRY] })
  renderApp('/catalog')
  const table = await screen.findByRole('table', { name: 'Products' })
  await within(table).findByRole('link', { name: 'bind9' })
  const headings = within(table).getAllByRole('columnheader').filter((h) => h.getAttribute('scope') === 'colgroup')
  expect(headings.map((h) => h.textContent)).toEqual(['Software1', 'Helm charts1', 'Container images1'])
  const images = within(table).getByRole('rowgroup', { name: 'Container images' })
  const heads = within(images)
    .getAllByRole('columnheader')
    .filter((h) => h.getAttribute('scope') !== 'colgroup')
    .map((h) => h.textContent)
  expect(heads).toEqual(['', 'Name', 'Comes from', 'Repository', 'Builds', 'Used', 'Last refresh', 'Actions'])
  const row = within(images).getByRole('link', { name: 'bind9' }).closest('tr')!
  expect(row).toHaveTextContent('External')
  expect(within(row).getByLabelText('docker.io/internetsystemsconsortium/bind9')).toBeInTheDocument()
  expect(row).not.toHaveTextContent('Its contents')
  expect(within(row).queryByRole('link', { name: 'Find sources' })).toBeNull()
  const charts = within(table).getByRole('rowgroup', { name: 'Helm charts' })
  const chartRow = within(charts).getByRole('link', { name: 'RRDP' }).closest('tr')!
  expect(chartRow).toHaveTextContent(/Custom.*Not recorded.*3/)
  const software = within(table).getByRole('rowgroup', { name: 'Software' })
  // The first section's heading and header row are the thead.
  expect(within(table.querySelector('thead')!).getByRole('columnheader', { name: 'Support dates from' })).toBeInTheDocument()
  expect(within(table).queryByRole('columnheader', { name: 'Type' })).toBeNull()
  // Shared columns line up: each section's middle takes the same four grid columns.
  for (const r of [row, chartRow, within(software).getByRole('link', { name: 'RHEL' }).closest('tr')!]) {
    const cells = [...r.querySelectorAll('td')]
    expect(cells.slice(2, -3).reduce((n, c) => n + c.colSpan, 0)).toBe(4)
  }
  await userEvent.click(screen.getByRole('button', { name: /^Container image/ }))
  expect(within(table).queryByRole('rowgroup', { name: 'Software' })).toBeNull()
  expect(within(table).queryByRole('rowgroup', { name: 'Helm charts' })).toBeNull()
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Type: Container image')
})

test('D-87: search finds an image by repository; selection spans sections; hiding a column widens its neighbour', async () => {
  mockApi({ 'GET /catalog/summary': () => [IMAGE_ENTRY, CHART_ENTRY, ENTRY] })
  renderApp('/catalog')
  const table = await screen.findByRole('table', { name: 'Products' })
  await userEvent.click(await within(table).findByLabelText('Select all shown Software'))
  await userEvent.click(within(table).getByLabelText('Select bind9'))
  expect(screen.getByText('selected').parentElement).toHaveTextContent('2 selected')
  await userEvent.click(screen.getByRole('button', { name: /^Table settings/ }))
  await userEvent.click(await screen.findByRole('menuitemcheckbox', { name: 'Repository' }))
  await userEvent.keyboard('{Escape}')
  const images = within(table).getByRole('rowgroup', { name: 'Container images' })
  expect(within(images).queryByRole('columnheader', { name: 'Repository' })).toBeNull()
  const row = within(images).getByRole('link', { name: 'bind9' }).closest('tr')!
  expect([...row.querySelectorAll('td')].slice(2, -3).map((c) => c.colSpan)).toEqual([1, 3])
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search catalog' }), 'internetsystems')
  await waitFor(() => expect(within(table).queryByRole('link', { name: 'RHEL' })).toBeNull())
  expect(within(table).getByRole('link', { name: 'bind9' })).toBeInTheDocument()
})

test('list shows sources, usage and refresh status; chips and search filter; Clear all resets', async () => {
  mockApi({
    'GET /catalog/summary': () => [
      ENTRY,
      { ...ENTRY, product_id: 'nginx', display_name: 'nginx', lifecycle_source: null, usage_count: 0, refresh: 'no_sources' },
      {
        ...ENTRY,
        product_id: 'old-chart',
        display_name: 'Old chart',
        package_type: 'helm-chart',
        chart_deprecated: true,
        chart_page_url: 'https://artifacthub.io/packages/helm/a/old',
      },
    ],
  })
  renderApp('/catalog')
  const table = await screen.findByRole('table', { name: 'Products' })
  // D-33: a deprecated chart is a fact on the product, linked to its Artifact Hub page.
  const deprecated = await within(table).findByRole('link', { name: /^Deprecated chart:/ })
  expect(deprecated).toHaveAttribute('href', 'https://artifacthub.io/packages/helm/a/old')
  expect(within(table).getAllByText('Deprecated chart')).toHaveLength(1)
  const row = (await within(table).findByRole('link', { name: 'RHEL' })).closest('tr')!
  expect(within(table).getByRole('link', { name: 'RHEL' })).toHaveAttribute('href', '/catalog/rhel')
  expect(row).toHaveTextContent('endoflife.date (rhel)')
  expect(within(row).getByLabelText(/Last refresh: Failed \(endoflife.date rhel: HTTP 500\)/)).toBeInTheDocument()
  // M22: sources truncate and the refresh message shows in focusable tooltips, never a bare title.
  expect(within(row).getByLabelText('endoflife.date (rhel)')).toHaveAttribute('tabindex', '0')
  expect(within(row).getByLabelText('endoflife.date rhel: HTTP 500')).toHaveAttribute('tabindex', '0')
  expect(table.querySelector('[title]')).toBeNull()
  // The table may hide Type, then Used, to fit before it scrolls (DESIGN §4).
  expect(table).toHaveClass('table-fixed')
  expect(within(table).getAllByText('Not tracked').length).toBeGreaterThan(0)
  // D-34: a product with no source links straight to Find sources.
  expect(within(table).getByRole('link', { name: 'Find sources' })).toHaveAttribute(
    'href',
    '/catalog/nginx?tab=sources&find=1',
  )

  await userEvent.click(screen.getByRole('button', { name: /^No sources/ }))
  expect(within(table).queryByRole('link', { name: 'RHEL' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Clear all' }))
  expect(await within(table).findByRole('link', { name: 'RHEL' })).toBeInTheDocument()

  await userEvent.type(screen.getByRole('searchbox', { name: 'Search catalog' }), 'zzz')
  expect(await screen.findByText('No matches for these filters')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  expect(await screen.findByRole('link', { name: 'nginx' })).toBeInTheDocument()
})

test('old ?product= links open the editor in the main section', async () => {
  mockApi({ 'GET /products': () => [PRODUCT], 'GET /catalog/summary': () => [ENTRY] })
  renderApp('/catalog?product=rhel')
  expect(await screen.findByRole('heading', { name: 'RHEL' })).toBeInTheDocument()
  expect(currentLocation).toBe('/catalog/rhel')
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'View in report' })).toHaveAttribute('href', '/products/rhel')
})

test('new product steps: what it is, where facts come from (check runs by itself), review, create', async () => {
  const api = mockApi({
    'GET /ids/suggest': () => ({ id: 'longhorn' }),
    'GET /evidence/endoflife/search': (c) =>
      c.params.get('q')?.toLowerCase().startsWith('long') ? [{ name: 'longhorn', label: 'Longhorn' }] : [],
    'POST /evidence/check': () => ({
      ok: true,
      source: 'endoflife:longhorn',
      kind: 'lifecycle',
      message: null,
      line_count: 2,
      lines: [{ version_line: '1.7', support_end_date: '2026-09-01', extended_end_date: null, phase: null }],
      release_count: 0,
      newest_releases: [],
    }),
    'POST /changes/preview': () => PREVIEW,
    'POST /changes/save': () => SAVED,
  })
  renderApp('/catalog')
  await userEvent.click(await screen.findByRole('link', { name: 'New product' }))
  expect(await screen.findByRole('heading', { name: 'New product' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /What is it/ })).toHaveAttribute('aria-current', 'step')

  // Next names the missing required field.
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Fill in Name, ID first.')

  const typeGroup = screen.getByRole('group', { name: 'Type' })
  expect(within(typeGroup).getByRole('radio', { name: 'Software' })).toBeChecked()
  await userEvent.type(screen.getByLabelText('Name'), 'Longhorn')
  // Step 1 looks up endoflife.date early.
  await userEvent.click(await screen.findByRole('button', { name: 'Use as source' }, { timeout: 2000 }))
  await waitFor(() => expect(screen.getByLabelText(/^ID/)).toHaveValue('longhorn'))
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))

  const support = screen.getByRole('group', { name: 'Support dates' })
  expect(within(support).getByRole('combobox', { name: 'Support dates source' })).toHaveValue('endoflife')
  expect(await within(support).findByRole('status', { name: 'Check lifecycle source' }, { timeout: 2000 })).toHaveTextContent(
    'support ends 2026-09-01',
  )
  expect(api.find('POST', '/evidence/check')[0].body).toMatchObject({
    kind: 'lifecycle',
    draft: { lifecycle_source: 'endoflife:longhorn' },
  })
  // D-35: one source for both; Change opens the picker.
  const same = screen.getByRole('group', { name: 'New versions' })
  expect(same).toHaveTextContent('Same as support dates (endoflife.date)')
  await userEvent.click(within(same).getByRole('button', { name: 'Change' }))
  const versions = screen.getByRole('group', { name: 'New versions' })
  await userEvent.selectOptions(within(versions).getByRole('combobox', { name: 'New versions source' }), 'github')
  await userEvent.type(within(versions).getByLabelText(/GitHub repository/), 'longhorn/longhorn')

  // Back keeps values.
  await userEvent.click(screen.getByRole('button', { name: 'Back' }))
  expect(screen.getByLabelText('Name')).toHaveValue('Longhorn')
  await userEvent.click(screen.getByRole('button', { name: /Review and save/ }))
  expect(await screen.findByRole('region', { name: 'Changes' })).toHaveTextContent('display_name')

  await userEvent.click(screen.getByRole('button', { name: 'Create' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  expect((api.find('POST', '/changes/save')[0].body as { payload: unknown }).payload).toMatchObject({
    lifecycle_source: 'endoflife:longhorn',
    release_source: 'github:longhorn/longhorn',
  })
  await waitFor(() => expect(currentLocation).toBe('/catalog/longhorn'))
  expect(sessionStorage.getItem('tps:draft:product')).toBeNull()
})

test('a half-done new product resumes in the same session; Create now saves from step 1', async () => {
  const api = mockApi({
    'GET /ids/suggest': () => ({ id: 'longhorn' }),
    'POST /changes/preview': () => PREVIEW,
    'POST /changes/save': () => SAVED,
  })
  sessionStorage.setItem('tps:draft:product', JSON.stringify({ ...BLANK_DRAFT, display_name: 'Longhorn', product_id: 'longhorn' }))
  renderApp('/catalog/new')
  expect(await screen.findByLabelText('Name')).toHaveValue('Longhorn')
  expect(screen.getByText('Draft kept for this session')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Create now' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
})

test('step 1 warns when the product is already in the catalog', async () => {
  mockApi({ 'GET /products': () => [PRODUCT] })
  renderApp('/catalog/new')
  await userEvent.type(await screen.findByLabelText('Name'), 'rhel')
  expect(await screen.findByText(/Already in your catalog/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'RHEL' })).toHaveAttribute('href', '/catalog/rhel')
})

test('a container image may share its name with software: no duplicate note, an -image ID', async () => {
  const api = mockApi({ 'GET /products': () => [PRODUCT], 'GET /ids/suggest': () => ({ id: 'rhel-image' }) })
  renderApp('/catalog/new?type=image')
  await userEvent.type(await screen.findByLabelText('Name'), 'RHEL')
  await waitFor(() => expect(screen.getByLabelText('ID')).toHaveValue('rhel-image'))
  expect(api.find('GET', '/ids/suggest').at(-1)?.params.get('package_type')).toBe('image')
  expect(screen.queryByText(/Already in your catalog/)).not.toBeInTheDocument()
})

test('D-70: a suggestion\'s Add in the Catalog link opens the new product with its name', async () => {
  mockApi({ 'GET /products': () => [PRODUCT], 'GET /ids/suggest': () => ({ id: 'go' }) })
  renderApp('/catalog/new?name=Go&find=1')
  expect(await screen.findByLabelText('Name')).toHaveValue('Go')
})

test('manual dates sit in the sources tab only when Manual is chosen; overrides open under Advanced', async () => {
  mockApi({ 'GET /products': () => [PRODUCT], 'GET /catalog/summary': () => [ENTRY] })
  renderApp('/catalog/rhel?tab=sources')
  await screen.findByRole('heading', { name: 'RHEL' })
  const advanced = screen.getByText('Advanced').closest('details')!
  expect(advanced).toHaveAttribute('open')
  expect(within(advanced).getByRole('group', { name: 'Override dates for a version line' })).toBeInTheDocument()

  await screen.findByRole('option', { name: 'Manual' })
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Support dates source' }), 'manual')
  expect(within(advanced).queryByRole('group', { name: 'Override dates for a version line' })).not.toBeInTheDocument()
  expect(screen.getByRole('group', { name: 'Support dates per version line' })).toBeInTheDocument()
})

const AH_CANDIDATE = {
  provider: 'artifacthub',
  provider_label: 'Artifact Hub',
  key: 'longhorn/longhorn',
  lifecycle_source: null,
  release_source: 'artifacthub:longhorn/longhorn',
  title: 'longhorn/longhorn',
  read_from: 'https://charts.longhorn.io',
  homepage: 'https://artifacthub.io/packages/helm/longhorn/longhorn',
  latest_version: '1.10.1',
  note: 'Same chart name; check the repository.',
  fills: { chart_repo_url: 'https://charts.longhorn.io', chart_name: 'longhorn' },
}

test('a new helm chart is found on Artifact Hub first, which fills the repository and name (D-35)', async () => {
  const api = mockApi({
    'GET /ids/suggest': () => ({ id: 'longhorn' }),
    'POST /evidence/find-sources': () => ({ candidates: [AH_CANDIDATE], unavailable: [] }),
    'POST /changes/preview': () => PREVIEW,
    'POST /changes/save': () => SAVED,
  })
  renderApp('/catalog/new')
  await screen.findByRole('heading', { name: 'New product' })
  expect(screen.queryByLabelText('Chart name')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('radio', { name: 'Helm chart' }))
  // Not found yet: the repository index fields are asked.
  expect(screen.getByLabelText('Chart name')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Name'), 'Longhorn')
  const found = await screen.findByRole('status', { name: 'Found sources' }, { timeout: 2000 })
  await userEvent.click(within(found).getByRole('button', { name: 'Use Artifact Hub longhorn/longhorn' }))
  expect(screen.queryByLabelText('Chart name')).not.toBeInTheDocument()
  expect(screen.getByRole('group', { name: 'From Artifact Hub' })).toHaveTextContent('https://charts.longhorn.io')
  await waitFor(() => expect(screen.getByLabelText(/^ID/)).toHaveValue('longhorn'))
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  // Charts get no support-dates source; only chart providers are offered.
  expect(screen.queryByRole('group', { name: 'Support dates' })).not.toBeInTheDocument()
  const versions = screen.getByRole('combobox', { name: 'Chart versions source' })
  expect(versions).toHaveValue('artifacthub')
  expect(within(versions).queryByRole('option', { name: /GitHub/ })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Create now' }))
  await waitFor(() => expect(api.find('POST', '/changes/preview')).toHaveLength(1))
  expect((api.find('POST', '/changes/preview')[0].body as { payload: unknown }).payload).toMatchObject({
    package_type: 'helm-chart',
    release_source: 'artifacthub:longhorn/longhorn',
    chart_repo_url: 'https://charts.longhorn.io',
    chart_name: 'longhorn',
  })
})

test('Find sources from the catalog list runs by itself and fills both sources (D-34)', async () => {
  const api = mockApi({
    'GET /products': () => [{ ...PRODUCT, lifecycle_source: null, manual_lifecycle: [] }],
    'GET /catalog/summary': () => [ENTRY],
    'POST /evidence/find-sources': () => ({
      candidates: [
        {
          ...AH_CANDIDATE,
          provider: 'endoflife',
          provider_label: 'endoflife.date',
          key: 'rhel',
          lifecycle_source: 'endoflife:rhel',
          release_source: 'endoflife:rhel',
          title: 'Red Hat Enterprise Linux',
          fills: {},
        },
      ],
      unavailable: ['release-monitoring.org'],
    }),
    'POST /evidence/check': () => ({ ok: false, source: '', kind: 'lifecycle', message: 'x', line_count: 0, lines: [], release_count: 0, newest_releases: [], fills: {} }),
  })
  renderApp('/catalog/rhel?tab=sources&find=1')
  const found = await screen.findByRole('status', { name: 'Found sources' }, { timeout: 2000 })
  expect(found).toHaveTextContent("Couldn't search release-monitoring.org right now.")
  expect(api.find('POST', '/evidence/find-sources')[0].body).toMatchObject({ draft: { product_id: 'rhel' } })
  // No support-dates source yet: extended support and overrides aren't offered.
  expect(screen.queryByText('Extended support purchased')).not.toBeInTheDocument()
  await userEvent.click(within(found).getByRole('button', { name: /^Use endoflife.date/ }))
  expect(screen.getByRole('combobox', { name: 'Support dates source' })).toHaveValue('endoflife')
  expect(screen.getByRole('group', { name: 'New versions' })).toHaveTextContent('Same as support dates')
  expect(within(found).getByText('In use')).toBeInTheDocument()
  expect(screen.getByText('Extended support purchased')).toBeInTheDocument()
})

test('leaving an edited product with unsaved changes asks first', async () => {
  mockApi({ 'GET /products': () => [PRODUCT], 'GET /catalog/summary': () => [ENTRY] })
  renderApp('/catalog/rhel')
  await userEvent.type(await screen.findByLabelText('Name'), ' X')
  expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
  await userEvent.click(within(screen.getByRole('main')).getByRole('link', { name: 'Catalog' }))
  expect(await screen.findByRole('alertdialog', { name: 'Leave without saving?' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
  await waitFor(() => expect(currentLocation).toBe('/catalog'))
})

test('the old release lines opt-out shows only with a release source (D-36)', async () => {
  mockApi({ 'GET /products': () => [PRODUCT, { ...PRODUCT, product_id: 'irrd', display_name: 'IRRd', lifecycle_source: null, manual_lifecycle: [], release_source: 'anitya:22896' }], 'GET /catalog/summary': () => [ENTRY] })
  renderApp('/catalog/irrd?tab=sources')
  await screen.findByRole('heading', { name: 'IRRd' })
  expect(screen.getByRole('checkbox', { name: /Old release lines stay maintained/ })).toBeInTheDocument()
  // D-39: the Update check is automatic, so the editor no longer asks for it.
  expect(screen.queryByText('Update check')).toBeNull()
})

test('no opt-out without a release source', async () => {
  mockApi({ 'GET /products': () => [PRODUCT], 'GET /catalog/summary': () => [ENTRY] })
  renderApp('/catalog/rhel?tab=sources')
  await screen.findByRole('heading', { name: 'RHEL' })
  expect(screen.queryByRole('checkbox', { name: /Old release lines stay maintained/ })).toBeNull()
})

test('the newest-line policy shows with a release source and no support dates source, and asks for its link (D-44)', async () => {
  const am = { ...PRODUCT, product_id: 'am', display_name: 'Alertmanager', lifecycle_source: null, manual_lifecycle: [], release_source: 'github:prometheus/alertmanager' }
  mockApi({ 'GET /products': () => [PRODUCT, am], 'GET /catalog/summary': () => [ENTRY] })
  renderApp('/catalog/am?tab=sources')
  await screen.findByRole('heading', { name: 'Alertmanager' })
  expect(screen.queryByLabelText('Support policy link')).toBeNull()
  await userEvent.click(screen.getByRole('checkbox', { name: /Supported: newest release line only/ }))
  expect(screen.getByLabelText('Support policy link')).toBeInTheDocument()
})

test('no newest-line policy with a support dates source', async () => {
  mockApi({ 'GET /products': () => [{ ...PRODUCT, release_source: 'endoflife:rhel' }], 'GET /catalog/summary': () => [ENTRY] })
  renderApp('/catalog/rhel?tab=sources')
  await screen.findByRole('heading', { name: 'RHEL' })
  expect(screen.queryByRole('checkbox', { name: /newest release line only/ })).toBeNull()
})

test('a release-monitoring.org candidate links to its entry there and to its homepage', async () => {
  mockApi({
    'GET /products': () => [{ ...PRODUCT, lifecycle_source: null, manual_lifecycle: [] }],
    'GET /catalog/summary': () => [ENTRY],
    'POST /evidence/find-sources': () => ({
      candidates: [
        {
          ...AH_CANDIDATE,
          provider: 'anitya',
          provider_label: 'release-monitoring.org',
          key: '18355',
          lifecycle_source: null,
          release_source: 'anitya:18355',
          title: 'alertmanager (GitHub)',
          homepage: 'https://github.com/prometheus/alertmanager',
          source_url: 'https://release-monitoring.org/project/18355/',
          fills: {},
        },
      ],
      unavailable: [],
    }),
  })
  renderApp('/catalog/rhel?tab=sources&find=1')
  const found = await screen.findByRole('status', { name: 'Found sources' }, { timeout: 2000 })
  expect(within(found).getByRole('link', { name: 'alertmanager (GitHub) on release-monitoring.org' })).toHaveAttribute(
    'href',
    'https://release-monitoring.org/project/18355/',
  )
  expect(within(found).getByRole('link', { name: 'alertmanager (GitHub) homepage' })).toHaveAttribute(
    'href',
    'https://github.com/prometheus/alertmanager',
  )
})

test('a narrow catalog hides Used when that is enough; a table that still overflows shows its scrollbar (M22, D-87)', async () => {
  // jsdom has no layout: the table is as wide as its min-width (fixed columns plus the source minimums).
  const container = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientWidth')
  const offset = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetWidth')
  let avail = 760 // D-87: 780 px wide with Used, 716 without
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', {
    configurable: true,
    get() {
      return (this as HTMLElement).dataset.slot === 'table-container' ? avail : 0
    },
  })
  Object.defineProperty(HTMLElement.prototype, 'offsetWidth', {
    configurable: true,
    get() {
      const el = this as HTMLElement
      return el.tagName === 'TABLE' ? Math.max(avail, parseInt(el.style.minWidth || '0', 10)) : 0
    },
  })
  try {
    mockApi({ 'GET /catalog/summary': () => [ENTRY] })
    renderApp('/catalog')
    const table = await screen.findByRole('table', { name: 'Products' })
    await waitFor(() => expect(within(table).queryByRole('columnheader', { name: /Used/ })).toBeNull())
    expect(screen.getByRole('button', { name: 'Table settings (Used hidden to fit)' })).toBeInTheDocument()
    expect(table.parentElement!.className).toContain('overflow-x-clip')
  } finally {
    if (container) Object.defineProperty(HTMLElement.prototype, 'clientWidth', container)
    if (offset) Object.defineProperty(HTMLElement.prototype, 'offsetWidth', offset)
  }
})

test('Details marks software as Orchestration (D-53); saving previews it with the revision', async () => {
  const docker = { ...PRODUCT, product_id: 'docker', display_name: 'Docker', lifecycle_source: 'endoflife:docker-engine', manual_lifecycle: [] }
  const api = mockApi({
    'GET /products': () => [docker],
    'GET /catalog/summary': () => [ENTRY],
    'POST /changes/preview': () => ({ ...PREVIEW, target_id: 'docker', diffs: [{ path: 'orchestration', change_type: 'modified', old_value: false, new_value: true }] }),
    'POST /changes/save': () => ({ ...SAVED, target_id: 'docker', revision: 3 }),
  })
  renderApp('/catalog/docker')
  const box = await screen.findByRole('checkbox', { name: /^Orchestration/ })
  expect(box).not.toBeChecked()
  await userEvent.click(box)
  expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  const body = api.find('POST', '/changes/preview')[0].body as { base_revision: number; payload: { orchestration: boolean } }
  expect([body.base_revision, body.payload.orchestration]).toEqual([2, true])
})

test('a Helm chart has no Orchestration flag', async () => {
  const chart = { ...PRODUCT, product_id: 'kps', display_name: 'kube-prometheus-stack', package_type: 'helm-chart', lifecycle_source: null, manual_lifecycle: [] }
  mockApi({ 'GET /products': () => [chart], 'GET /catalog/summary': () => [ENTRY] })
  renderApp('/catalog/kps')
  await screen.findByRole('heading', { name: 'kube-prometheus-stack' })
  expect(screen.queryByRole('checkbox', { name: /^Orchestration/ })).toBeNull()
})

test("a new image's builds read the tag from the typed Image before the first save", async () => {
  const api = mockApi({
    'GET /products': () => [PRODUCT],
    'GET /ids/suggest': () => ({ id: 'nginx-image' }),
    'GET /images/builds': () => [],
    'POST /images/contents': () => ({ repository: 'nginx', tag: '1.30.9', known: true, proposals: [], notes: [] }),
  })
  renderApp('/catalog/new?type=image&image=nginx')
  await waitFor(() => expect(screen.getByLabelText('ID')).toHaveValue('nginx-image'))
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Add build' }))
  await userEvent.type(screen.getByLabelText(/^Tag/), '1.30.9')
  await waitFor(() => expect(api.find('POST', '/images/contents').length).toBeGreaterThan(0), { timeout: 2000 })
  expect(api.find('POST', '/images/contents').at(-1)?.body).toMatchObject({
    product_id: 'nginx-image',
    repository: 'nginx',
    tag: '1.30.9',
  })
})
