import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { META, mockApi, renderApp, workByMonth } from './helpers'

beforeEach(() => sessionStorage.clear())

const row = {
  record_type: 'service',
  record_id: 'irrd',
  display_name: 'IRRD',
  team_id: 'ops',
  ticket_count: 42,
  shared_ticket_count: 5,
  work_mix: [
    { work_type: 'maintenance', count: 29, percent: 70 },
    { work_type: 'feature', count: 13, percent: 30 },
  ],
  participant_count: 2,
  participants: ['Ana', 'Bo'],
  driver_counts: { Security: 3, Incident: 5, Upgrade: 1, Request: 1 },
  instances: [],
}
const quiet = {
  ...row,
  record_type: 'platform',
  record_id: 'iad-vm',
  display_name: 'IAD VM',
  ticket_count: 0,
  shared_ticket_count: 0,
  work_mix: [],
  participant_count: 0,
  participants: [],
  driver_counts: {},
}

test('search, sort, work type and team are sent to the API; rows show facts only', async () => {
  const api = mockApi({
    'GET /report/completed-work': () => ({ meta: META, work_type: 'all', kind: 'all', sort: 'most_tickets', by_month: workByMonth(), rows: [row, quiet] }),
  })
  renderApp('/work')
  expect(await screen.findByText('IRRD')).toBeInTheDocument()
  expect(screen.getByText('29 maintenance, 13 feature')).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Work mix: 29 maintenance (70%), 13 feature (30%)' })).toBeInTheDocument()
  expect(screen.getByText('Ana, Bo')).toBeInTheDocument()
  // Drivers that fit: the top two by count, the rest behind "+2 more".
  expect(screen.getByText(/Incident 5, Security 3/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /All drivers: Incident 5, Security 3, Request 1, Upgrade 1/ })).toHaveTextContent('+2 more')

  // Records with no tickets are hidden until asked for.
  expect(screen.queryByText('IAD VM')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Show records with no tickets/ }))
  expect(screen.getByText('IAD VM')).toBeInTheDocument()

  await userEvent.selectOptions(screen.getByLabelText('Sort'), 'name')
  await userEvent.click(screen.getByRole('button', { name: 'Maintenance + unplanned' }))
  await userEvent.click(screen.getByRole('button', { name: /Filter/ }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  await userEvent.type(screen.getByLabelText('Search records or people'), 'ana')

  await waitFor(() => {
    const last = api.find('GET', '/report/completed-work').at(-1)!.params
    expect(last.get('q')).toBe('ana')
    expect(last.get('sort')).toBe('name')
    expect(last.get('work_type')).toBe('maintenance_unplanned')
    expect(last.get('team_id')).toBe('ops')
  })
  expect(screen.getByRole('button', { name: /Remove filter Work type: Maintenance \+ unplanned/ })).toBeInTheDocument()
})

test('nothing imported yet points to Jira import', async () => {
  mockApi({
    'GET /report/completed-work': () => ({ meta: META, work_type: 'all', kind: 'all', sort: 'most_tickets', by_month: workByMonth({ ticket_count: 0 }), rows: [quiet] }),
  })
  renderApp('/work')
  expect(await screen.findByText('No completed work yet')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Import from Jira' })).toHaveAttribute('href', '/jira')
})

const view = (over: Record<string, unknown> = {}) => ({
  meta: META,
  work_type: 'all',
  kind: 'all',
  sort: 'most_tickets',
  by_month: workByMonth(),
  rows: [row],
  ...over,
})

test('Completed work by month sits above the table, writes every bar\'s count and the unplanned share per quarter (D-53)', async () => {
  mockApi({ 'GET /report/completed-work': () => view() })
  renderApp('/work')
  const panel = await screen.findByRole('region', { name: /^Completed work by month/ })
  expect(panel).toHaveTextContent('14 tickets resolved Jan–Dec 2026, each counted once')
  expect(within(panel).getByLabelText('January 2026: 4 tickets (1 unplanned, 2 maintenance, 1 feature)')).toHaveTextContent('4')
  expect(within(panel).getByLabelText('February 2026: 0 tickets')).toBeInTheDocument()
  expect(within(panel).getByText('Oct–Dec 2026 unplanned').nextSibling).toHaveTextContent('40% 4 of 10')
  expect(within(panel).getByRole('list', { name: 'Work types' })).toHaveTextContent('UnplannedMaintenanceFeature')
  const table = screen.getByRole('table', { name: 'Completed work' })
  expect(panel.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

test('the chart keeps the team when the search matches nothing; no tickets in the window says so', async () => {
  mockApi({
    'GET /report/completed-work': (c) =>
      c.params.get('q') ? view({ rows: [] }) : view({ by_month: workByMonth({ ticket_count: 0 }) }),
  })
  renderApp('/work')
  const panel = await screen.findByRole('region', { name: /^Completed work by month/ })
  expect(panel).toHaveTextContent('No tickets resolved Jan–Dec 2026.')
  expect(within(panel).getByRole('link', { name: 'Import from Jira' })).toHaveAttribute('href', '/jira')
  await userEvent.type(screen.getByLabelText('Search records or people'), 'zzz')
  expect(await screen.findByText('No matches for these filters')).toBeInTheDocument()
  expect(screen.getByRole('region', { name: /^Completed work by month/ })).toHaveTextContent('14 tickets resolved')
})
