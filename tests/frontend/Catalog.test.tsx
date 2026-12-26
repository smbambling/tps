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
  comparison_scope: 'same-line',
  lifecycle_source: 'endoflife:rhel',
  release_source: null,
  extended_support_purchased: false,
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
  comparison_scope: 'same-line',
  lifecycle_source: null,
  release_source: null,
  extended_support_purchased: false,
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
  expect(within(table).getAllByText('Not tracked').length).toBeGreaterThan(0)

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

test('helm chart type shows chart fields and defaults to the Helm index', async () => {
  const api = mockApi({ 'GET /ids/suggest': () => ({ id: 'longhorn' }), 'POST /changes/preview': () => PREVIEW, 'POST /changes/save': () => SAVED })
  renderApp('/catalog/new')
  await screen.findByRole('heading', { name: 'New product' })
  expect(screen.queryByLabelText('Chart name')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('radio', { name: 'Helm chart' }))
  expect(screen.getByLabelText('Chart name')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Name'), 'Longhorn')
  await waitFor(() => expect(screen.getByLabelText(/^ID/)).toHaveValue('longhorn'))
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  expect(screen.getByRole('combobox', { name: 'New versions source' })).toHaveValue('helm')
  await userEvent.click(screen.getByRole('button', { name: 'Create now' }))
  await waitFor(() => expect(api.find('POST', '/changes/preview')).toHaveLength(1))
  expect((api.find('POST', '/changes/preview')[0].body as { payload: unknown }).payload).toMatchObject({
    package_type: 'helm-chart',
    release_source: 'helm',
  })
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
