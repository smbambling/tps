import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { refreshedText } from '@/components/catalog/useRefreshProducts'

import { mockApi, renderApp } from './helpers'

const entry = (product_id: string, display_name: string, refresh = 'ok') => ({
  product_id,
  display_name,
  package_type: 'software',
  lifecycle_source: `endoflife:${product_id}`,
  release_source: null,
  usage_count: 1,
  revision: 2,
  refresh,
  refresh_message: null,
  chart_deprecated: false,
  chart_page_url: null,
})
const ENTRIES = [entry('nginx', 'nginx'), entry('redis', 'Redis'), entry('rhel', 'RHEL', 'no_sources')]
const result = (source: string, ids: string[], over: Record<string, unknown> = {}) => ({
  source,
  kind: 'lifecycle' as const,
  product_ids: ids,
  ok: true,
  item_count: 3,
  message: null,
  advisory: null,
  note: null,
  ...over,
})
const RUN = {
  run_id: 'r2',
  started_at: '2026-12-31T10:00:00Z',
  finished_at: '2026-12-31T10:00:05Z',
  created_by: 'local',
  product_ids: ['nginx', 'redis'],
  results: [
    result('endoflife:nginx', ['nginx']),
    result('endoflife:redis', ['redis'], { ok: false, message: 'HTTP 503' }),
    // Kept from the earlier run for a product not refreshed.
    result('endoflife:rhel', ['rhel'], { refreshed_at: '2026-12-01T09:00:00Z' }),
  ],
  failed_count: 1,
  advisory_count: 0,
}

test('the bulk bar refreshes only the selected products and says what happened (M71)', async () => {
  const api = mockApi({ 'GET /catalog/summary': () => ENTRIES, 'POST /evidence/refresh': () => RUN })
  renderApp('/catalog')
  await userEvent.click(await screen.findByLabelText('Select nginx'))
  await userEvent.click(screen.getByLabelText('Select Redis'))
  const bar = screen.getByText('selected').closest('[role="status"]') as HTMLElement
  await userEvent.click(within(bar).getByRole('button', { name: 'Refresh evidence' }))
  await waitFor(() => expect(api.find('POST', '/evidence/refresh')).toHaveLength(1))
  expect(api.find('POST', '/evidence/refresh')[0].body).toEqual({ product_ids: ['nginx', 'redis'] })
  expect(await screen.findByText('Evidence refreshed for 2 products; 1 source failed')).toBeInTheDocument()
  // The list refetches, so Last refresh shows the new outcome.
  await waitFor(() => expect(api.find('GET', '/catalog/summary').length).toBeGreaterThan(1))
  // The sidebar's status names the scope.
  expect(screen.getByLabelText('Evidence status')).toHaveTextContent('2 products')
})

test("a row's menu refreshes that product alone (M71)", async () => {
  const api = mockApi({ 'GET /catalog/summary': () => ENTRIES, 'POST /evidence/refresh': () => ({ ...RUN, product_ids: ['nginx'] }) })
  renderApp('/catalog')
  await userEvent.click(await screen.findByRole('button', { name: 'Actions for nginx' }))
  await userEvent.click(await screen.findByRole('menuitem', { name: 'Refresh evidence' }))
  await waitFor(() => expect(api.find('POST', '/evidence/refresh')).toHaveLength(1))
  expect(api.find('POST', '/evidence/refresh')[0].body).toEqual({ product_ids: ['nginx'] })
})

test('the sidebar refresh still sends no body: the whole catalog', async () => {
  const api = mockApi({ 'GET /catalog/summary': () => ENTRIES, 'POST /evidence/refresh': () => ({ ...RUN, product_ids: null }) })
  renderApp('/catalog')
  await screen.findByLabelText('Select nginx')
  const footer = screen.getByRole('button', { name: 'Evidence status' }).parentElement as HTMLElement
  await userEvent.click(within(footer).getByRole('button', { name: 'Refresh evidence' }))
  await waitFor(() => expect(api.find('POST', '/evidence/refresh')).toHaveLength(1))
  expect(api.find('POST', '/evidence/refresh')[0].body).toBeUndefined()
})

test('the toast counts only what this run read, and products with nothing to read', () => {
  expect(refreshedText(RUN, ['nginx', 'redis'])).toEqual({ text: 'Evidence refreshed for 2 products; 1 source failed', failed: true })
  expect(refreshedText({ ...RUN, results: [] }, ['rhel'])).toEqual({
    text: 'Evidence refreshed for 1 product; 1 had no source to read',
    failed: false,
  })
})

test("a failed product that kept older evidence shows Kept from in the warning tone, the message in the hover (D-92 §2)", async () => {
  mockApi({
    'GET /catalog/summary': () => [
      { ...entry('redis', 'Redis', 'failed'), refresh_message: 'HTTP 503', kept_from: '2026-12-10T08:00:00Z' },
      { ...entry('nginx', 'nginx', 'failed'), refresh_message: 'HTTP 404', kept_from: null },
    ],
  })
  renderApp('/catalog')
  const kept = await screen.findByRole('img', { name: /^Last refresh: Kept from 2026-12-10\. HTTP 503\. The last refresh failed/ })
  expect(kept).toHaveTextContent('Kept from 2026-12-10')
  expect(kept.querySelector('[data-shape="triangle"]')).not.toBeNull()
  // Failed with nothing kept (never read) stays Failed.
  expect(screen.getByRole('img', { name: 'Last refresh: Failed (HTTP 404)' })).toBeInTheDocument()
})
