import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { currentLocation, META, mockApi, prioritiesView, renderApp } from './helpers'

// D-96 (M85): the Accepted risk panel, Where to focus's chip and Accept risk…, the create steps,
// the editor and the Manage page. Every state, placement and count comes from the backend.

beforeEach(() => sessionStorage.clear())

const CENTOS = 'CentOS 7.9: Support ended (2024-06-30)'

const row = (id: string, over: Record<string, unknown> = {}) => ({
  item_type: 'platform',
  item_id: id,
  display_name: id,
  business_criticality: 'high',
  rule: 'critical_lifecycle',
  chips: [],
  oldest_end_date: '2024-06-30',
  oldest_months: 29,
  oldest_past: true,
  why: [{ code: 'support_ended', support_ends_band: 'red', count: 1, text: '1 past end', versions: [CENTOS] }],
  likely_unsupported: null,
  documentation: 'Operational',
  documentation_thin: false,
  observability: null,
  assessment_short: 'Operational docs',
  fold_label: null,
  members: [],
  acceptances: [],
  ...over,
})

const member = (id: string) => ({ item_id: id, display_name: id, oldest_end_date: '2024-06-30', oldest_months: 29, oldest_past: true })

const ROW_ACCEPTANCE = {
  acceptance_id: 'q2-centos',
  name: 'Q2 CentOS migration',
  reason: 'Waits for the RHEL 9 rollout.',
  accepted_until: '2027-06-30',
  state: 'active',
  text: 'Accepted until 2027-06-30',
  created_by: 'local',
  updated_by: 'local',
  renewals: 1,
  first_accepted: '2026-12-01',
  record_ids: ['cent-a'],
  covered: ['CentOS 7.9 (accepted while Ends soon)'],
  others: ['CentOS 7.9 on cent-b'],
}

const PANEL = {
  columns: [
    { key: 'ended', label: 'Ended' },
    { key: '2026-Q4', label: 'Q4' },
    { key: '2027-Q1', label: 'Q1 2027' },
    { key: '2027-Q2', label: 'Q2 2027' },
    { key: '2027-Q3', label: 'Q3 2027' },
    { key: 'later', label: '2028+' },
  ],
  rows: [
    { acceptance_id: 'old-bind', name: 'Old BIND', accepted_until: '2026-11-30', state: 'ended', column_key: 'ended', text: 'Acceptance ended 2026-11-30', present_count: 1, record_count: 1 },
    { acceptance_id: 'q2-centos', name: 'Q2 CentOS migration', accepted_until: '2027-06-30', state: 'active', column_key: '2027-Q2', text: 'Accepted until 2027-06-30', present_count: 5, record_count: 5 },
  ],
  active_count: 1,
  ended_count: 1,
}

function focus(rows: unknown[], panel: unknown = PANEL) {
  return prioritiesView({
    focus_count: rows.length,
    focus_page: { page: 1, page_size: 5, total: rows.length },
    focus_groups: [{ rule: 'critical_lifecycle', record_count: rows.length, rows }],
    accepted_risk: panel,
  })
}

test('Priorities: the Accepted risk panel sits between the Support roadmap and Where to focus, Ended first, rows open the editor', async () => {
  mockApi({ 'GET /report/priorities': () => focus([row('cent-a')]) })
  renderApp('/priorities')
  const panel = await screen.findByRole('region', { name: /^Accepted risk/ })
  const order = [...document.querySelectorAll('section[aria-labelledby]')].map((s) => s.getAttribute('aria-labelledby'))
  expect(order.indexOf('accepted-risk')).toBe(order.indexOf('support-roadmap') + 1)
  expect(order.indexOf('where-to-focus')).toBe(order.indexOf('accepted-risk') + 1)
  expect(panel).toHaveTextContent('1 active, 1 ended')
  const heads = within(panel).getAllByRole('columnheader').map((h) => h.textContent)
  expect(heads.slice(0, 3)).toEqual(['Acceptance', 'Ended', 'Q4'])
  const rows = within(panel).getAllByRole('row').slice(1)
  expect(rows[0]).toHaveTextContent('Old BIND')
  expect(within(rows[0]).getByRole('link', { name: 'Old BIND' })).toHaveAttribute('href', '/acceptances/old-bind')
  // Placed in its column by the backend; the chip's hover gives the full text.
  const cells = within(rows[1]).getAllByRole('cell')
  expect(cells[3]).toHaveTextContent('Jun 30')
  expect(within(rows[1]).getByLabelText('Q2 CentOS migration: Accepted until 2027-06-30, 5 findings on 5 records')).toBeInTheDocument()
  // Ended: the warning tone and the triangle, never colour alone.
  const ended = within(rows[0]).getByLabelText(/^Old BIND: Acceptance ended 2026-11-30/)
  expect(ended).toHaveClass('text-warning')
  expect(ended.querySelector('[data-shape="triangle"]')).not.toBeNull()
})

test('the Accepted risk panel says so when nothing is accepted', async () => {
  mockApi({ 'GET /report/priorities': () => focus([row('cent-a')], { ...PANEL, rows: [], active_count: 0, ended_count: 0 }) })
  renderApp('/priorities')
  const panel = await screen.findByRole('region', { name: /^Accepted risk/ })
  expect(panel).toHaveTextContent("No risk accepted. Accept risk from a row's menu in Where to focus")
  expect(within(panel).queryByRole('table')).toBeNull()
})

test('Where to focus: a covered row keeps its place and adds the chip, its hover naming the acceptance', async () => {
  const ended = { ...ROW_ACCEPTANCE, acceptance_id: 'old', name: 'Old', state: 'ended', text: 'Acceptance ended 2026-11-30', renewals: 0 }
  mockApi({ 'GET /report/priorities': () => focus([row('cent-a', { acceptances: [ROW_ACCEPTANCE] }), row('cent-b', { acceptances: [ended] })]) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  const a = within(section).getByRole('row', { name: /^cent-a/ })
  const chip = within(a).getByRole('link', { name: /^Accepted until 2027-06-30\./ })
  expect(chip).toHaveAttribute('href', '/acceptances/q2-centos')
  expect(chip.getAttribute('aria-label')).toContain('Q2 CentOS migration: Waits for the RHEL 9 rollout.')
  expect(chip.getAttribute('aria-label')).toContain('Renewed 1 time, first accepted 2026-12-01.')
  expect(chip.getAttribute('aria-label')).toContain('Covers here: CentOS 7.9 (accepted while Ends soon).')
  expect(chip.getAttribute('aria-label')).toContain('Also covers: CentOS 7.9 on cent-b.')
  // The count stays: an acceptance never changes a row's counts.
  expect(a).toHaveTextContent('1 past end')
  const b = within(section).getByRole('row', { name: /^cent-b/ })
  const endedChip = within(b).getByRole('link', { name: /^Acceptance ended 2026-11-30\./ })
  expect(endedChip).toHaveClass('text-warning')
  expect(endedChip.querySelector('[data-shape="triangle"]')).not.toBeNull()
})

test("Accept risk… in a row's menu opens the create steps; a folded row offers all its platforms, then each", async () => {
  const fold = row('m1', { fold_label: 'CentOS 7.9', members: [member('m1'), member('m2')] })
  mockApi({ 'GET /report/priorities': () => focus([row('cent-a'), fold]) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  await userEvent.click(within(section).getByRole('button', { name: 'Actions for cent-a' }))
  await userEvent.click(await screen.findByRole('menuitem', { name: 'Accept risk…' }))
  await waitFor(() => expect(currentLocation).toBe('/acceptances/new?record=platform%3Acent-a'))
})

test('a folded row offers its members', async () => {
  const fold = row('m1', { fold_label: 'CentOS 7.9', members: [member('m1'), member('m2')] })
  mockApi({ 'GET /report/priorities': () => focus([fold]) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  await userEvent.click(within(section).getByRole('button', { name: 'Actions for CentOS 7.9' }))
  expect(await screen.findByRole('menuitem', { name: 'Accept risk on m2…' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('menuitem', { name: 'Accept risk on 2 platforms…' }))
  await waitFor(() => expect(currentLocation).toBe('/acceptances/new?record=platform%3Am1&record=platform%3Am2'))
})

// --- Create steps ---

const finding = (record: string, over: Record<string, unknown> = {}) => ({
  key: { record_kind: 'platform', record_id: record, finding_type: 'support', product_id: 'centos', line: '7' },
  code: 'support_ended',
  record_name: record.toUpperCase(),
  team_id: 'ops',
  label: 'CentOS 7.9',
  text: `CentOS 7.9 on ${record.toUpperCase()}: Support ended (2024-06-30)`,
  support_ends_band: 'red',
  support_end_date: '2024-06-30',
  accepted_by: [],
  ...over,
})

const preview = (impacts: unknown[] = []) => ({
  target_type: 'risk_acceptance',
  target_id: 'q2-centos',
  operation: 'upsert',
  base_revision: 0,
  diffs: [{ path: 'name', change_type: 'added', old_value: null, new_value: 'Q2 CentOS migration' }],
  impacts,
})

test('create steps: findings pre-ticked from where it started, then name, reason and end date, then the preview and save', async () => {
  const api = mockApi({
    'GET /acceptances/findings': () => ({
      meta: META,
      findings: [finding('m1'), finding('m2'), finding('m3', { accepted_by: ['Old'] })],
      unknown: [],
    }),
    'GET /ids/suggest': () => ({ id: 'q2-centos' }),
    'GET /acceptances': () => ({ meta: META, q: '', state: null, team_id: null, total: 0, states: [], items: [] }),
    'POST /changes/preview': () => preview(),
    'POST /changes/save': () => ({ target_type: 'risk_acceptance', target_id: 'q2-centos', operation: 'upsert', revision: 1, preview: preview() }),
    'GET /acceptances/q2-centos': () => ({ status: 404, body: { detail: 'not found' } }),
  })
  renderApp('/acceptances/new?record=platform:m1&record=platform:m2&record=platform:m3')
  const table = await screen.findByRole('table', { name: 'Findings to accept' })
  expect(api.find('GET', '/acceptances/findings')[0].params.getAll('record')).toEqual(['platform:m1', 'platform:m2', 'platform:m3'])
  expect(within(table).getByRole('checkbox', { name: 'Accept CentOS 7.9 on M1' })).toBeChecked()
  // One another acceptance covers is left to tick, and says so.
  expect(within(table).getByRole('checkbox', { name: 'Accept CentOS 7.9 on M3' })).not.toBeChecked()
  expect(table).toHaveTextContent('Also accepted by Old')
  expect(screen.getByText(/of 3 findings ticked/)).toHaveTextContent('2 of 3 findings ticked')
  await userEvent.click(within(table).getByRole('checkbox', { name: 'Select all findings' }))
  expect(within(table).getByRole('checkbox', { name: 'Accept CentOS 7.9 on M3' })).toBeChecked()

  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Fill in Name, Reason, Accepted until, ID first.')
  await userEvent.type(screen.getByLabelText('Name'), 'Q2 CentOS migration')
  await userEvent.type(screen.getByLabelText('Reason'), 'Waits for the RHEL 9 rollout.')
  await userEvent.type(screen.getByLabelText('Accepted until'), '2027-06-30')
  await waitFor(() => expect(screen.getByLabelText('ID')).toHaveValue('q2-centos'))
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  expect(await screen.findByRole('region', { name: 'Changes' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Create' }))
  await waitFor(() => expect(api.find('POST', '/changes/save')).toHaveLength(1))
  const req = api.find('POST', '/changes/save')[0].body as { target_type: string; base_revision: number; payload: { findings: unknown[]; accepted_until: string } }
  expect(req.target_type).toBe('risk_acceptance')
  expect(req.base_revision).toBe(0)
  expect(req.payload.accepted_until).toBe('2027-06-30')
  expect(req.payload.findings).toHaveLength(3)
  await waitFor(() => expect(currentLocation).toBe('/acceptances/q2-centos'))
})

test('a blocking preview (end date not after the assessment date) cannot be created', async () => {
  const api = mockApi({
    'GET /acceptances/findings': () => ({ meta: META, findings: [finding('m1')], unknown: ['platform:gone'] }),
    'GET /ids/suggest': () => ({ id: 'x' }),
    'GET /acceptances': () => ({ meta: META, q: '', state: null, team_id: null, total: 0, states: [], items: [] }),
    'POST /changes/preview': () =>
      preview([{ code: 'accepted_until_not_after', severity: 'blocking', message: 'The end date must be after the assessment date 2026-12-24.', affected_ids: [] }]),
  })
  renderApp('/acceptances/new?record=platform:m1&record=platform:gone')
  expect(await screen.findByText(/Not in the report/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Name, reason and end date' }))
  await userEvent.type(screen.getByLabelText('Name'), 'X')
  await userEvent.type(screen.getByLabelText('Reason'), 'Y')
  await userEvent.type(screen.getByLabelText('Accepted until'), '2026-01-01')
  await waitFor(() => expect(screen.getByLabelText('ID')).toHaveValue('x'))
  await userEvent.click(screen.getByRole('button', { name: 'Create now' }))
  expect(await screen.findByText(/The end date must be after the assessment date/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Create now' }))
  expect(api.find('POST', '/changes/save')).toHaveLength(0)
})

test('with no record to start from, the steps say where to begin', async () => {
  mockApi({})
  renderApp('/acceptances/new')
  expect(await screen.findByText('Start from a finding')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open Priorities' })).toHaveAttribute('href', '/priorities?team_id=#accepted-risk')
})

// --- Editor ---

const DETAIL = {
  meta: META,
  acceptance_id: 'q2-centos',
  name: 'Q2 CentOS migration',
  reason: 'Waits for the RHEL 9 rollout.',
  accepted_until: '2027-06-30',
  state: 'active',
  text: 'Accepted until 2027-06-30',
  finding_count: 2,
  present_count: 1,
  no_longer_needed_count: 1,
  record_count: 1,
  team_ids: ['ops'],
  renewals: 2,
  first_accepted: '2026-12-01',
  created_by: 'local',
  updated_by: 'local',
  updated_at: '2026-12-20T10:00:00Z',
  revision: 3,
  findings: [
    { key: finding('m1').key, record_name: 'M1', label: 'CentOS 7.9', present: true, code: 'support_ended', accepted_as: 'support_ends_soon', text: 'CentOS 7.9 on M1: Support ended (2024-06-30)', accepted_while: 'accepted while Ends soon' },
    { key: finding('m2').key, record_name: 'M2', label: 'CentOS 7.9', present: false, code: null, accepted_as: 'support_ended', text: 'CentOS 7.9 on M2: No longer needed', accepted_while: null },
  ],
  history: [
    { revision: 2, accepted_until: '2027-03-31', reason: 'First pass.', findings: ['CentOS 7.9 on M1', 'CentOS 7.9 on M2'], saved_by: 'local', saved_at: '2026-12-10T09:00:00Z' },
  ],
}

function editorApi(save: () => unknown = () => ({ status: 409, body: { detail: { message: 'This record changed. Reload it.' } } })) {
  return mockApi({
    'GET /acceptances/q2-centos': () => DETAIL,
    'GET /acceptances/findings': () => ({ meta: META, findings: [finding('m1'), finding('m1', { key: { ...finding('m1').key, product_id: 'docker', line: '26' }, label: 'Docker 26.1', text: 'Docker 26.1 on M1: Support ended (2025-02-17)' })], unknown: [] }),
    'GET /acceptances': () => ({ meta: META, q: '', state: null, team_id: null, total: 1, states: [], items: [DETAIL] }),
    'POST /changes/preview': () => ({ ...preview(), base_revision: 3, diffs: [{ path: 'accepted_until', change_type: 'modified', old_value: '2027-06-30', new_value: '2027-09-30' }] }),
    'POST /changes/save': save,
  })
}

test('the editor: Details with the state and renewals, a 409 reads "This record changed. Reload it."', async () => {
  const api = editorApi()
  renderApp('/acceptances/q2-centos')
  expect(await screen.findByRole('heading', { name: 'Q2 CentOS migration' })).toBeInTheDocument()
  expect(screen.getByText('Renewed 2 times, first accepted 2026-12-01')).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'History' })).toBeInTheDocument()
  expect(screen.getByLabelText('ID')).toBeDisabled()
  const until = screen.getByLabelText('Accepted until')
  await userEvent.clear(until)
  await userEvent.type(until, '2027-09-30')
  expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('This record changed. Reload it.')
  expect(within(alert).getByRole('button', { name: 'Reload' })).toHaveFocus()
  const body = api.find('POST', '/changes/save')[0].body as { base_revision: number; target_type: string }
  expect(body).toMatchObject({ base_revision: 3, target_type: 'risk_acceptance' })
})

test("the editor's Findings tab keeps No longer needed ones and offers the covered records' other findings; History lists earlier versions", async () => {
  editorApi()
  renderApp('/acceptances/q2-centos?tab=findings')
  const table = await screen.findByRole('table', { name: 'Findings to accept' })
  expect(within(table).getByRole('checkbox', { name: 'Accept CentOS 7.9 on M1' })).toBeChecked()
  expect(table).toHaveTextContent('accepted while Ends soon')
  expect(within(table).getByRole('checkbox', { name: 'Accept CentOS 7.9 on M2' })).toBeChecked()
  expect(table).toHaveTextContent('CentOS 7.9 on M2: No longer needed')
  const docker = await within(table).findByRole('checkbox', { name: 'Accept Docker 26.1 on M1' })
  expect(docker).not.toBeChecked()
  expect(table).toHaveTextContent('Not covered')

  await userEvent.click(screen.getByRole('tab', { name: 'History' }))
  const history = await screen.findByRole('table', { name: 'History' })
  expect(history).toHaveTextContent('2027-03-31')
  expect(history).toHaveTextContent('First pass.')
})

test('removal is under More actions and previews first', async () => {
  const api = editorApi()
  renderApp('/acceptances/q2-centos')
  await screen.findByRole('heading', { name: 'Q2 CentOS migration' })
  await userEvent.click(screen.getByRole('button', { name: 'More actions' }))
  await userEvent.click(await screen.findByRole('menuitem', { name: 'Remove…' }))
  expect(await screen.findByRole('alertdialog')).toHaveTextContent('Remove Q2 CentOS migration?')
  await waitFor(() => expect(api.find('POST', '/changes/preview').some((c) => (c.body as { operation: string }).operation === 'remove')).toBe(true))
})

// --- Manage ---

const SUMMARY = { ...DETAIL, meta: undefined }

test('Risk acceptances lists every acceptance with search, State and team in the view state and URL', async () => {
  const api = mockApi({
    'GET /acceptances': (c) => ({
      meta: META,
      q: c.params.get('q') ?? '',
      state: c.params.get('state'),
      team_id: null,
      total: 2,
      states: [
        { state: 'active', count: 1 },
        { state: 'ended', count: 1 },
        { state: 'closed', count: 0 },
      ],
      items: c.params.get('state') === 'closed' ? [] : [SUMMARY],
    }),
  })
  renderApp('/acceptances')
  const link = await screen.findByRole('link', { name: 'Q2 CentOS migration' })
  expect(link).toHaveAttribute('href', '/acceptances/q2-centos')
  expect(screen.getByRole('navigation', { name: 'Manage' })).toHaveTextContent('Risk acceptances')
  const row = link.closest('tr')!
  expect(row).toHaveTextContent('1 finding on 1 record, 1 no longer needed')
  expect(row).toHaveTextContent('Ops')
  const group = screen.getByRole('group', { name: 'State' })
  await userEvent.click(within(group).getByRole('button', { name: /^Ended/ }))
  await waitFor(() => expect(api.find('GET', '/acceptances').at(-1)!.params.get('state')).toBe('ended'))
  expect(JSON.parse(sessionStorage.getItem('tps:view:acceptances')!)).toMatchObject({ state: 'ended' })
  expect(currentLocation).toContain('state=ended')
  await userEvent.click(within(group).getByRole('button', { name: /^Closed/ }))
  expect(await screen.findByText('No matches for these filters')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  await waitFor(() => expect(api.find('GET', '/acceptances').at(-1)!.params.get('state')).toBeNull())
})

test('Risk acceptances: nothing yet, and a failed load with Retry', async () => {
  mockApi({ 'GET /acceptances': () => ({ meta: META, q: '', state: null, team_id: null, total: 0, states: [], items: [] }) })
  const { unmount } = renderApp('/acceptances')
  expect(await screen.findByText('No risk acceptances yet')).toBeInTheDocument()
  unmount()
  mockApi({ 'GET /acceptances': () => ({ status: 500, body: { detail: 'boom' } }) })
  renderApp('/acceptances')
  expect(await screen.findByText('Could not load risk acceptances', {}, { timeout: 4000 })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
})

test('a Software filter pre-ticks its product only; Tick only chips tick one product and line', async () => {
  const docker = (r: string) =>
    finding(r, { key: { ...finding(r).key, product_id: 'docker', line: '26' }, label: 'Docker 26.1', text: `Docker 26.1 on ${r.toUpperCase()}: Support ended (2025-02-17)` })
  mockApi({
    'GET /acceptances/findings': () => ({ meta: META, findings: [finding('m1'), docker('m1'), finding('m2'), docker('m2')], unknown: [] }),
    'GET /acceptances': () => ({ meta: META, q: '', state: null, team_id: null, total: 0, states: [], items: [] }),
  })
  renderApp('/acceptances/new?record=platform:m1&record=platform:m2&product=centos')
  const table = await screen.findByRole('table', { name: 'Findings to accept' })
  expect(within(table).getByRole('checkbox', { name: 'Accept CentOS 7.9 on M1' })).toBeChecked()
  expect(within(table).getByRole('checkbox', { name: 'Accept Docker 26.1 on M1' })).not.toBeChecked()
  const only = screen.getByRole('group', { name: 'Tick only' })
  expect(within(only).getByRole('button', { name: /^CentOS 7\.9/ })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(within(only).getByRole('button', { name: /^Docker 26\.1/ }))
  expect(within(table).getByRole('checkbox', { name: 'Accept Docker 26.1 on M2' })).toBeChecked()
  expect(within(table).getByRole('checkbox', { name: 'Accept CentOS 7.9 on M2' })).not.toBeChecked()
})
