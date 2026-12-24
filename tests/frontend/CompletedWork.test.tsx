import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { META, mockApi, renderApp } from './helpers'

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
  driver_counts: { Security: 3 },
  instances: [],
}

test('search, sort, work type and team are sent to the API; rows show facts only', async () => {
  const api = mockApi({
    'GET /report/completed-work': () => ({ meta: META, work_type: 'all', sort: 'most_tickets', rows: [row] }),
  })
  renderApp('/work')
  expect(await screen.findByText('IRRD')).toBeInTheDocument()
  expect(screen.getByText('70% maintenance, 30% feature')).toBeInTheDocument()
  expect(screen.getByText(/Ana, Bo/)).toBeInTheDocument()

  await userEvent.selectOptions(screen.getByLabelText('Sort'), 'name')
  await userEvent.selectOptions(screen.getByLabelText('Work type'), 'maintenance_unplanned')
  await userEvent.selectOptions(screen.getByLabelText('Team'), 'ops')
  await userEvent.type(screen.getByLabelText('Search records or people'), 'ana')

  await waitFor(() => {
    const last = api.find('GET', '/report/completed-work').at(-1)!.params
    expect(last.get('q')).toBe('ana')
    expect(last.get('sort')).toBe('name')
    expect(last.get('work_type')).toBe('maintenance_unplanned')
    expect(last.get('team_id')).toBe('ops')
  })
  expect(screen.getByRole('option', { name: 'Maintenance + unplanned' })).toBeInTheDocument()
})
