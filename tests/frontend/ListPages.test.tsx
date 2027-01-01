import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, currentLocation, homeView, inst, META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

beforeEach(() => sessionStorage.clear())

function platform(id: string, over: Record<string, unknown> = {}) {
  return {
    platform_id: id,
    display_name: id.toUpperCase(),
    category: 'vm',
    platform_model: 'layered',
    expandable: true,
    team_id: 'ops',
    team_name: 'Ops',
    jira_component: null,
    installations: [inst()],
    assessment: ASSESSMENT,
    lifecycle_status: 'supported',
    support_ends_band: 'green',
    earliest_support_end_date: '2027-11-11',
    has_confirmed_update: false,
    update_count: 0,
    updates: [],
    unknown_evidence_count: 0,
    sort_key: [],
    ...over,
  }
}

const CARDS = SUMMARY.map((c) =>
  c.status === 'red' ? { ...c, count: 1, total: 2, names: ['ZETA-VM'], parts: [{ kind: 'platform' as const, count: 1 }] } : { ...c, total: 2 },
)

const view = {
  meta: META,
  summary: CARDS,
  status: null,
  platform_rollup: ROLLUP,
  installation_rollup: ROLLUP,
  focus_count: 0,
  page: { page: 1, page_size: 50, total: 2 },
  rows: [
    // Backend order: deliberately not alphabetical.
    platform('zeta-vm', { lifecycle_status: 'eol', support_ends_band: 'red', has_confirmed_update: true, update_count: 1, updates: [{ installation_id: 'os', product_display_name: 'RHEL', recorded_version: '7.9', update_to: '7.10', update_basis: 'upstream', chart_version: null, newer_line_release: null }], installations: [inst({ installation_id: 'os', product_display_name: 'RHEL', recorded_version: '7.9', lifecycle_status: 'eol', support_ends_band: 'red', update_to: '7.10' })] }),
    platform('alpha-okd-cluster', { platform_model: 'integrated', expandable: false, installations: [inst({ installation_id: 'okd', product_display_name: 'OKD', recorded_version: '4.14', newer_line_release: '4.18' })] }),
  ],
}

test('platform rows keep backend order, expand only when expandable, and show updates inline', async () => {
  mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/platforms')
  const table = await screen.findByRole('table')
  const rows = within(table).getAllByRole('row').slice(1)
  expect(rows[0]).toHaveTextContent('ZETA-VM')
  expect(rows[1]).toHaveTextContent('ALPHA-OKD-CLUSTER')

  // Integrated suite: no expander, version inline.
  expect(within(rows[1]).queryByRole('button', { name: /expand/i })).toBeNull()
  expect(rows[1]).toHaveTextContent('4.14')
  // D-39: a single-product suite shows the version without the product name; `4.14 (4.18)`.
  expect(rows[1]).not.toHaveTextContent('OKD4.14')
  expect(within(rows[1]).getByRole('img', { name: 'Newer release line: 4.18' })).toHaveTextContent('(4.18)')
  // With no update the newer line takes the target's place, beside the version (no gap).
  expect(within(rows[1]).getByRole('img', { name: 'Newer release line: 4.18' }).parentElement).toHaveClass('min-w-[11ch]')
  // Never colour alone: each status is a shape plus a word, named for screen readers.
  expect(await within(rows[0]).findByLabelText('Lifecycle: EOL')).toHaveTextContent('EOL')
  expect(within(rows[0]).getByLabelText('Support ends: EOL').querySelector('[data-shape="octagon"]')).not.toBeNull()

  // D-37: "N updates" from the backend's count, listing each one on hover or focus.
  expect(within(rows[0]).getByRole('button', { name: '1 update for ZETA-VM: RHEL 7.9 → 7.10' })).toHaveTextContent('1 update')
  expect(within(rows[0]).queryByText('→ update')).toBeNull()

  await userEvent.click(within(rows[0]).getByRole('button', { name: /expand zeta-vm/i }))
  expect(screen.getByText('RHEL')).toBeInTheDocument()
  expect(screen.getByLabelText('update available to 7.10')).toHaveTextContent('→ 7.10')
  expect(screen.getByText('7.9')).toBeInTheDocument()
})

test('column explanations are exposed as tooltips with aria labels', async () => {
  mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/platforms')
  await screen.findByRole('table')
  expect(screen.getByLabelText(/^Support ends: When upstream support ends/)).toBeInTheDocument()
  expect(screen.getByLabelText(/^Lifecycle: Upstream support phase/)).toBeInTheDocument()
})

test('team filter is sent to the API and expansion survives in the URL', async () => {
  const api = mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/platforms')
  await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('team_id')).toBe('ops')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
  await userEvent.click(screen.getByRole('button', { name: /expand zeta-vm/i }))
  // D-47: the team is stored once for the three list pages; the open rows are this page's.
  expect(JSON.parse(sessionStorage.getItem('tps:view:platforms')!)).toMatchObject({ open: 'zeta-vm' })
  expect(JSON.parse(sessionStorage.getItem('tps:view:lists')!)).toEqual({ team_id: 'ops' })
})

test('Software shows only the most-at-risk version', async () => {
  mockApi({
    'GET /report/overview/software': () => ({
      meta: META,
      summary: SUMMARY,
      status: null,
      installation_rollup: ROLLUP,
      focus_count: 0,
      page: { page: 1, page_size: 50, total: 1 },
      rows: [
        {
          product_id: 'postgresql',
          display_name: 'PostgreSQL',
          package_type: 'software',
          has_source: false,
          installation_count: 3,
          most_at_risk: inst({ recorded_version: '10.4', update_to: '10.23' }),
          installations: [],
        },
      ],
    }),
  })
  renderApp('/software')
  const table = await screen.findByRole('table')
  const row = within(table).getAllByRole('row')[2] // after the Software section heading (D-81)
  expect(row).toHaveTextContent('10.4')
  expect(row).toHaveTextContent('→ 10.23')
  expect(row).not.toHaveTextContent('+2')
  // A product with no source offers an Add source icon action (M22: no text button per
  // row), opening the catalog at its sources.
  expect(within(row).getByRole('link', { name: /^Add a source for / })).toHaveAttribute('href', '/catalog/postgresql?tab=sources')
})

test('a summary card filters the table by its status and shows as an active filter', async () => {
  const api = mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/platforms')
  const card = await screen.findByRole('button', { name: /^EOL: 1 of 2 platforms/ })
  expect(card).toHaveTextContent('ZETA-VM')
  await userEvent.click(card)
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('status')).toBe('red')
  expect(currentLocation).toBe('/platforms?status=red')
  expect(card).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'Remove filter Status: EOL' }))
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('status')).toBeNull()
})

test('sorting by name is plain and reversible', async () => {
  mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/platforms')
  const table = await screen.findByRole('table')
  await userEvent.click(within(table).getByRole('button', { name: /^Platform/ }))
  expect(within(table).getAllByRole('row')[1]).toHaveTextContent('ALPHA-OKD-CLUSTER')
  expect(JSON.parse(sessionStorage.getItem('tps:view:platforms')!)).toMatchObject({ sort: 'name' })
})

test('an Unknown lifecycle shows the backend release line marks with their facts (D-36)', async () => {
  const likely = {
    line: '4.2', last_release: '4.2.9', last_release_on: '2025-03-12', months_since: 21, newest_line: '4.5',
    newest_release: '4.5.6', newest_release_on: '2026-12-14', tier: 'likely_unsupported', chip: '4.2 line: no release in 21 months',
    note: 'Last 4.2 release 4.2.9 on 2025-03-12 (21 months); newest line 4.5 (4.5.6, 2026-12-14). Inferred, not a vendor date. Add support dates to confirm.',
  }
  const quiet = { ...likely, months_since: 9, tier: 'quiet', chip: '4.2 line: no release in 9 months', note: 'Quiet facts.' }
  const unknown = { lifecycle_status: 'unknown', support_ends_band: 'gray', support_end_date: null }
  mockApi({
    'GET /report/overview/platforms': () => ({
      ...view,
      rows: [
        platform('irrd-iad', {
          lifecycle_status: 'unknown', support_ends_band: 'gray', earliest_support_end_date: null,
          installations: [
            inst({ installation_id: 'a', product_display_name: 'IRRd', recorded_version: 'v4.2.7', ...unknown, release_line_activity: likely }),
            inst({ installation_id: 'b', product_display_name: 'Other', ...unknown, release_line_activity: quiet }),
          ],
        }),
      ],
    }),
  })
  renderApp('/platforms')
  const table = await screen.findByRole('table')
  const row = within(table).getAllByRole('row')[1]
  expect(row).toHaveTextContent('No date')
  await userEvent.click(within(row).getByRole('button', { name: /expand irrd-iad/i }))
  const badge = screen.getByLabelText(/^Likely unsupported: Last 4\.2 release 4\.2\.9/)
  expect(badge).toHaveTextContent('Likely unsupported')
  expect(badge.querySelector('[data-shape="diamond"]')).not.toBeNull()
  // D-49: Quiet line shows on record pages only; Likely unsupported stays everywhere.
  expect(screen.queryByLabelText('Quiet line: Quiet facts.')).toBeNull()
  expect(document.querySelector('[data-tier="quiet"]')).toBeNull()
  expect(screen.getAllByLabelText('Lifecycle: Unknown').length).toBeGreaterThan(0)
  expect(screen.getByText('4.2.7')).toBeInTheDocument() // leading v dropped (D-37)
})

test('support dates from the newest-line policy name the policy in the Support ends hover (D-44)', async () => {
  const note = 'Newest line only (https://prometheus.io/x): 0.31 support ended on 2026-05-02, when 0.32.0 was released'
  mockApi({
    'GET /report/overview/platforms': () => ({
      ...view,
      rows: [
        platform('mon', {
          installations: [
            inst({
              installation_id: 'a', product_display_name: 'Alertmanager', recorded_version: '0.31.1', lifecycle_status: 'eol',
              support_ends_band: 'red', support_end_date: '2026-05-02', lifecycle_provider: 'Newest line only', lifecycle_note: note,
            }),
          ],
        }),
      ],
    }),
  })
  renderApp('/platforms')
  const table = await screen.findByRole('table')
  await userEvent.click(within(within(table).getAllByRole('row')[1]).getByRole('button', { name: /expand mon/i }))
  const cell = screen.getByLabelText(/^Support ends: 2026-05-02 .*Newest line only \(https/)
  // The note is a focusable tooltip, never a bare title (M22).
  expect(cell).not.toHaveAttribute('title')
  expect(cell).toHaveAttribute('tabindex', '0')
  expect(cell.getAttribute('aria-label')).toContain(note)
  expect(cell.getAttribute('aria-label')).not.toContain('Source:')
})

test('a narrow table shrinks in order, says what it hid, and scrolls before clipping (fit to width)', async () => {
  // jsdom has no layout: the table is 500px plus 100px for the grey tag and 100px for Installs.
  const container = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientWidth')
  const offset = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetWidth')
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', {
    configurable: true,
    get() {
      return (this as HTMLElement).dataset.slot === 'table-container' ? 550 : 0
    },
  })
  Object.defineProperty(HTMLElement.prototype, 'offsetWidth', {
    configurable: true,
    get() {
      const el = this as HTMLElement
      if (el.tagName !== 'TABLE') return 0
      const box = el.parentElement!
      const installs = [...el.querySelectorAll('th')].some((th) => th.textContent?.includes('Installs'))
      return 500 + (box.hasAttribute('data-fit') ? 0 : 100) + (installs ? 100 : 0)
    },
  })
  try {
    mockApi({
      'GET /report/overview/software': () => ({
        meta: META,
        summary: SUMMARY,
        status: null,
        installation_rollup: ROLLUP,
      focus_count: 0,
        page: { page: 1, page_size: 50, total: 1 },
        rows: [
          {
            product_id: 'irrd',
            display_name: 'IRRd',
            package_type: 'software',
            has_source: true,
            installation_count: 1,
            most_at_risk: inst({ product_display_name: 'IRRd', recorded_version: '4.2.7', update_to: '4.5.6', currency_band: 'amber', release_line: '4.2', latest_in_line: '4.2.9' }),
            installations: [],
          },
        ],
      }),
    })
    renderApp('/software')
    const table = await screen.findByRole('table')
    const box = table.parentElement!
    await waitFor(() => expect(within(table).queryByRole('columnheader', { name: /Installs/ })).toBeNull())
    expect(box).toHaveAttribute('data-fit-icons')
    expect(box.className).toContain('overflow-x-clip')
    // The hidden tag's text stays one hover or keyboard focus away.
    expect(screen.getByLabelText(/^4\.2\.7, update available to 4\.5\.6\. .*Newest in 4\.2: 4\.2\.9/)).toHaveAttribute('tabindex', '0')

    // The settings menu says what was hidden; asking for it back scrolls instead of clipping.
    const settings = screen.getByRole('button', { name: 'Table settings (Installs hidden to fit)' })
    await userEvent.click(settings)
    const item = await screen.findByRole('menuitemcheckbox', { name: /Installs/ })
    expect(item).toHaveTextContent('Hidden to fit')
    await userEvent.click(item)
    await waitFor(() => expect(within(table).getByRole('columnheader', { name: /Installs/ })).toBeInTheDocument())
    await waitFor(() => expect(box.className).toContain('overflow-x-auto'))
  } finally {
    if (container) Object.defineProperty(HTMLElement.prototype, 'clientWidth', container)
    if (offset) Object.defineProperty(HTMLElement.prototype, 'offsetWidth', offset)
  }
})

test('list pages have no attention panels; one line links to Priorities with the focus count and team (D-47, D-53)', async () => {
  mockApi({ 'GET /report/overview/platforms': () => ({ ...view, focus_count: 2 }) })
  renderApp('/platforms?team_id=ops')
  await screen.findByRole('table')
  expect(screen.queryByRole('region', { name: /needs attention/i })).toBeNull()
  expect(screen.queryByRole('region', { name: /^Where to focus/ })).toBeNull()
  const link = screen.getByRole('link', { name: '2 records to focus on' })
  expect(link).toHaveAttribute('href', '/priorities?team_id=ops&focus_page=&focus_expanded=&focus_kind=&focus_q=&focus_rule=&focus_exploited=#where-to-focus')
  expect(screen.getByLabelText(/^About these counts:/)).toBeInTheDocument()
})

test('the Priorities line names one suggestion from Software and is hidden when the count is 0', async () => {
  const software = {
    meta: META,
    summary: SUMMARY,
    status: null,
    installation_rollup: ROLLUP,
    focus_count: 1,
    page: { page: 1, page_size: 50, total: 0 },
    rows: [],
  }
  mockApi({
    'GET /report/overview/software': () => software,
    'GET /report/overview/platforms': () => view,
  })
  renderApp('/software')
  const link = await screen.findByRole('link', { name: '1 record to focus on' })
  expect(link).toHaveAttribute('href', '/priorities?team_id=&focus_page=&focus_expanded=&focus_kind=&focus_q=&focus_rule=&focus_exploited=#where-to-focus')
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Reports' })).getByRole('link', { name: 'Platforms' }))
  await screen.findByRole('table')
  expect(screen.queryByRole('link', { name: /to focus on$/ })).toBeNull()
})

test('a long record name truncates in its cell and becomes a tooltip trigger once cut, never pushing columns out (M22)', async () => {
  const sw = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'scrollWidth')
  const cw = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientWidth')
  // jsdom has no layout: every link is cut.
  Object.defineProperty(HTMLElement.prototype, 'scrollWidth', { configurable: true, get: () => 400 })
  Object.defineProperty(HTMLElement.prototype, 'clientWidth', {
    configurable: true,
    get() {
      return (this as HTMLElement).tagName === 'A' ? 200 : 0
    },
  })
  try {
    mockApi({ 'GET /report/overview/platforms': () => view })
    renderApp('/platforms')
    const link = await screen.findByRole('link', { name: 'ZETA-VM' })
    expect(link).toHaveClass('truncate')
    // Cut, so it becomes a tooltip trigger (the link itself takes focus).
    expect(link).toHaveAttribute('data-slot', 'tooltip-trigger')
  } finally {
    if (sw) Object.defineProperty(HTMLElement.prototype, 'scrollWidth', sw)
    if (cw) Object.defineProperty(HTMLElement.prototype, 'clientWidth', cw)
  }
})

test('search waits for typing to pause, asks the backend, shows as a filter and clears (M24)', async () => {
  const api = mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/platforms')
  await screen.findByRole('table')
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search platforms' }), 'zeta')
  await waitFor(() => expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('q')).toBe('zeta'))
  // One request for the whole word, not one per key.
  expect(api.find('GET', '/report/overview/platforms').filter((c) => c.params.get('q')).length).toBe(1)
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Search: zeta')
  await userEvent.click(screen.getByRole('button', { name: 'Remove filter Search: zeta' }))
  expect(screen.getByRole('searchbox', { name: 'Search platforms' })).toHaveValue('')
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('q')).toBeNull()
})

test('Expand all opens every expandable row on the page, Collapse all closes them; one row still opens alone (M24)', async () => {
  mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/platforms')
  await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: /expand zeta-vm/i }))
  expect(screen.getByRole('button', { name: 'Collapse all' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Collapse all' }))
  expect(screen.getByRole('button', { name: /expand zeta-vm/i })).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(screen.getByRole('button', { name: 'Expand all' }))
  expect(screen.getByRole('button', { name: /collapse zeta-vm/i })).toHaveAttribute('aria-expanded', 'true')
  expect(JSON.parse(sessionStorage.getItem('tps:view:platforms')!)).toMatchObject({ open: 'zeta-vm' })
})

test('on Services, Expand all opens services and their instances; a shared set is one row (M24)', async () => {
  const instance = (id: string, profile = 'p') => ({
    instance_id: id,
    display_name: id.toUpperCase(),
    hosting_platform_id: 'vm',
    hosting_platform_name: 'VM',
    environment: null,
    component_profile_id: profile,
    profile_shared_with: [],
    installations: [inst({ installation_id: `${id}-pg`, product_display_name: 'PostgreSQL' })],
    lifecycle_status: 'supported',
    support_ends_band: 'green',
    earliest_support_end_date: null,
    has_confirmed_update: false,
    update_count: 0,
    updates: [],
    unknown_evidence_count: 0,
  })
  const svc = { ...platform('irrd'), service_id: 'irrd', display_name: 'IRRD', instances: [instance('sea'), instance('iad'), instance('lab', 'q')] }
  const counts = (red: number, green: number) => ({ ...ROLLUP, red_count: red, green_count: green })
  mockApi({
    'GET /report/overview/services': () => ({
      ...view,
      service_rollup: ROLLUP,
      rows: [svc],
      page: { page: 1, page_size: 50, total: 1 },
      software_counts: { irrd: { service: counts(2, 3), instances: { sea: counts(1, 2), iad: counts(1, 2), lab: counts(0, 1) } } },
    }),
  })
  renderApp('/services')
  await screen.findByRole('table')
  // D-45: Software counts (from the retired Service matrix) on the service row.
  const table = screen.getByRole('table')
  expect(within(table).getAllByRole('columnheader').map((h) => h.textContent)).toContain('Software')
  expect(within(table).getAllByRole('row')[1]).toHaveTextContent('2 EOL3 Supported')
  await userEvent.click(screen.getByRole('button', { name: 'Expand all' }))
  expect(screen.getByRole('link', { name: 'SEA' }).closest('tr')).toHaveTextContent('1 EOL2 Supported')
  expect(screen.getByRole('link', { name: 'LAB' }).closest('tr')).toHaveTextContent('1 Supported')
  // M69: the host hint truncates when narrow, so its hover and accessible name name the host.
  const host = within(screen.getByRole('link', { name: 'LAB' }).closest('tr')!).getByLabelText(/^On VM\. /)
  expect(host).toHaveTextContent('on VM')
  expect(host).toHaveClass('truncate')
  // SEA and IAD share set p: one row naming both, its software once; LAB has its own row.
  expect(screen.getAllByText('PostgreSQL')).toHaveLength(2)
  const shared = screen.getByLabelText(/^2 instances run the same software set: SEA on VM, IAD on VM\./)
  expect(shared).toHaveTextContent('×2')
  expect(screen.getByRole('link', { name: 'SEA' }).closest('tr')).toBe(screen.getByRole('link', { name: 'IAD' }).closest('tr'))
  expect(screen.getByRole('button', { name: 'Collapse SEA, IAD' })).toHaveAttribute('aria-expanded', 'true')
  expect(JSON.parse(sessionStorage.getItem('tps:view:services')!).open.split(',')).toEqual(['irrd', 'irrd/set:p', 'irrd/lab'])
})

test('on Software, instances of one service sharing a set are one usage row; platforms stay one row each (M24)', async () => {
  const pg = inst({ installation_id: 'pg', recorded_version: '9.0.1' })
  const use = (owner_id: string, owner_display_name: string, service?: [string, string]) => ({
    owner_type: service ? 'instance' : 'platform',
    owner_id,
    owner_display_name,
    service_id: service?.[0] ?? null,
    service_display_name: service?.[1] ?? null,
    team_id: 'ops',
    installation: pg,
  })
  mockApi({
    'GET /report/overview/software': () => ({
      meta: META,
      summary: SUMMARY,
      status: null,
      installation_rollup: ROLLUP,
      focus_count: 0,
      page: { page: 1, page_size: 50, total: 1 },
      rows: [
        {
          product_id: 'postgresql',
          display_name: 'PostgreSQL',
          package_type: 'software',
          has_source: true,
          installation_count: 4,
          most_at_risk: pg,
          installations: [
            use('irrd-iad', 'IRRd IAD', ['irrd', 'IRRd']),
            use('irrd-sea', 'IRRd SEA', ['irrd', 'IRRd']),
            use('vm-a', 'vm-a'),
            use('vm-b', 'vm-b'),
          ],
        },
      ],
    }),
  })
  renderApp('/software')
  await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: /expand postgresql/i }))
  // The header, the Software section heading (D-81), the product row.
  const rows = within(screen.getByRole('table')).getAllByRole('row').slice(3)
  expect(rows).toHaveLength(3)
  expect(rows[0]).toHaveTextContent('IRRdIRRd IAD, IRRd SEA×2')
  expect(within(rows[0]).getByLabelText(/^2 instances of IRRd run this from the same software set/)).toBeInTheDocument()
  expect(rows[1]).toHaveTextContent('vm-a')
  expect(rows[2]).toHaveTextContent('vm-b')
})

// --- D-47: Platforms, Services and Software as their own pages ---

const services = { ...view, service_rollup: ROLLUP, rows: [], page: { page: 1, page_size: 50, total: 0 } }
const software = { meta: META, summary: SUMMARY, status: null, installation_rollup: ROLLUP, focus_count: 0, page: { page: 1, page_size: 50, total: 0 }, rows: [] }
const listApi = () =>
  mockApi({
    'GET /report/overview/platforms': () => view,
    'GET /report/overview/services': () => services,
    'GET /report/overview/software': () => software,
    'GET /report/home': () => homeView(),
  })
const nav = () => within(screen.getByRole('navigation', { name: 'Reports' }))

test('each list page has its own sidebar item, title and tab name, with no tab bar; old paths are gone', async () => {
  listApi()
  renderApp('/platforms')
  await screen.findByRole('table')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Platforms')
  expect(document.title).toBe('Platforms | TPS')
  expect(screen.queryByRole('tablist')).toBeNull()
  expect(nav().getByRole('link', { name: 'Platforms' })).toHaveAttribute('aria-current', 'page')
  expect(nav().getByRole('link', { name: 'Summary' })).not.toHaveAttribute('aria-current')

  await userEvent.click(nav().getByRole('link', { name: 'Services' }))
  expect(currentLocation).toBe('/services')
  expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('Services')
  expect(nav().getByRole('link', { name: 'Services' })).toHaveAttribute('aria-current', 'page')

  await userEvent.click(nav().getByRole('link', { name: 'Software' }))
  expect(currentLocation).toBe('/software')
  expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('Software')

  await userEvent.click(nav().getByRole('link', { name: 'Summary' }))
  expect(currentLocation).toBe('/')
  expect(nav().getByRole('link', { name: 'Summary' })).toHaveAttribute('aria-current', 'page')
})

test('/overview and /matrix are not redirected (D-47)', async () => {
  listApi()
  const first = renderApp('/overview/platforms')
  expect(await screen.findByRole('heading', { name: 'Record not found' })).toBeInTheDocument()
  first.unmount()
  renderApp('/matrix')
  expect(await screen.findByRole('heading', { name: 'Record not found' })).toBeInTheDocument()
})

test("a record's page keeps its list's sidebar item; Software's records are product pages", async () => {
  mockApi({ 'GET /report/products/pg': () => ({ status: 404, body: { detail: 'no' } }) })
  renderApp('/products/pg')
  expect(await screen.findByRole('heading', { name: 'Record not found' })).toBeInTheDocument()
  expect(nav().getByRole('link', { name: 'Software' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByRole('link', { name: 'Back to Software' })).toHaveAttribute('href', '/software')
})

test('the team filter is shared by the three list pages, not Summary; status and search stay per page', async () => {
  const api = listApi()
  renderApp('/platforms?status=red&q=zeta&page=2')
  await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  expect(currentLocation).toBe('/platforms?status=red&q=zeta&team_id=ops')

  // Services shows the team but not Platforms' status or search.
  expect(nav().getByRole('link', { name: 'Services' })).toHaveAttribute('href', '/services?team_id=ops')
  await userEvent.click(nav().getByRole('link', { name: 'Services' }))
  await screen.findByText('No matches for these filters')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
  expect(screen.getByLabelText('Active filters')).not.toHaveTextContent('Status')
  const sv = api.find('GET', '/report/overview/services').at(-1)!.params
  expect([sv.get('team_id'), sv.get('status'), sv.get('q')]).toEqual(['ops', null, null])

  // A status set on Services stays on Services.
  await userEvent.click(screen.getByRole('button', { name: /^Ends soon/ }))
  await userEvent.click(nav().getByRole('link', { name: 'Software' }))
  await screen.findByText('No matches for these filters')
  const sw = api.find('GET', '/report/overview/software').at(-1)!.params
  expect([sw.get('team_id'), sw.get('status')]).toEqual(['ops', null])

  // Platforms kept its own status and search; its page went back to 1 with the new team.
  await userEvent.click(nav().getByRole('link', { name: 'Platforms' }))
  expect(currentLocation).toBe('/platforms?q=zeta&status=red&team_id=ops')

  // Summary keeps its own team filter.
  await userEvent.click(nav().getByRole('link', { name: 'Summary' }))
  await screen.findByRole('region', { name: /^Roadmap at a glance/ })
  expect(currentLocation).toBe('/')
  expect(api.find('GET', '/report/home').at(-1)!.params.get('team_id')).toBeNull()
})

test("changing the team on one list page sends the others back to their first page", async () => {
  sessionStorage.setItem('tps:view:services', JSON.stringify({ page: '3' }))
  listApi()
  renderApp('/platforms')
  await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  expect(JSON.parse(sessionStorage.getItem('tps:view:services')!)).not.toHaveProperty('page')
})

test('Clear all on a list page clears the shared team too', async () => {
  sessionStorage.setItem('tps:view:lists', JSON.stringify({ team_id: 'ops' }))
  listApi()
  renderApp('/software')
  await screen.findByText('No matches for these filters')
  await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  expect(JSON.parse(sessionStorage.getItem('tps:view:lists')!)).toEqual({ team_id: '' })
  expect(nav().getByRole('link', { name: 'Platforms' })).toHaveAttribute('href', '/platforms')
})

test("Summary's Risk by criticality opens a list page with the status and criticality, its search and page cleared", async () => {
  sessionStorage.setItem('tps:view:platforms', JSON.stringify({ q: 'old', page: '4', status: 'gray' }))
  const api = listApi()
  renderApp('/')
  await userEvent.click(await screen.findByRole('link', { name: /^2 Critical EOL/ }))
  await screen.findByRole('table')
  expect(currentLocation).toBe('/platforms?status=red&criticality=critical')
  const p = api.find('GET', '/report/overview/platforms').at(-1)!.params
  expect([p.get('status'), p.get('criticality'), p.get('q'), p.get('page')]).toEqual(['red', 'critical', null, '1'])
  expect(screen.getByRole('searchbox', { name: 'Search platforms' })).toHaveValue('')
})

test('Platforms and Services filter by criticality (D-53): a removable chip, sent to the API; Software has none', async () => {
  const api = listApi()
  renderApp('/platforms?status=green&criticality=critical')
  await screen.findByRole('table')
  const p = api.find('GET', '/report/overview/platforms').at(-1)!.params
  expect([p.get('status'), p.get('criticality')]).toEqual(['green', 'critical'])
  const active = screen.getByLabelText('Active filters')
  expect(active).toHaveTextContent('Status: Supported')
  expect(active).toHaveTextContent('Criticality: Critical')
  await userEvent.click(screen.getByRole('button', { name: 'Remove filter Criticality: Critical' }))
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('criticality')).toBeNull()

  await userEvent.click(nav().getByRole('link', { name: 'Software' }))
  await waitFor(() => expect(api.find('GET', '/report/overview/software').length).toBeGreaterThan(0))
  expect(api.find('GET', '/report/overview/software').at(-1)!.params.get('criticality')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  expect(await screen.findByRole('menuitemradio', { name: 'Any status' })).toBeInTheDocument()
  expect(screen.queryByRole('menuitemradio', { name: 'Any criticality' })).toBeNull()
})

test('Platforms and Services filter by software (D-53): the backend names it in a removable chip; Clear all clears it', async () => {
  const api = mockApi({
    'GET /report/overview/platforms': (c) => ({
      ...view,
      software: c.params.get('software')
        ? { product_id: 'openshift', product_display_name: 'OpenShift', version: c.params.get('version') }
        : null,
    }),
    'GET /report/home': () => homeView(),
  })
  renderApp('/platforms?software=openshift&version=4.20')
  await screen.findByRole('table')
  const p = api.find('GET', '/report/overview/platforms').at(-1)!.params
  expect([p.get('software'), p.get('version')]).toEqual(['openshift', '4.20'])
  const active = screen.getByLabelText('Active filters')
  expect(await within(active).findByText('Software: OpenShift 4.20')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Remove filter Software: OpenShift 4.20' }))
  const last = api.find('GET', '/report/overview/platforms').at(-1)!.params
  expect([last.get('software'), last.get('version')]).toEqual([null, null])
})

test('Platforms offers Category as quick chips for the categories in use, with their counts', async () => {
  const api = mockApi({
    'GET /report/overview/platforms': () => ({ ...view, category_counts: { physical: 2, vm: 3, cluster: 4 } }),
  })
  renderApp('/platforms')
  await screen.findByRole('table')
  const chips = ['Physical', 'VM', 'Cluster'].map((n) => screen.getByRole('button', { name: new RegExp(`^${n}\\d`) }))
  expect(chips.map((c) => c.textContent)).toEqual(['Physical2', 'VM3', 'Cluster4'])
  // Unused categories have no chip.
  expect(screen.queryByRole('button', { name: /^Appliance/ })).toBeNull()
  await userEvent.click(chips[2])
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('category')).toBe('cluster')
  expect(chips[2]).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Category: Cluster')
  await userEvent.click(chips[2])
  expect(api.find('GET', '/report/overview/platforms').at(-1)!.params.get('category')).toBeNull()
  // Not a filter-menu group any more.
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }))
  expect(screen.queryByRole('menuitemradio', { name: 'Any category' })).toBeNull()
})

test('Services offers Customer-facing as quick chips with their counts, narrowing the rows', async () => {
  const api = mockApi({
    'GET /report/overview/services': () => ({ ...services, customer_facing_counts: { yes: 3, not_assessed: 2 } }),
  })
  renderApp('/services')
  const group = await screen.findByRole('group', { name: 'Customer-facing' })
  const chips = within(group).getAllByRole('button')
  // Only the values in use, Yes first.
  expect(chips.map((c) => c.textContent)).toEqual(['Yes3', 'Not assessed2'])
  await userEvent.click(chips[0])
  expect(api.find('GET', '/report/overview/services').at(-1)!.params.get('customer_facing')).toBe('yes')
  expect(chips[0]).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Customer-facing: Yes')
  // A filtered list with no rows offers Clear filters.
  expect(await screen.findByRole('button', { name: /clear filters/i })).toBeInTheDocument()
  await userEvent.click(chips[0])
  expect(api.find('GET', '/report/overview/services').at(-1)!.params.get('customer_facing')).toBeNull()
})

test('Platforms and Software have no Customer-facing chips', async () => {
  mockApi({ 'GET /report/overview/platforms': () => ({ ...view, customer_facing_counts: { yes: 1 } }) })
  renderApp('/platforms')
  await screen.findByRole('table')
  expect(screen.queryByRole('group', { name: 'Customer-facing' })).toBeNull()
})

test("links from Summary and Priorities clear a stored Customer-facing filter, so Services holds what they counted", async () => {
  const { listHref } = await import('@/lib/routes')
  expect(new URLSearchParams(listHref('services', { criticality: 'high' }).split('?')[1]).get('customer_facing')).toBe('')
  expect(listHref('platforms')).not.toContain('customer_facing')
  sessionStorage.setItem('tps:view:services', JSON.stringify({ customer_facing: 'yes' }))
  const api = listApi()
  renderApp(listHref('services', { criticality: 'high' }))
  await waitFor(() => expect(api.find('GET', '/report/overview/services').length).toBeGreaterThan(0))
  expect(api.find('GET', '/report/overview/services').at(-1)!.params.get('customer_facing')).toBeNull()
})

// D-96 (M85b): select platforms for one risk acceptance; Select all matching reads every page.
test('Platforms: selected rows open the Accept risk… steps, Select all matching reads every page and a Software filter picks the product', async () => {
  const paged = { ...view, page: { page: 1, page_size: 2, total: 3 } }
  const api = mockApi({
    'GET /report/overview/platforms': (c) =>
      c.params.get('page_size') === '200'
        ? { ...view, page: { page: 1, page_size: 200, total: 3 }, rows: [...view.rows, platform('third-vm')] }
        : paged,
  })
  renderApp('/platforms?software=centos')
  await userEvent.click(await screen.findByRole('checkbox', { name: 'Select ZETA-VM' }))
  const bar = screen.getByText(/selected/).closest('[role="status"]') as HTMLElement
  expect(bar).toHaveTextContent('1 selected')
  await userEvent.click(within(bar).getByRole('button', { name: 'Select all 3 matching' }))
  await waitFor(() => expect(bar).toHaveTextContent('3 selected'))
  const all = api.find('GET', '/report/overview/platforms').at(-1)!.params
  expect(all.get('page_size')).toBe('200')
  expect(all.get('software')).toBe('centos')
  await userEvent.click(within(bar).getByRole('button', { name: 'Accept risk…' }))
  await waitFor(() =>
    expect(currentLocation).toBe('/acceptances/new?record=platform%3Azeta-vm&record=platform%3Aalpha-okd-cluster&record=platform%3Athird-vm&product=centos'),
  )
})

test('the header checkbox selects the rows shown; a filter change clears the selection', async () => {
  mockApi({ 'GET /report/overview/platforms': () => view })
  renderApp('/platforms')
  await userEvent.click(await screen.findByRole('checkbox', { name: 'Select all shown platforms' }))
  expect(screen.getByText(/selected/)).toHaveTextContent('2 selected')
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search platforms' }), 'zeta')
  await waitFor(() => expect(screen.queryByText(/\d selected/)).toBeNull())
})
