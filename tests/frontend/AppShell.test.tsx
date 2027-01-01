import { screen, waitFor } from '@testing-library/react'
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

test('rebuild calls the API and keeps the section and filters', async () => {
  const api = mockApi({
    'GET /report/overview/services': () => ({ ...empty, service_rollup: ROLLUP }),
    'POST /report/rebuild': () => META,
  })
  renderApp('/services?team_id=ops')
  await screen.findByText('No matches for these filters')
  const before = api.find('GET', '/report/overview/services').length

  await userEvent.click(screen.getByRole('button', { name: 'Evidence status' }))
  await userEvent.click(await screen.findByRole('button', { name: /rebuild report/i }))

  await waitFor(() => expect(api.find('POST', '/report/rebuild')).toHaveLength(1))
  await waitFor(() => expect(api.find('GET', '/report/overview/services').length).toBeGreaterThan(before))
  expect(currentLocation).toBe('/services?team_id=ops')
  expect(api.find('GET', '/report/overview/services').at(-1)!.params.get('team_id')).toBe('ops')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
})

test('the sidebar shows the TPS wordmark and what it stands for', async () => {
  mockApi({ 'GET /report/overview/services': () => ({ ...empty, service_rollup: ROLLUP }) })
  renderApp('/services')
  // "TPS" semibold over the full name, which reads as one phrase over its two lines.
  const mark = await screen.findByText((_, el) => el?.tagName === 'P' && el.textContent === 'TPSTechnology Portfolio& Strategy')
  expect([...mark.querySelectorAll('.font-semibold')].map((e) => e.textContent)).toEqual(['TPS'])
  expect(mark.querySelector('.text-text-muted')?.textContent).toBe('Technology Portfolio& Strategy')
})
