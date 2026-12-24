import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { currentLocation, META, mockApi, renderApp, ROLLUP } from './helpers'

beforeEach(() => sessionStorage.clear())

const empty = {
  meta: META,
  platform_rollup: ROLLUP,
  installation_rollup: ROLLUP,
  needs_attention: [],
  where_to_focus: [],
  page: { page: 1, page_size: 50, total: 0 },
  rows: [],
}

const RUN = {
  run_id: 'r1',
  started_at: '2026-12-24T10:00:00Z',
  finished_at: '2026-12-24T10:00:05Z',
  created_by: 'local-user',
  failed_count: 1,
  advisory_count: 1,
  results: [
    { source: 'endoflife:rhel', kind: 'lifecycle', product_ids: ['rhel'], ok: true, item_count: 4, message: null, advisory: null },
    {
      source: 'github:prometheus/prometheus',
      kind: 'release',
      product_ids: ['prometheus'],
      ok: true,
      item_count: 392,
      message: null,
      advisory: "endoflife.date lists 'prometheus': prefer endoflife:prometheus over github:prometheus/prometheus for Prometheus.",
    },
    {
      source: 'rgs:rke2-k3s',
      kind: 'lifecycle',
      product_ids: ['k3s', 'rke2'],
      ok: false,
      item_count: 0,
      message: 'https://ranchergovernment.com/product-lifecycle-dates: HTTP 503',
      advisory: null,
    },
  ],
}

test('refresh evidence posts, refetches the report, keeps the view, and lists failed sources', async () => {
  const api = mockApi({
    'GET /report/overview/platforms': () => empty,
    'POST /evidence/refresh': () => RUN,
  })
  renderApp('/overview/platforms?team_id=ops')
  await screen.findByRole('table')
  expect(screen.getByLabelText('Evidence status')).toHaveTextContent('Evidence never refreshed')
  const before = api.find('GET', '/report/overview/platforms').length

  await userEvent.click(screen.getByRole('button', { name: /refresh evidence/i }))

  await waitFor(() => expect(api.find('POST', '/evidence/refresh')).toHaveLength(1))
  await waitFor(() => expect(api.find('GET', '/report/overview/platforms').length).toBeGreaterThan(before))
  expect(currentLocation).toBe('/overview/platforms?team_id=ops')
  expect(screen.getByLabelText('Evidence status')).not.toHaveTextContent('never')

  expect(screen.getByRole('button', { name: '1 source suggestion' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: '1 source failed' }))
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).getByText('rgs:rke2-k3s')).toBeInTheDocument()
  expect(within(dialog).getByText(/HTTP 503/)).toBeInTheDocument()
  expect(within(dialog).queryByText('endoflife:rhel')).not.toBeInTheDocument()
  const suggestions = within(dialog).getByRole('region', { name: 'Source suggestions' })
  expect(within(suggestions).getByText(/prefer endoflife:prometheus/)).toBeInTheDocument()
  expect(within(dialog).getByRole('region', { name: 'Failed sources' })).not.toHaveTextContent('prometheus')
})

test('catalog editor composes source references and manual lifecycle entries', async () => {
  const api = mockApi({
    'POST /changes/preview': () => ({
      target_type: 'software_product',
      target_id: 'longhorn',
      operation: 'upsert',
      base_revision: 0,
      diffs: [],
      impacts: [],
    }),
    'GET /ids/suggest': () => ({ id: 'longhorn' }),
  })
  renderApp('/catalog')
  await userEvent.type(await screen.findByLabelText('Name'), 'Longhorn')

  await userEvent.selectOptions(screen.getByLabelText('Release source'), 'github')
  await userEvent.type(screen.getByLabelText('Release source key'), 'longhorn/longhorn')
  await userEvent.selectOptions(screen.getByLabelText('Lifecycle source'), 'manual')
  expect(screen.queryByLabelText('Lifecycle source key')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('checkbox'))
  await userEvent.click(screen.getByRole('button', { name: /add version line/i }))
  await userEvent.type(screen.getByLabelText('Version line'), '1.6')

  await userEvent.click(screen.getByRole('button', { name: 'Review changes' }))
  await waitFor(() => expect(api.find('POST', '/changes/preview')).toHaveLength(1))
  const payload = (api.find('POST', '/changes/preview')[0].body as { payload: Record<string, unknown> }).payload
  expect(payload).toMatchObject({
    release_source: 'github:longhorn/longhorn',
    lifecycle_source: 'manual',
    extended_support_purchased: true,
    manual_lifecycle: [{ version_line: '1.6', phase: null, support_end_date: null }],
  })
})
