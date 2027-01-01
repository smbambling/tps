import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { META, mockApi, prioritiesView, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const chip = (label: string, text: string, over: Record<string, unknown> = {}) => ({
  installation_id: label.toLowerCase().replace(/\W+/g, '-'),
  label,
  support_ends_band: 'red',
  support_end_date: '2024-06-30',
  text,
  ...over,
})

const CENTOS = 'CentOS 7.9: Support ended (2024-06-30)'
const DOCKER = 'Docker 26.1.4: Support ended (2025-02-17)'
const PG = 'PostgreSQL 9.0.1: Support ended (2015-10-08) on IRRd IAD, IRRd SEA'

const row = (id: string, over: Record<string, unknown> = {}) => ({
  item_type: 'platform',
  item_id: id,
  display_name: id,
  business_criticality: 'high',
  rule: 'critical_lifecycle',
  chips: [chip('CentOS 7.9', CENTOS), chip('Docker 26.1', DOCKER, { support_end_date: '2025-02-17' })],
  oldest_end_date: '2024-06-30',
  oldest_months: 29,
  oldest_past: true,
  why: [{ code: 'support_ended', support_ends_band: 'red', count: 2, text: '2 past end', versions: [CENTOS, DOCKER] }],
  likely_unsupported: null,
  documentation: 'Operational',
  documentation_thin: false,
  observability: null,
  assessment_short: 'Operational docs',
  fold_label: null,
  members: [],
  ...over,
})

const LIFECYCLE = Array.from({ length: 11 }, (_, n) => row(`vm${String(n + 1).padStart(2, '0')}`))
const IRRD = row('IRRd', {
  item_type: 'service',
  chips: [chip('PostgreSQL 9.0', PG)],
  why: [
    { code: 'support_ended', support_ends_band: 'red', count: 1, text: '1 past end', versions: [PG] },
    { code: 'support_ends_soon', support_ends_band: 'amber', count: 1, text: '1 ends soon', versions: ['Python 3.11: Support ends within 6 months (2027-04-01)'] },
  ],
  oldest_end_date: '2015-10-08',
  oldest_months: 134,
})
const LINE = 'IRRd 4.2.7: no 4.2 release in 14 months, newest 4.5'
const IRRD_TAGGED = {
  ...IRRD,
  likely_unsupported: { count: 1, text: '1 likely unsupported version', versions: [LINE] },
  documentation: 'Basic',
  documentation_thin: true,
  observability: 'Basic (up/down)',
  assessment_short: 'Basic obs., Basic docs',
}
const RRDP = row('RRDP', {
  item_type: 'service',
  business_criticality: 'critical',
  rule: 'critical_observability',
  chips: [],
  why: [],
  oldest_end_date: null,
  oldest_months: null,
  oldest_past: false,
  observability: 'None',
  documentation: 'Not assessed',
  assessment_short: 'No obs., Docs not assessed',
})

/** The backend groups (every rule on view, D-58), cuts to five and pages; the mock answers like it. */
function priorities(params: URLSearchParams) {
  const expanded = params.get('focus_expanded') === 'true'
  const page = expanded ? Number(params.get('focus_page') ?? 1) : 1
  const records = [IRRD_TAGGED, ...LIFECYCLE]
  const lifecycle = expanded ? (page === 1 ? records.slice(0, 10) : records.slice(10)) : records.slice(0, 5)
  const groups = [{ rule: 'critical_lifecycle', record_count: 12, rows: lifecycle }]
  if (page === 2) groups.push({ rule: 'critical_observability', record_count: 1, rows: [RRDP] })
  return prioritiesView({
    meta: { ...META, teams: [{ team_id: 'ops', display_name: 'Ops' }] },
    focus_expanded: expanded,
    focus_count: 13,
    focus_page: { page, page_size: expanded ? 10 : 5, total: 13 },
    focus_groups: groups,
  })
}

test('Priorities lists the first five records grouped by rule, with Why, Oldest and record counts (D-51, D-53)', async () => {
  mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Priorities')
  expect(document.title).toBe('Priorities | TPS')
  expect(screen.getByRole('heading', { name: /^Where to focus/ })).toHaveTextContent('13 records, most critical first')
  // The rule is a group heading with its count, never repeated per row.
  const group = (await within(section).findByText('Critical with lifecycle risk')).closest('th')!
  expect(group).toHaveAttribute('scope', 'colgroup')
  expect(group).toHaveTextContent('12 records')
  // D-60, D-63: Documentation replaces SPOF (Assessment is the narrow cell); no Software chips column (D-53).
  const head = within(section).getAllByRole('columnheader').map((h) => h.textContent)
  expect(head.slice(0, 8)).toEqual(['Record', 'Criticality', 'Support', 'CVEs', 'Documentation', 'Observability', 'Assessment', 'Oldest'])
  expect(within(section).queryByRole('columnheader', { name: /SPOF/ })).toBeNull()
  expect(within(section).queryByRole('columnheader', { name: 'Software' })).toBeNull()
  expect(within(section).getAllByRole('row', { name: /^(vm\d+|IRRd)/ })).toHaveLength(5)
  // A Why count's accessible name is the versions; it is focusable.
  const why = within(section).getByLabelText(PG)
  expect(why).toHaveTextContent('1 past end')
  expect(why).toHaveAttribute('tabindex', '0')
  expect(within(section).getByText('1 ends soon')).toBeInTheDocument()
  expect(within(section).getAllByLabelText(`${CENTOS}; ${DOCKER}`)).toHaveLength(4)
  // Oldest wraps between the month and its age (M45), so match the whole visible text.
  expect(within(section).getAllByText((_, el) => el?.getAttribute('aria-hidden') === 'true' && el.textContent === 'Jun 2024, 29 mo')).toHaveLength(4)
  expect(section).toHaveTextContent('Showing the 5 most critical of 13 records')
  expect(within(section).queryByRole('navigation', { name: 'Pagination' })).toBeNull()
})

test('Show all pages at ten; groups are on view without a toggle (D-58), no Jira rule (D-59); kept in view state', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  await userEvent.click(within(section).getByRole('button', { name: 'Show all 13' }))
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('focus_expanded')).toBe('true')
  expect(await within(section).findAllByRole('row', { name: /^(vm\d+|IRRd)/ })).toHaveLength(10)
  expect(within(section).queryByRole('checkbox')).toBeNull()
  expect(within(section).queryByText(/Show other rules/)).toBeNull()
  expect(section).not.toHaveTextContent(/Heavy Jira activity|Tickets:/)

  await userEvent.click(within(section).getByRole('button', { name: 'Next' }))
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('focus_page')).toBe('2')
  const heading = await within(section).findByText('Critical with thin observability', { selector: 'th *, th' })
  expect(heading.closest('th')).toHaveTextContent('1 record')
  // An observability row (D-60, D-63): Support empty, Documentation always, Observability cited; Oldest None.
  const rrdp = within(section).getByRole('row', { name: /RRDP/ })
  const cells = within(rrdp).getAllByRole('cell')
  expect(cells.map((c) => c.textContent)).toEqual(['Critical', '—None', '—', 'Not assessed', 'None', 'No obs., Docs not assessed', 'None', ''])
  expect(within(rrdp).getByLabelText('Not assessed')).toHaveClass('text-text-muted')
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({
    focus_page: '2',
    focus_expanded: '1',
  })

  await userEvent.click(within(section).getByRole('button', { name: 'Show the first 5' }))
  const last = api.find('GET', '/report/priorities').at(-1)!.params
  expect([last.get('focus_expanded'), last.get('focus_page')]).toEqual([null, '1'])
})

test('Kind narrows Where to focus in the backend, keeps the order, and is kept in view state and the URL (D-54)', async () => {
  // The backend applies Kind before counting and paging; the mock answers like it.
  const api = mockApi({
    'GET /report/priorities': (c) =>
      c.params.get('focus_kind') === 'service'
        ? prioritiesView({
            focus_kind: 'service',
            focus_count: 1,
            focus_page: { page: 1, page_size: 5, total: 1 },
            focus_groups: [{ rule: 'critical_lifecycle', record_count: 1, rows: [IRRD] }],
          })
        : priorities(c.params),
  })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  const kind = within(section).getByRole('group', { name: 'Kind' })
  expect(within(kind).getAllByRole('button').map((b) => b.textContent)).toEqual(['All', 'Platforms', 'Services'])
  expect(within(kind).getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true')
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('focus_kind')).toBeNull()
  await userEvent.click(within(section).getByRole('button', { name: 'Show all 13' }))
  await within(section).findAllByRole('row', { name: /^(vm\d+|IRRd)/ })
  await userEvent.click(within(kind).getByRole('button', { name: 'Services' }))
  const last = api.find('GET', '/report/priorities').at(-1)!.params
  expect([last.get('focus_kind'), last.get('focus_page')]).toEqual(['service', '1'])
  expect(await within(section).findByRole('heading', { name: /1 record, most critical first/ })).toBeInTheDocument()
  expect(within(section).getAllByRole('row', { name: /^(vm\d+|IRRd)/ }).map((r) => r.textContent?.slice(0, 4))).toEqual(['IRRd'])
  expect(within(section).queryByRole('button', { name: /Show all/ })).toBeNull()
  expect(within(kind).getByRole('button', { name: 'Services' })).toHaveAttribute('aria-pressed', 'true')
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({ focus_kind: 'service' })
  // A link from Summary or a list page counts every kind: it resets Kind.
  await userEvent.click(within(kind).getByRole('button', { name: 'All' }))
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('focus_kind')).toBeNull()
})

test('Kind from the URL; an empty Kind says which kind has nothing', async () => {
  mockApi({ 'GET /report/priorities': (c) => prioritiesView({ focus_kind: c.params.get('focus_kind') ?? 'all' }) })
  renderApp('/priorities?focus_kind=platform')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(within(section).getByRole('button', { name: 'Platforms' })).toHaveAttribute('aria-pressed', 'true')
  expect(within(section).getByText('No platform matches a rule.')).toBeInTheDocument()
})

test('Where to focus says why it is empty', async () => {
  mockApi({ 'GET /report/priorities': () => prioritiesView() })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(within(section).getByText('No record matches a rule.')).toBeInTheDocument()
  expect(within(section).queryByRole('button', { name: /Show all/ })).toBeNull()
})

test('the data gaps line counts Missing data for the team, links to it and hides at 0 (D-53)', async () => {
  mockApi({ 'GET /report/priorities': () => prioritiesView() })
  const { unmount } = renderApp('/priorities')
  const fix = await screen.findByRole('link', { name: 'Fix on Missing data' })
  expect(fix).toHaveAttribute('href', '/missing-data')
  const line = fix.parentElement!
  expect(line).toHaveTextContent(
    '15 data gaps weaken this page: 4 versions without support dates, 2 records with criticality Not assessed, 9 critical records with other assessment gaps.Fix on Missing data',
  )
  expect(within(line).queryByRole('link', { name: /not checked/ })).toBeNull()
  // The line comes before Where to focus.
  const section = screen.getByRole('region', { name: /^Where to focus/ })
  expect(line.compareDocumentPosition(section) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  unmount()
  const none = { support_dates: 0, criticality: 0, other_dimensions: 0, jira_component: 0, total: 0 }
  mockApi({ 'GET /report/priorities': () => prioritiesView({ gaps: none }) })
  renderApp('/priorities')
  await screen.findByRole('region', { name: /^Where to focus/ })
  expect(screen.queryByText(/data gaps/)).toBeNull()
  expect(screen.queryByRole('link', { name: 'Fix on Missing data' })).toBeNull()
})

test('Priorities filters by team only, its own view state; changing it returns to the first focus page', async () => {
  sessionStorage.setItem('tps:view:priorities', JSON.stringify({ focus_page: '2', focus_expanded: '1' }))
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'net' }))
  const api = mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities')
  await screen.findByRole('region', { name: /^Where to focus/ })
  // Summary's team is its own (D-53).
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('team_id')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  const last = api.find('GET', '/report/priorities').at(-1)!.params
  expect([last.get('team_id'), last.get('focus_page')]).toEqual(['ops', '1'])
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
  expect(JSON.parse(sessionStorage.getItem('tps:view:summary')!)).toEqual({ team_id: 'net' })
})

test('a link from a list page or By team sets Priorities to its team, with the records it counted', async () => {
  sessionStorage.setItem('tps:view:priorities', JSON.stringify({ focus_all: '1', focus_page: '2', focus_expanded: '1', focus_kind: 'service' }))
  const api = mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities?team_id=ops&focus_page=&focus_expanded=&focus_kind=&focus_q=&focus_rule=#where-to-focus')
  await screen.findByRole('region', { name: /^Where to focus/ })
  const last = api.find('GET', '/report/priorities').at(-1)!.params
  expect([last.get('team_id'), last.get('focus_page')]).toEqual(['ops', '1'])
  expect(last.get('focus_all')).toBeNull()
  expect(last.get('focus_expanded')).toBeNull()
  expect(last.get('focus_kind')).toBeNull()
})

test('an old URL with focus_all loads and the parameter is never sent (D-58)', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities?focus_all=1')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(within(section).getAllByRole('row', { name: /^(vm\d+|IRRd)/ })).toHaveLength(5)
  expect(api.find('GET', '/report/priorities').every((c) => c.params.get('focus_all') === null)).toBe(true)
  expect(within(section).queryByRole('checkbox')).toBeNull()
})

const member = (id: string, oldest = '2024-06-30', months = 29) => ({
  item_id: id,
  display_name: id,
  oldest_end_date: oldest,
  oldest_months: months,
  oldest_past: true,
})
const fold = (ids: string[], fold_label: string) =>
  row(ids[0], { fold_label, members: ids.map((id, n) => (n === 2 ? member(id, '2023-01-31', 46) : member(id))) })
const IRRD_FLEET = fold(['irrd-sjc', 'irrd.iad', 'irrd.sea'], 'CentOS 7.9, Docker 26.1')
const PROM_FLEET = fold(['prom1.iad', 'prom1.sea', 'prom1.sjc'], 'CentOS 7.9, K3s 1.31')

/** D-57: 6 rows for 12 records; the first five rows hold 9 records. */
function folded() {
  return prioritiesView({
    focus_count: 12,
    focus_row_count: 6,
    focus_page: { page: 1, page_size: 5, total: 6 },
    focus_groups: [{ rule: 'critical_lifecycle', record_count: 12, rows: [IRRD_FLEET, PROM_FLEET, ...LIFECYCLE.slice(0, 3)] }],
  })
}

test('platforms alike share a row titled by the versions they share, "N platforms" naming them, and a footer in rows and records (D-57)', async () => {
  mockApi({ 'GET /report/priorities': () => folded() })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(screen.getByRole('heading', { name: /^Where to focus/ })).toHaveTextContent('12 records, most critical first')
  const fleet = within(section).getByRole('row', { name: /^CentOS 7\.9, Docker 26\.1/ })
  // No one platform names the row, and nothing in its Record cell links to one of them.
  expect(within(fleet).queryByRole('link')).toBeNull()
  expect(fleet).not.toHaveTextContent('irrd-sjc')
  const names = within(fleet).getByLabelText('irrd-sjc, irrd.iad, irrd.sea')
  expect(names).toHaveTextContent('3 platforms')
  expect(names).toHaveAttribute('tabindex', '0')
  // The Why count is per record, the same for every member.
  expect(within(fleet).getByText('2 past end')).toBeInTheDocument()
  // One record keeps its kind line and no chevron (its only button is the ⋯ menu, D-96).
  const one = within(section).getByRole('row', { name: /^vm01/ })
  expect(one).toHaveTextContent('Platform')
  expect(within(one).queryByRole('button', { name: /^Expand/ })).toBeNull()
  expect(section).toHaveTextContent('Showing 5 of 6 rows (9 of 12 records)')
  expect(within(section).getByRole('button', { name: 'Show all 12' })).toBeInTheDocument()
})

test('a folded row opens one child row per member with its link and Oldest, kept in view state (D-57)', async () => {
  mockApi({ 'GET /report/priorities': () => folded() })
  const { unmount } = renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(within(section).queryByRole('row', { name: /^irrd\.iad/ })).toBeNull()
  const expand = within(section).getByRole('button', { name: 'Expand CentOS 7.9, Docker 26.1 on 3 platforms' })
  expect(expand).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(expand)
  expect(within(section).getByRole('button', { name: 'Collapse CentOS 7.9, Docker 26.1 on 3 platforms' })).toHaveAttribute('aria-expanded', 'true')
  const children = ['irrd-sjc', 'irrd.iad', 'irrd.sea'].map((id) => within(section).getByRole('row', { name: new RegExp(`^${id.replace('.', '\\.')}`) }))
  for (const [n, c] of children.entries()) {
    expect(within(c).getByRole('link')).toHaveAttribute('href', `/platforms/${['irrd-sjc', 'irrd.iad', 'irrd.sea'][n]}`)
  }
  expect(children[2]).toHaveTextContent('Jan 2023, 46 mo')
  expect(children[1]).toHaveTextContent('Jun 2024, 29 mo')
  // The other folded row stays closed.
  expect(within(section).queryByRole('row', { name: /^prom1\.sea/ })).toBeNull()
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({ focus_open: 'irrd-sjc' })
  unmount()
  renderApp('/priorities')
  const again = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(await within(again).findByRole('row', { name: /^irrd\.sea/ })).toHaveTextContent('Jan 2023, 46 mo')
})

test('a row reads across: Support counts, the likely unsupported count with its diamond, Documentation and Observability, no tags (D-60, D-63)', async () => {
  mockApi({ 'GET /report/priorities': (c) => priorities(c.params) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  const irrd = within(section).getByRole('row', { name: /^IRRd/ })
  const likely = within(irrd).getByLabelText(LINE)
  expect(likely).toHaveTextContent('1 likely unsupported version')
  expect(likely).toHaveAttribute('tabindex', '0')
  expect(likely.querySelector('[data-shape="diamond"]')).not.toBeNull()
  // Thin documentation in the warning tone.
  expect(within(irrd).getByLabelText('Basic')).toHaveClass('text-warning')
  expect(within(irrd).getByLabelText('Basic (up/down)')).toBeInTheDocument()
  // The narrow Assessment cell is there for container widths below 48rem. Each layout's cells
  // stay in the row with only their content hidden, so no cell shifts into another column (M45).
  expect(within(irrd).getByLabelText('Basic obs., Basic docs').closest('td')).toHaveClass('@3xl:*:hidden')
  expect(within(irrd).getByLabelText('Basic').closest('td')).toHaveClass('@max-3xl:*:hidden')
  expect(within(irrd).getByLabelText('Basic').closest('td')).not.toHaveClass('@max-3xl:hidden')
  // A row with nothing cited: Documentation still shows (muted), Observability a dash.
  const vm = within(section).getByRole('row', { name: /^vm01/ })
  expect(within(vm).getByLabelText('Operational')).toHaveClass('text-text-muted')
  // Observability's dash, and CVEs' when the backend sent no counts.
  expect(within(vm).getAllByText('—')).toHaveLength(2)
  expect(section).not.toHaveTextContent(/SPOF|Single point of failure/)
  // The column hovers.
  expect(within(section).getByLabelText(/^Documentation: The record's assessed Documentation, on every row/)).toBeInTheDocument()
  expect(within(section).getByLabelText(/^Support: Findings counted by kind/)).toBeInTheDocument()
})

test('a finding inside an image: the Support hover names the image and its target, as the backend words it (M52)', async () => {
  const DEBIAN = 'Debian 11 in postgres:14.3-bullseye: Support ended (2024-08-14) on IRRd IAD, no -bullseye tag fixes it; the image needs a newer distro'
  const irrd = row('IRRd', {
    item_type: 'service',
    chips: [chip('Debian 11', 'Debian 11 in postgres:14.3-bullseye: Support ended (2024-08-14) on IRRd IAD')],
    why: [{ code: 'support_ended', support_ends_band: 'red', count: 1, text: '1 past end', versions: [DEBIAN] }],
  })
  mockApi({
    'GET /report/priorities': () =>
      prioritiesView({
        meta: { ...META, teams: [] },
        focus_count: 1,
        focus_page: { page: 1, page_size: 5, total: 1 },
        focus_groups: [{ rule: 'critical_lifecycle', record_count: 1, rows: [irrd] }],
      }),
  })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(await within(section).findByLabelText(DEBIAN)).toHaveTextContent('1 past end')
})
