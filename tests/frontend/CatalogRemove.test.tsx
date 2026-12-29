import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, renderApp } from './helpers'

const entry = (product_id: string, display_name: string, usage_count = 0) => ({
  product_id,
  display_name,
  package_type: 'software',
  lifecycle_source: null,
  release_source: null,
  usage_count,
  revision: 2,
  refresh: 'no_sources',
  refresh_message: null,
  chart_deprecated: false,
  chart_page_url: null,
})
const ENTRIES = [entry('nginx', 'nginx', 4), entry('redis', 'Redis'), entry('valkey', 'Valkey')]
const preview = (id: string, users: string[] = []) => ({
  target_type: 'software_product',
  target_id: id,
  operation: 'remove',
  base_revision: 2,
  diffs: [],
  impacts: users.length
    ? [{ code: 'product_in_use', severity: 'blocking', message: 'This product is still installed.', affected_ids: users }]
    : [],
})

test('select products, preview, remove the free ones and keep the installed one', async () => {
  const api = mockApi({
    'GET /catalog/summary': () => ENTRIES,
    'POST /changes/remove-batch/preview': () => ({
      previews: [preview('nginx', ['irrd', 'sea-vm']), preview('redis'), preview('valkey')],
    }),
    'POST /changes/remove-batch/save': () => ({ results: [] }),
  })
  renderApp('/catalog')
  await userEvent.click(await screen.findByLabelText('Select all shown products'))
  expect(screen.getByText('selected').parentElement).toHaveTextContent('3 selected')
  await userEvent.click(screen.getByRole('button', { name: /Remove…/ }))

  const dialog = await screen.findByRole('alertdialog')
  expect(within(dialog).getByRole('heading', { name: 'Remove 3 products?' })).toBeInTheDocument()
  const kept = await within(dialog).findByRole('region', { name: 'Kept' })
  expect(kept).toHaveTextContent('nginx used by irrd, sea-vm')
  expect(within(dialog).getByRole('region', { name: 'To remove' })).toHaveTextContent(/Redis.*Valkey/)
  await userEvent.click(within(dialog).getByRole('button', { name: 'Remove 2 products' }))

  await waitFor(() => expect(api.find('POST', '/changes/remove-batch/save')).toHaveLength(1))
  const sent = api.find('POST', '/changes/remove-batch/save')[0].body as { changes: { target_id: string; base_revision: number; operation: string }[] }
  expect(sent.changes.map((c) => [c.target_id, c.base_revision, c.operation])).toEqual([
    ['redis', 2, 'remove'],
    ['valkey', 2, 'remove'],
  ])
})

test('a stale revision says to reload and removes nothing', async () => {
  mockApi({
    'GET /catalog/summary': () => ENTRIES,
    'POST /changes/remove-batch/preview': () => ({ previews: [preview('redis')] }),
    'POST /changes/remove-batch/save': () => ({
      status: 409,
      body: { detail: { message: 'This record changed. Reload it.', current_revision: null } },
    }),
  })
  renderApp('/catalog')
  await userEvent.click(await screen.findByLabelText('Select Redis'))
  await userEvent.click(screen.getByRole('button', { name: /Remove…/ }))
  const dialog = await screen.findByRole('alertdialog')
  await userEvent.click(await within(dialog).findByRole('button', { name: 'Remove 1 product' }))
  expect(await within(dialog).findByText('This record changed. Reload it.')).toBeInTheDocument()
  expect(within(dialog).getByRole('button', { name: 'Remove 1 product' })).toBeDisabled()
})
