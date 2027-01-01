import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mockApi, prioritiesView, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const counts = (where: string, over: Record<string, unknown> = {}) => ({
  where,
  status: 'counted',
  in_range: 0,
  exploited: 0,
  exploited_ids: [],
  cant_tell: 0,
  cant_tell_ids: [],
  not_checked: 0,
  not_checked_names: [],
  not_read: 0,
  read_at: '2027-01-01T09:00:00Z',
  ...over,
})

const row = (id: string, over: Record<string, unknown> = {}) => ({
  item_type: 'platform',
  item_id: id,
  display_name: id,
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
  ...over,
})

const RHEL = row('sea-vm', {
  cves: counts('platform:sea-vm', {
    in_range: 16,
    exploited: 2,
    exploited_ids: ['CVE-2026-5000', 'CVE-2026-5002'],
    cant_tell: 1,
    cant_tell_ids: ['CVE-2025-0001'],
  }),
})
const IRRD = row('irrd', {
  item_type: 'service',
  display_name: 'IRRd',
  cves: counts('service:irrd', { in_range: 4, not_checked: 1, not_checked_names: ['IRRd'] }),
})
const DB = row('db', { cves: counts('platform:db', { status: 'not_checked', not_checked: 1, not_checked_names: ['PostgreSQL'] }) })

/** The backend narrows (D-91 §4); the mock answers like it. */
const answer = (params: URLSearchParams) => {
  const exploited = params.get('focus_exploited') === 'true'
  const rows = exploited ? [RHEL] : [RHEL, IRRD, DB]
  return prioritiesView({
    gaps: { support_dates: 0, criticality: 0, other_dimensions: 0, jira_component: 0, total: 0, vulnerabilities_not_checked: 3 },
    focus_rule: params.get('focus_rule'),
    focus_exploited: exploited,
    focus_exploited_count: 1,
    focus_count: rows.length,
    focus_page: { page: 1, page_size: 5, total: rows.length },
    focus_groups: [{ rule: 'critical_lifecycle', record_count: rows.length, rows }],
  })
}

const last = (api: ReturnType<typeof mockApi>) => api.find('GET', '/report/priorities').at(-1)!.params

test('the CVEs column after Support shows the backend counts with links to the record (D-91 §4)', async () => {
  mockApi({ 'GET /report/priorities': (c) => answer(c.params) })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  const head = within(section).getAllByRole('columnheader').map((h) => h.textContent)
  expect(head.indexOf('CVEs')).toBe(head.indexOf('Support') + 1)
  expect(within(section).getByLabelText(/^CVEs: Kept CVEs In NVD's range on the record's software \(a service's service software without its operating systems, a platform's own layers\)/)).toBeInTheDocument()
  const vm = within(section).getByRole('row', { name: /^sea-vm/ })
  const link = within(vm).getByRole('link', { name: /^16 CVEs in NVD's range on sea-vm, 2 exploited/ })
  expect(link).toHaveAttribute('href', expect.stringContaining('/vulnerabilities?where=platform%3Asea-vm'))
  expect(link).toHaveTextContent('16in range2exploited')
  expect(link.getAttribute('aria-label')).toContain("Can't tell: 1 (CVE-2025-0001).")
  expect(link.getAttribute('aria-label')).toContain('Vulnerabilities read')
  // Fit: the words go to screen-reader text when narrow; the cell hides before the table scrolls.
  expect(within(link).getByText('exploited')).toHaveClass('@max-5xl:sr-only')
  expect(link.closest('td')).toHaveClass('@max-xl:*:hidden')
  // ...and says so under the table (M82 review).
  expect(within(section).getByText('CVEs hidden to fit')).toHaveClass('hidden', '@max-xl:block')
  const irrd = within(section).getByRole('row', { name: /^IRRd/ })
  expect(within(irrd).getByRole('link', { name: /^4 CVEs/ })).toHaveAttribute('href', expect.stringContaining('where=service%3Airrd'))
  expect(within(irrd).getByRole('link', { name: /^1 not checked/ })).toHaveAttribute('href', expect.stringContaining('#not-checked'))
  const db = within(section).getByRole('row', { name: /^db/ })
  expect(within(db).getByRole('link', { name: /PostgreSQL not mapped to NVD/ })).toBeInTheDocument()
})

test('Exploited in range sits after a divider, combines with a rule chip and is a removable filter (D-91 §4)', async () => {
  const api = mockApi({ 'GET /report/priorities': (c) => answer(c.params) })
  renderApp('/priorities?focus_rule=critical_lifecycle')
  const chip = await screen.findByRole('button', { name: /^Exploited in range/ })
  expect(chip).toHaveTextContent('Exploited in range1')
  expect(chip).toHaveAttribute('aria-pressed', 'false')
  expect(screen.getByLabelText(/^Only the records here with a CVE from CISA's KEV catalog/)).toBeInTheDocument()
  await userEvent.click(chip)
  expect([last(api).get('focus_exploited'), last(api).get('focus_rule'), last(api).get('focus_page')]).toEqual([
    'true',
    'critical_lifecycle',
    '1',
  ])
  expect(chip).toHaveAttribute('aria-pressed', 'true')
  const filters = screen.getByLabelText('Where to focus filters')
  expect(filters).toHaveTextContent('Rule: Lifecycle risk')
  expect(filters).toHaveTextContent('Exploited in range')
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({ focus_exploited: '1' })
  const section = screen.getByRole('region', { name: /^Where to focus/ })
  expect(await within(section).findAllByRole('row', { name: /^sea-vm/ })).toHaveLength(1)
  expect(within(section).queryByRole('row', { name: /^IRRd/ })).toBeNull()
  await userEvent.click(within(filters).getByRole('button', { name: /Clear all/ }))
  expect([last(api).get('focus_exploited'), last(api).get('focus_rule')]).toEqual([null, null])
})

test('the data gaps line links products not checked for vulnerabilities to Not checked (D-91 §4)', async () => {
  mockApi({ 'GET /report/priorities': (c) => answer(c.params) })
  renderApp('/priorities')
  const link = await screen.findByRole('link', { name: '3 products not checked for vulnerabilities' })
  expect(link).toHaveAttribute('href', expect.stringMatching(/^\/vulnerabilities\?where=&.*#not-checked$/))
  // No Missing data gaps: no Missing data link.
  expect(screen.queryByRole('link', { name: 'Fix on Missing data' })).toBeNull()
})
