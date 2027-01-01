import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { currentLocation, mockApi, renderApp } from './helpers'

const cve = (cve_id: string, over: Record<string, unknown> = {}) => ({
  cve_id,
  url: `https://nvd.nist.gov/vuln/detail/${cve_id}`,
  published: '2026-07-22',
  description: 'The BIND resolver accepts validly-signed NSEC records where the Next Domain Name points outside the zone.',
  score: { version: '3.1', score: 7.5, source: 'security-officer@isc.org', primary: false },
  severity: 'high',
  kev: null,
  epss: { cve_id, probability: 0.0173, percentile: 0.79, scored_on: '2026-12-31' },
  affected: ['from 9.11.0 through 9.18.50'],
  ranges: [],
  state: 'in_range',
  installations: [
    { installation_id: 'bind', owner_type: 'instance', record: 'DNS', instance: 'dns-a', version: '9.18.20', read_from_image: false, state: 'in_range', reason: null },
    { installation_id: 'bind', owner_type: 'instance', record: 'Resolver', instance: 'res-a', version: '9.18', read_from_image: false, state: 'cant_tell', reason: "9.18 is less precise than NVD's bounds" },
  ],
  ...over,
})
const BIND = {
  product_id: 'bind',
  display_name: 'BIND',
  cpe: 'isc:bind',
  operating_system: false,
  services: ['DNS', 'Resolver'],
  platforms: [],
  advisory_count: 3,
  exploited_count: 1,
  critical_count: 1,
  highest_score: 9.8,
  highest_severity: 'critical',
  newest: '2026-07-22',
  read_at: '2026-12-31T12:00:00Z',
  failed: null,
  not_yet_scored: 2,
  installation_count: 2,
  in_range_installations: 1,
  outside_count: 3,
  kev_outside: ['CVE-2014-8500'],
  cves: [
    cve('CVE-2015-5477', {
      published: '2015-07-29',
      kev: { cve_id: 'CVE-2015-5477', date_added: '2026-10-08', due_date: '2026-10-11', ransomware: false },
    }),
    cve('CVE-2026-3593', { score: { version: '3.1', score: 9.8, source: 'nvd@nist.gov', primary: true }, severity: 'critical' }),
    cve('CVE-2026-13321'),
  ],
}
const CENTOS = {
  ...BIND,
  product_id: 'centos',
  display_name: 'CentOS',
  cpe: 'centos:centos',
  operating_system: true,
  services: [],
  platforms: ['irrd.iad', 'irrd.sea'],
  advisory_count: 0,
  exploited_count: 0,
  critical_count: 0,
  highest_score: null,
  highest_severity: null,
  newest: null,
  read_at: null,
  not_yet_scored: 0,
  in_range_installations: 0,
  outside_count: 0,
  kev_outside: [],
  cves: [],
}
const RUN = {
  run_id: 'r1',
  started_at: '2026-12-31T11:58:00Z',
  finished_at: '2026-12-31T12:00:00Z',
  created_by: 'local-user',
  status: 'done',
  product_ids: null,
  total: 2,
  done: 2,
  current: null,
  results: [
    { product_id: 'bind', display_name: 'BIND', cpe: 'isc:bind', status: 'ok', message: null, kept_count: 3, not_yet_scored: 2, read_count: 193 },
    { product_id: 'centos', display_name: 'CentOS', cpe: 'centos:centos', status: 'failed', message: 'NVD refused the request for its rate limit (HTTP 403)', kept_count: 0, not_yet_scored: 0, read_count: 0 },
    { product_id: 'irrd', display_name: 'IRRd', cpe: null, status: 'not_mapped', message: null, kept_count: 0, not_yet_scored: 0, read_count: 0 },
  ],
  failed_count: 1,
  note: null,
}
const view = (over: Record<string, unknown> = {}) => ({
  rows: [BIND, CENTOS],
  not_checked: [{ product_id: 'irrd', display_name: 'IRRd', operating_system: false, services: ['IRRd'], platforms: [] }],
  run: RUN,
  window_months: 12,
  floor: 'high',
  in_scope: 3,
  mapped_count: 2,
  exploited_rows: 1,
  critical_rows: 1,
  q: null,
  exploited: false,
  critical: false,
  outside: false,
  outside_cves: 3,
  ...over,
})

test('rows, the expanded CVEs and Not checked render the backend values (D-89)', async () => {
  mockApi({ 'GET /vulnerabilities': () => view() })
  renderApp('/vulnerabilities')
  const table = await screen.findByRole('table', { name: 'Vulnerabilities by product' })
  expect(screen.getByText(/published in the last 12 months and rated High or above/)).toBeInTheDocument()
  const bind = within(table).getByRole('link', { name: 'BIND' }).closest('tr') as HTMLElement
  expect(within(bind).getByText('2 services')).toBeInTheDocument()
  expect(within(bind).getByLabelText('2 not yet scored')).toHaveTextContent('+2 not yet scored')
  expect(within(bind).getByRole('img', { name: 'Critical 9.8' })).toBeInTheDocument()
  // D-90: In range on 1 of 2, 3 outside range muted. M82 review: the exploited count shown has
  // the warning triangle, as on Summary and Priorities; the KEV one outside is muted beside it.
  expect(bind).toHaveTextContent('In range on 1 of 2')
  expect(bind).toHaveTextContent('3 outside range')
  const kevOutside = within(bind).getByLabelText(/^CVE-2014-8500\. A CVE in CISA's KEV catalog/)
  expect(kevOutside).toHaveTextContent('1exploited, outside your versions')
  expect(kevOutside.firstElementChild).toHaveClass('text-text-muted')
  expect(kevOutside.closest('td')?.querySelector('.text-warning')).toHaveTextContent(/^1$/)
  expect(screen.getByText(/Each version you run is compared with NVD's affected ranges/)).toBeInTheDocument()
  const centos = within(table).getByRole('link', { name: 'CentOS' }).closest('tr') as HTMLElement
  expect(within(centos).getByText('Not read yet')).toBeInTheDocument()
  expect(within(centos).getByText('2 platforms')).toBeInTheDocument()

  await userEvent.click(within(bind).getByRole('button', { name: 'Expand BIND' }))
  expect(currentLocation).toContain('open=bind')
  const cves = screen.getByRole('table', { name: 'CVEs for BIND' })
  const rows = within(cves).getAllByRole('row').slice(1)
  expect(rows.map((r) => within(r).getAllByRole('link')[0].textContent)).toEqual([
    'CVE-2015-5477(opens NVD)',
    'CVE-2026-3593(opens NVD)',
    'CVE-2026-13321(opens NVD)',
  ])
  expect(within(rows[0]).getByRole('link', { name: /CVE-2015-5477/ })).toHaveAttribute(
    'href',
    'https://nvd.nist.gov/vuln/detail/CVE-2015-5477',
  )
  expect(within(rows[0]).getByLabelText(/Added to CISA's catalog 2026-10-08, due 2026-10-11/)).toBeInTheDocument()
  expect(within(rows[1]).getByText('1.7%')).toBeInTheDocument()
  expect(within(rows[2]).getByText('from 9.11.0 through 9.18.50')).toBeInTheDocument()
  // D-90: each place it runs, its version and state (shape + word), the reason in the hover.
  expect(within(rows[0]).getByText('DNS (dns-a)')).toBeInTheDocument()
  expect(within(rows[0]).getByText('9.18.20')).toBeInTheDocument()
  expect(within(rows[0]).getByLabelText("DNS (dns-a): 9.18.20. In NVD's range.")).toBeInTheDocument()
  expect(
    within(rows[0]).getByLabelText("Resolver (res-a): 9.18. Can't tell. 9.18 is less precise than NVD's bounds."),
  ).toBeInTheDocument()

  const notChecked = screen.getByRole('table', { name: 'Not checked' })
  expect(within(notChecked).getByRole('link', { name: 'Set the CPE of IRRd' })).toHaveAttribute(
    'href',
    '/catalog/irrd?tab=sources',
  )
})

test('an expanded product lists its first 10 CVEs, then Show all N, kept in the URL (M82 review)', async () => {
  const many = Array.from({ length: 12 }, (_, i) => cve(`CVE-2026-${1000 + i}`))
  mockApi({ 'GET /vulnerabilities': () => view({ rows: [{ ...BIND, cves: many }] }) })
  renderApp('/vulnerabilities?open=bind')
  const cves = await screen.findByRole('table', { name: 'CVEs for BIND' })
  expect(within(cves).getAllByRole('row').slice(1)).toHaveLength(10)
  expect(screen.getByText(/Showing/)).toHaveTextContent('Showing 10 of 12')
  await userEvent.click(screen.getByRole('button', { name: 'Show all 12' }))
  expect(within(screen.getByRole('table', { name: 'CVEs for BIND' })).getAllByRole('row').slice(1)).toHaveLength(12)
  expect(currentLocation).toContain('all=bind')
  await userEvent.click(screen.getByRole('button', { name: 'Show the first 10' }))
  expect(within(screen.getByRole('table', { name: 'CVEs for BIND' })).getAllByRole('row').slice(1)).toHaveLength(10)
})

test('search and the chips go to the backend and stay in the URL', async () => {
  const api = mockApi({ 'GET /vulnerabilities': () => view() })
  renderApp('/vulnerabilities')
  await screen.findByRole('table', { name: 'Vulnerabilities by product' })
  await userEvent.click(screen.getByRole('button', { name: /^Exploited/ }))
  await waitFor(() => expect(api.find('GET', '/vulnerabilities').at(-1)?.params.get('exploited')).toBe('true'))
  expect(currentLocation).toContain('exploited=1')
  await userEvent.type(screen.getByLabelText('Search vulnerabilities'), 'CVE-2015')
  await waitFor(() => expect(api.find('GET', '/vulnerabilities').at(-1)?.params.get('q')).toBe('CVE-2015'))
  expect(screen.getByRole('button', { name: 'Remove filter Exploited' })).toBeInTheDocument()
  // D-90: Show outside range is view state and a backend parameter.
  await userEvent.click(screen.getByRole('button', { name: /^Show outside range/ }))
  await waitFor(() => expect(api.find('GET', '/vulnerabilities').at(-1)?.params.get('outside')).toBe('true'))
  expect(currentLocation).toContain('outside=1')
  expect(screen.getByRole('button', { name: 'Remove filter Show outside range' })).toBeInTheDocument()
})

test('a product whose kept CVEs are all outside the range says so (D-90)', async () => {
  const gone = { ...BIND, cves: [], advisory_count: 0, exploited_count: 0, in_range_installations: 0, outside_count: 2 }
  mockApi({ 'GET /vulnerabilities': () => view({ rows: [gone] }) })
  renderApp('/vulnerabilities?open=bind')
  expect(
    await screen.findByText(/2 CVEs kept, all outside NVD's range for every version you run/),
  ).toBeInTheDocument()
})

test('Refresh vulnerabilities for selected products, then the drawer lists each result', async () => {
  const api = mockApi({ 'GET /vulnerabilities': () => view(), 'POST /vulnerabilities/refresh': () => RUN })
  renderApp('/vulnerabilities')
  await userEvent.click(await screen.findByLabelText('Select BIND'))
  const bar = screen.getByText('selected').closest('[role="status"]') as HTMLElement
  await userEvent.click(within(bar).getByRole('button', { name: 'Refresh vulnerabilities' }))
  await waitFor(() => expect(api.find('POST', '/vulnerabilities/refresh')).toHaveLength(1))
  expect(api.find('POST', '/vulnerabilities/refresh')[0].body).toEqual({ product_ids: ['bind'] })
  expect(await screen.findByText('Vulnerabilities read for 2 products; 1 failed')).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: /Last refresh/ }))
  const drawer = await screen.findByRole('dialog', { name: 'Vulnerabilities refresh' })
  expect(within(drawer).getByRole('region', { name: 'Failed' })).toHaveTextContent('HTTP 403')
  expect(within(drawer).getByRole('region', { name: 'Read' })).toHaveTextContent('3 of 193 CVEs kept; 2 not yet scored')
  expect(within(drawer).getByRole('link', { name: 'Set its CPE' })).toHaveAttribute('href', '/catalog/irrd?tab=sources')
})

test('a run in progress shows its progress and disables Refresh', async () => {
  mockApi({
    'GET /vulnerabilities': () =>
      view({ run: { ...RUN, status: 'running', finished_at: null, done: 1, current: 'CentOS', results: [RUN.results[0]] } }),
  })
  renderApp('/vulnerabilities')
  const status = await screen.findByText(/Reading NVD/)
  expect(status.closest('[role="status"]')).toHaveTextContent('Reading NVD: 1 of 2 products, now CentOS')
  expect(screen.getByRole('progressbar', { name: 'Products read' })).toHaveAttribute('aria-valuenow', '1')
  expect(screen.getByRole('button', { name: 'Refreshing' })).toBeDisabled()
})

test('empty states: nothing mapped, no matches, failed', async () => {
  mockApi({ 'GET /vulnerabilities': () => view({ rows: [], mapped_count: 0, run: null }) })
  const { unmount } = renderApp('/vulnerabilities')
  expect(await screen.findByText('No product is mapped to NVD yet')).toBeInTheDocument()
  expect(screen.getByRole('table', { name: 'Not checked' })).toBeInTheDocument()
  unmount()
  mockApi({ 'GET /vulnerabilities': () => view({ rows: [], exploited: true }) })
  const second = renderApp('/vulnerabilities?exploited=1')
  expect(await screen.findByText('No matches for these filters')).toBeInTheDocument()
  second.unmount()
  mockApi({ 'GET /vulnerabilities': () => ({ status: 500, body: { detail: 'boom' } }) })
  renderApp('/vulnerabilities')
  expect(await screen.findByText('Could not load vulnerabilities')).toBeInTheDocument()
})

test("the catalog Sources tab's CPE field finds candidates to pick (D-89)", async () => {
  const product = {
    product_id: 'bind',
    display_name: 'BIND',
    purpose: 'DNS',
    package_type: 'software',
    lifecycle_source: null,
    release_source: null,
    extended_support_purchased: false,
    old_lines_maintained: false,
    newest_line_only: false,
    newest_line_policy_url: null,
    orchestration: false,
    manual_lifecycle: [],
    chart_repo_url: null,
    chart_name: null,
    nvd_cpe: null,
    candidate_product_ids: [],
    meta: { revision: 2, created_by: 'u', created_at: null, updated_by: 'u', updated_at: null },
  }
  const api = mockApi({
    'GET /products': () => [product],
    'GET /vulnerabilities/cpe-candidates': () => ({
      query: 'BIND',
      candidates: [
        { cpe: 'isc:bind', part: 'a', title: 'ISC BIND', entries: 15, exact: true },
        { cpe: 'martin_nagy:bind-dyndb-ldap', part: 'a', title: 'bind-dyndb-ldap', entries: 10, exact: false },
      ],
      message: null,
    }),
  })
  renderApp('/catalog/bind?tab=sources')
  const field = await screen.findByRole('region', { name: 'Vulnerabilities from (NVD)' })
  await userEvent.click(within(field).getByRole('button', { name: 'Find' }))
  const found = await within(field).findByRole('status', { name: 'CPE candidates' })
  expect(api.find('GET', '/vulnerabilities/cpe-candidates')[0].params.get('name')).toBe('BIND')
  expect(within(field).getByLabelText('Vulnerabilities from (NVD)')).toHaveValue('')
  await userEvent.click(within(found).getByRole('button', { name: 'Use isc:bind' }))
  expect(within(field).getByLabelText('Vulnerabilities from (NVD)')).toHaveValue('isc:bind')
  expect(within(found).getByText('In use')).toBeInTheDocument()
})

test('the record filter from Summary: its chip, the backend parameter, Clear all (D-91 §5)', async () => {
  const api = mockApi({
    'GET /vulnerabilities': (req) =>
      view(
        req.params.get('where')
          ? { where: { value: 'service:irrd', kind: 'service', record_id: 'irrd', label: 'Service: IRRd' }, rows: [], in_scope: 0, mapped_count: 0 }
          : {},
      ),
  })
  renderApp('/vulnerabilities?where=service%3Airrd&outside=')
  const chip = await screen.findByRole('button', { name: 'Remove filter Service: IRRd' })
  expect(api.find('GET', '/vulnerabilities').at(-1)?.params.get('where')).toBe('service:irrd')
  expect(api.find('GET', '/vulnerabilities').at(-1)?.params.get('outside')).toBeNull()
  // Narrowed to a record with nothing mapped: no matches (with Clear filters), Not checked below.
  expect(screen.getByText('No matches for these filters')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: /Not checked/ })).toBeInTheDocument()
  await userEvent.click(chip)
  await waitFor(() => expect(api.find('GET', '/vulnerabilities').at(-1)?.params.get('where')).toBeNull())
  expect(currentLocation).not.toContain('where=')
})

test("under a service filter, the backend's line names the OS rows Summary leaves out; the rows stay (D-95)", async () => {
  const note =
    "Summary and Where to focus leave CentOS 7.9 out of this service's CVE counts: NVD ties a distro to every CVE it issued an advisory for, whatever package it is in."
  mockApi({
    'GET /vulnerabilities': () =>
      view({
        where: { value: 'service:irrd', kind: 'service', record_id: 'irrd', label: 'Service: IRRd' },
        rows: [BIND, { ...CENTOS, left_out_of_service: true }],
        left_out_note: note,
      }),
  })
  renderApp('/vulnerabilities?where=service%3Airrd')
  const table = await screen.findByRole('table', { name: 'Vulnerabilities by product' })
  expect(screen.getByText(note)).toHaveClass('text-text-muted')
  expect(within(table).getByRole('link', { name: 'CentOS' })).toBeInTheDocument()
})

test('without a left-out note, no line shows (D-95)', async () => {
  mockApi({ 'GET /vulnerabilities': () => view() })
  renderApp('/vulnerabilities')
  await screen.findByRole('table', { name: 'Vulnerabilities by product' })
  expect(screen.queryByText(/out of this service's CVE counts/)).toBeNull()
})
