import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { LABELS, META, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const labels = {
  ...LABELS,
  ObservabilityCoverage: { not_assessed: 'Not assessed', none: 'None', basic: 'Basic', operational: 'Operational', comprehensive: 'Comprehensive' },
  DocumentationCoverage: { not_assessed: 'Not assessed', none: 'None', basic: 'Basic', operational: 'Operational', complete_and_current: 'Complete and current' },
  StaffProficiency: { not_assessed: 'Not assessed', none: 'None', learning: 'Learning', proficient: 'Proficient', expert: 'Expert' },
  SinglePointOfFailure: { not_assessed: 'Not assessed', no: 'No', yes: 'Yes' },
}

const cells = (levels: string[], counts: number[]) => levels.map((level, n) => ({ level, count: counts[n] }))
const coverage = [
  { rating: 'observability', cells: cells(['none', 'basic', 'operational', 'comprehensive', 'not_assessed'], [1, 0, 0, 0, 1]) },
  { rating: 'documentation', cells: cells(['none', 'basic', 'operational', 'complete_and_current', 'not_assessed'], [0, 1, 0, 0, 1]) },
  { rating: 'proficiency', cells: cells(['none', 'learning', 'proficient', 'expert', 'not_assessed'], [0, 0, 0, 1, 1]) },
  { rating: 'spof', cells: cells(['no', 'yes', 'not_assessed'], [0, 1, 1]) },
]
const host = {
  record_type: 'platform',
  record_id: 'sea-vm',
  display_name: 'SEA VM',
  team_id: 'ops',
  team_name: 'Ops',
  business_criticality: 'high',
  observability: 'none',
  documentation: 'basic',
  proficiency: 'expert',
  spof: 'yes',
  observability_thin: true,
  documentation_thin: true,
  assessed_at: '2026-03-01',
}
const irrd = {
  ...host,
  record_type: 'service',
  record_id: 'irrd',
  display_name: 'IRRD',
  business_criticality: 'not_assessed',
  observability: 'not_assessed',
  documentation: 'not_assessed',
  proficiency: 'not_assessed',
  spof: 'not_assessed',
  observability_thin: false,
  documentation_thin: false,
  assessed_at: null,
}
const view = (over: Record<string, unknown> = {}) => ({
  meta: META,
  kind: 'all',
  q: '',
  criticality: null,
  rating: null,
  level: null,
  sort: 'default',
  record_count: 2,
  coverage,
  page: { page: 1, page_size: 50, total: 2 },
  rows: [host, irrd],
  ...over,
})

test('Assessments sits in the Reports sidebar after Vulnerabilities (D-89), before Completed work', async () => {
  mockApi({ 'GET /labels': () => labels, 'GET /report/assessments': () => view() })
  renderApp('/assessments')
  const nav = await screen.findByRole('navigation', { name: 'Reports' })
  const names = within(nav).getAllByRole('link').map((l) => l.textContent)
  expect(names.indexOf('Vulnerabilities')).toBe(names.indexOf('Priorities') + 1)
  expect(names.indexOf('Assessments')).toBe(names.indexOf('Vulnerabilities') + 1)
  expect(names.indexOf('Completed work')).toBe(names.indexOf('Assessments') + 1)
})

test('Coverage counts link to Records filtered to the level; zeros are not links (D-82)', async () => {
  const api = mockApi({ 'GET /labels': () => labels, 'GET /report/assessments': () => view() })
  renderApp('/assessments')
  const panel = await screen.findByRole('region', { name: /^Coverage/ })
  expect(within(panel).getByLabelText('0 records, Observability: Basic')).toHaveTextContent('0')
  expect(within(panel).queryByRole('button', { name: /Observability: Basic/ })).not.toBeInTheDocument()
  const spof = within(panel).getByRole('row', { name: /Single point of failure/ })
  expect(spof).toHaveTextContent(/No.*Yes/)
  // M69: a level word or rating cut to fit keeps its full text in a focusable hover.
  expect(within(panel).getByLabelText('Complete and current')).toHaveAttribute('tabindex', '0')
  expect(within(panel).getByLabelText('Complete and current')).toHaveClass('truncate')
  expect(within(spof).getByLabelText('Single point of failure')).toHaveAttribute('tabindex', '0')
  await userEvent.click(within(panel).getByRole('button', { name: '1 record, Observability: None' }))
  await waitFor(() => {
    const last = api.find('GET', '/report/assessments').at(-1)!.params
    expect(last.get('rating')).toBe('observability')
    expect(last.get('level')).toBe('none')
  })
  expect(screen.getByRole('button', { name: /Remove filter Observability: None/ })).toBeInTheDocument()
})

test('Records: warning tone only for thin Observability and Documentation, Not assessed muted, Never, pencil to the Assessment tab', async () => {
  mockApi({ 'GET /labels': () => labels, 'GET /report/assessments': () => view() })
  renderApp('/assessments')
  const table = await screen.findByRole('table', { name: 'Assessment records' })
  const [, sea, rd] = within(table).getAllByRole('row')
  expect(within(sea).getByText('None')).toHaveClass('text-warning')
  expect(within(sea).getByText('Basic')).toHaveClass('text-warning')
  expect(within(sea).getByText('Expert')).not.toHaveClass('text-warning')
  expect(within(sea).getByText('Yes')).not.toHaveClass('text-warning')
  expect(within(rd).getAllByText('Not assessed')[0]).toHaveClass('text-text-muted')
  expect(within(rd).getByText('Never')).toBeInTheDocument()
  expect(within(rd).getByRole('link', { name: "Edit IRRD's assessment" })).toHaveAttribute(
    'href',
    '/edit/service/irrd?tab=assessment',
  )
  expect(within(sea).getByRole('link', { name: 'SEA VM' })).toHaveAttribute('href', '/platforms/sea-vm')
})

test('search, Kind, team, criticality and sort are sent to the API and removable', async () => {
  const api = mockApi({ 'GET /labels': () => labels, 'GET /report/assessments': () => view() })
  renderApp('/assessments')
  await screen.findByRole('table', { name: 'Assessment records' })
  await userEvent.click(within(screen.getByRole('group', { name: 'Kind' })).getByRole('button', { name: 'Services' }))
  await userEvent.selectOptions(screen.getByLabelText('Sort'), 'assessed')
  await userEvent.click(screen.getByRole('button', { name: /Filter/ }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Critical' }))
  await userEvent.type(screen.getByLabelText('Search records or teams'), 'ops')
  await waitFor(() => {
    const last = api.find('GET', '/report/assessments').at(-1)!.params
    expect(last.get('q')).toBe('ops')
    expect(last.get('kind')).toBe('service')
    expect(last.get('criticality')).toBe('critical')
    expect(last.get('sort')).toBe('assessed')
  })
  expect(screen.getByRole('button', { name: /Remove filter Criticality: Critical/ })).toBeInTheDocument()
})

test('empty, no matches and failed states', async () => {
  mockApi({
    'GET /labels': () => labels,
    'GET /report/assessments': (c) =>
      c.params.get('q')
        ? view({ rows: [], page: { page: 1, page_size: 50, total: 0 } })
        : view({ record_count: 0, rows: [], page: { page: 1, page_size: 50, total: 0 } }),
  })
  renderApp('/assessments')
  expect(await screen.findByText('No platforms or services yet')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open Inventory' })).toHaveAttribute('href', '/inventory')
  await userEvent.type(screen.getByLabelText('Search records or teams'), 'zzz')
  expect(await screen.findByText('No matches for these filters')).toBeInTheDocument()
})

test('a failed load offers Retry', async () => {
  mockApi({ 'GET /labels': () => labels, 'GET /report/assessments': () => ({ status: 500, body: { detail: 'boom' } }) })
  renderApp('/assessments')
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load assessments')
  expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
})
