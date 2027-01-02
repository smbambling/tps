import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, prioritiesView, renderApp, ROADMAP } from './helpers'

beforeEach(() => sessionStorage.clear())

const VM = {
  item_type: 'platform',
  item_id: 'vm1',
  display_name: 'vm1',
  business_criticality: 'critical',
  rule: 'critical_lifecycle',
  chips: [],
  oldest_end_date: null,
  oldest_months: null,
  oldest_past: false,
  why: [],
  likely_unsupported: null,
  documentation: 'Operational',
  documentation_thin: false,
  observability: null,
  assessment_short: 'Operational docs',
  fold_label: null,
  members: [],
}

/** The backend narrows (D-61); the mock answers like it: no rows once a search or rule is sent. */
const answer = (params: URLSearchParams) => {
  const q = params.get('focus_q') ?? ''
  const rule = params.get('focus_rule')
  const narrowed = q === 'nothing'
  return prioritiesView({
    focus_q: q,
    focus_rule: rule,
    focus_count: narrowed ? 0 : 1,
    focus_page: { page: 1, page_size: 5, total: narrowed ? 0 : 1 },
    focus_groups: narrowed ? [] : [{ rule: rule ?? 'critical_lifecycle', record_count: 1, rows: [VM] }],
  })
}

const last = (api: ReturnType<typeof mockApi>) => api.find('GET', '/report/priorities').at(-1)!.params

test('the search is sent debounced, shown as an active filter and kept in view state (D-61)', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => answer(c.params) })
  renderApp('/priorities?focus_page=2&focus_expanded=1')
  const search = await screen.findByRole('searchbox', { name: 'Search Where to focus' })
  await userEvent.type(search, 'centos 7.9')
  await waitFor(() => expect(last(api).get('focus_q')).toBe('centos 7.9'))
  // A change returns to page 1.
  expect(last(api).get('focus_page')).toBe('1')
  expect(screen.getByLabelText('Where to focus filters')).toHaveTextContent('Search: centos 7.9')
  expect(screen.queryByLabelText('Active filters')).toBeNull()
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({ focus_q: 'centos 7.9' })
  // The Support roadmap is untouched.
  expect(screen.getByRole('region', { name: /^Support roadmap/ })).toHaveTextContent('Services1 service')
  expect(last(api).get('roadmap_quarters')).toBeNull()
})

test('a rule chip toggles, one at a time, with its short words from the backend (D-61)', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => answer(c.params) })
  renderApp('/priorities')
  const obs = await screen.findByRole('button', { name: 'Observability' })
  const names = ['Lifecycle risk', 'Support unknown', 'Observability', 'Other upgrade work']
  for (const n of names) expect(screen.getByRole('button', { name: n })).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(obs)
  expect(last(api).get('focus_rule')).toBe('critical_observability')
  expect(obs).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByLabelText('Where to focus filters')).toHaveTextContent('Rule: Observability')
  // Group headings keep the full rule label.
  const section = screen.getByRole('region', { name: /^Where to focus/ })
  expect(await within(section).findByText('Critical with thin observability')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Lifecycle risk' }))
  expect(last(api).get('focus_rule')).toBe('critical_lifecycle')
  expect(obs).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(screen.getByRole('button', { name: 'Lifecycle risk' }))
  expect(last(api).get('focus_rule')).toBeNull()
})

test('the search and chips sit just above Where to focus, the team at the top; each Clear all clears its own', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => answer(c.params) })
  renderApp('/priorities?focus_q=rhel&focus_rule=upgrade_work&team_id=ops')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  const search = screen.getByRole('searchbox', { name: 'Search Where to focus' })
  // Between the Support roadmap and the Where to focus panel.
  const roadmap = screen.getByRole('region', { name: /^Support roadmap/ })
  expect(roadmap.compareDocumentPosition(search) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(search.compareDocumentPosition(section) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  const page = screen.getByLabelText('Active filters')
  const focusFilters = screen.getByLabelText('Where to focus filters')
  await waitFor(() => expect(page).toHaveTextContent('Team: Ops'))
  expect(page).not.toHaveTextContent('Search')
  expect(focusFilters).toHaveTextContent('Search: rhel')
  expect(focusFilters).toHaveTextContent('Rule: Other upgrade work')
  expect(focusFilters).not.toHaveTextContent('Team')
  expect(search).toHaveValue('rhel')
  await userEvent.click(within(focusFilters).getByRole('button', { name: /Clear all/ }))
  let p = last(api)
  expect([p.get('focus_q'), p.get('focus_rule'), p.get('team_id')]).toEqual([null, null, 'ops'])
  expect(search).toHaveValue('')
  await userEvent.click(within(screen.getByLabelText('Active filters')).getByRole('button', { name: /Clear all/ }))
  p = last(api)
  expect(p.get('team_id')).toBeNull()
})

test('nothing matching: the panel says so with Clear filters; the roadmap stays', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => answer(c.params) })
  renderApp('/priorities?focus_q=nothing')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(await within(section).findByText('No record matches these filters.')).toBeInTheDocument()
  expect(screen.getByRole('region', { name: /^Support roadmap/ })).toBeInTheDocument()
  await userEvent.click(within(section).getByRole('button', { name: 'Clear filters' }))
  expect(last(api).get('focus_q')).toBeNull()
  expect(await within(section).findByRole('row', { name: /^vm1/ })).toBeInTheDocument()
})

test('a link from Summary or a list page resets the search and the rule', async () => {
  sessionStorage.setItem('tps:view:priorities', JSON.stringify({ focus_q: 'rhel', focus_rule: 'upgrade_work' }))
  const api = mockApi({
    'GET /report/priorities': (c) => answer(c.params),
    'GET /report/home': () => ({ ...prioritiesView(), roadmap: ROADMAP }),
  })
  renderApp('/priorities?team_id=ops&focus_page=&focus_expanded=&focus_kind=&focus_q=&focus_rule=#where-to-focus')
  await screen.findByRole('region', { name: /^Where to focus/ })
  const p = last(api)
  expect([p.get('focus_q'), p.get('focus_rule'), p.get('team_id')]).toEqual([null, null, 'ops'])
  expect(screen.getByRole('searchbox', { name: 'Search Where to focus' })).toHaveValue('')
})

test('once expanded, Rows per page picks the backend’s page size, back to page 1, kept in view state (D-99)', async () => {
  const api = mockApi({
    'GET /report/priorities': (c) => {
      const expanded = c.params.get('focus_expanded') === 'true'
      const size = expanded ? Number(c.params.get('focus_page_size') ?? 10) : 5
      return prioritiesView({
        focus_expanded: expanded,
        focus_page_sizes: [10, 25, 50],
        focus_count: 30,
        focus_row_count: 30,
        focus_page: { page: Number(c.params.get('focus_page') ?? 1), page_size: size, total: 30 },
        focus_groups: [{ rule: 'critical_lifecycle', record_count: 30, rows: [VM] }],
      })
    },
  })
  renderApp('/priorities')
  await screen.findByRole('button', { name: 'Show all 30' })
  // Collapsed: the first five, no picker.
  expect(screen.queryByLabelText('Rows per page')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Show all 30' }))
  const pick = await screen.findByLabelText('Rows per page')
  expect(pick).toHaveValue('10')
  expect(screen.getByText('Page 1 of 3')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  await waitFor(() => expect(last(api).get('focus_page')).toBe('2'))
  await userEvent.selectOptions(pick, '25')
  await waitFor(() => expect(last(api).get('focus_page_size')).toBe('25'))
  expect(last(api).get('focus_page')).toBe('1')
  expect(await screen.findByText('Page 1 of 2')).toBeInTheDocument()
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({ focus_page_size: '25' })
})
