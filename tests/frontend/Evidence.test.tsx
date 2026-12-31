import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { currentLocation, META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

beforeEach(() => sessionStorage.clear())

const empty = {
  meta: META,
  summary: SUMMARY,
  status: null,
  platform_rollup: ROLLUP,
  installation_rollup: ROLLUP,
  focus_count: 0,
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
    { source: 'endoflife:rhel', kind: 'lifecycle', product_ids: ['rhel'], ok: true, item_count: 4, message: null, advisory: null, note: null },
    {
      source: 'github:acme/exporter',
      kind: 'release',
      product_ids: ['exporter'],
      ok: true,
      item_count: 10,
      message: null,
      advisory: null,
      note: 'Read from the GitHub releases feed because the API quota ran out; it lists only recent releases.',
    },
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
  renderApp('/platforms?team_id=ops')
  await screen.findByText('No matches for these filters')
  expect(screen.getByLabelText('Evidence status')).toHaveTextContent('Evidence never refreshed')
  const before = api.find('GET', '/report/overview/platforms').length

  await userEvent.click(screen.getByRole('button', { name: /refresh evidence/i }))

  await waitFor(() => expect(api.find('POST', '/evidence/refresh')).toHaveLength(1))
  await waitFor(() => expect(api.find('GET', '/report/overview/platforms').length).toBeGreaterThan(before))
  expect(currentLocation).toBe('/platforms?team_id=ops')
  expect(screen.getByLabelText('Evidence status')).not.toHaveTextContent('never')

  // Footer: the status shows how many results to review and opens the drawer.
  expect(screen.getByLabelText('2 to review')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Evidence status' }))
  const dialog = await screen.findByRole('dialog', { name: 'Evidence and report' })
  expect(within(dialog).getByText('rgs:rke2-k3s')).toBeInTheDocument()
  expect(within(dialog).getByText(/HTTP 503/)).toBeInTheDocument()
  expect(within(dialog).queryByText('endoflife:rhel')).not.toBeInTheDocument()
  const suggestions = within(dialog).getByRole('region', { name: 'Source suggestions' })
  expect(within(suggestions).getByText(/prefer endoflife:prometheus/)).toBeInTheDocument()
  const failed = within(dialog).getByRole('region', { name: 'Failed sources' })
  expect(failed).not.toHaveTextContent('prometheus')
  // Each affected product links to its catalog sources.
  expect(within(failed).getByRole('link', { name: 'Fix k3s' })).toHaveAttribute('href', '/catalog/k3s?tab=sources')
  // D-33: a source read from the GitHub releases feed is noted, not counted as a problem.
  const other = within(dialog).getByRole('region', { name: 'Read another way' })
  expect(within(other).getByText('github:acme/exporter')).toBeInTheDocument()
  expect(within(other).getByText(/releases feed/)).toBeInTheDocument()
})

// D-85: distro reads Docker Hub's budget left for a later refresh; listed, never a failure.
test('distro reads not made this time are listed apart from failures', async () => {
  const run = {
    ...RUN,
    failed_count: 0,
    advisory_count: 0,
    results: [
      {
        source: 'dockerhub:library/python',
        kind: 'config',
        product_ids: ['python-image'],
        ok: true,
        item_count: 0,
        message: null,
        advisory: null,
        note: null,
        distro_not_checked: ['python-image:3.12.15-slim'],
        distro_not_checked_reason:
          'Docker Hub had 12 requests left, at or under the 40 kept for tag lists and version reads; read at a later refresh',
      },
    ],
  }
  mockApi({ 'GET /report/overview/platforms': () => empty, 'POST /evidence/refresh': () => run })
  renderApp('/platforms?team_id=ops')
  await screen.findByText('No matches for these filters')
  await userEvent.click(screen.getByRole('button', { name: /refresh evidence/i }))
  await waitFor(() => expect(screen.getByLabelText('Evidence status')).not.toHaveTextContent('never'))
  await userEvent.click(screen.getByRole('button', { name: 'Evidence status' }))
  const dialog = await screen.findByRole('dialog', { name: 'Evidence and report' })
  const deferred = within(dialog).getByRole('region', { name: 'Distro not checked this time' })
  expect(deferred).toHaveTextContent('python-image:3.12.15-slim')
  expect(deferred).toHaveTextContent(/kept for tag lists and version reads/)
  expect(within(dialog).queryByRole('region', { name: 'Failed sources' })).not.toBeInTheDocument()
})
