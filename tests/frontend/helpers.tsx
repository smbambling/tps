import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { createMemoryRouter, Outlet, RouterProvider, useLocation } from 'react-router'
import { vi } from 'vitest'

import { Providers, routes } from '@/App'
import { makeQueryClient } from '@/lib/queryClient'

export const LABELS = {
  LifecycleStatus: { supported: 'Supported', maintenance: 'Maintenance', extended: 'Extended', eol: 'EOL', unknown: 'Unknown' },
  SupportEndsBand: { red: 'EOL', amber: 'Ends soon', green: 'Supported', gray: 'Unknown' },
  SummaryStatus: { red: 'EOL', amber: 'Ends soon', update: 'Updates available', gray: 'Unknown', green: 'Supported' },
  PackageType: { software: 'Software', 'helm-chart': 'Helm chart' },
  PlatformCategory: { physical: 'Physical', vm: 'VM', cluster: 'Cluster', managed: 'Managed service', appliance: 'Appliance', other: 'Other' },
  SupportEndRule: { vendor: 'Vendor date', 'n-minus-2': 'N−2 rule' },
  WorkFilter: {
    all: 'All work',
    feature: 'Feature',
    maintenance: 'Maintenance',
    unplanned: 'Unplanned',
    maintenance_unplanned: 'Maintenance + unplanned',
  },
  JiraWorkType: { feature: 'Feature', maintenance: 'Maintenance', unplanned: 'Unplanned' },
  FindingCode: { support_ended: 'Support ended', eol: 'EOL', support_ends_soon: 'Support ends within 6 months', extended: 'Extended support' },
  BusinessCriticality: { not_assessed: 'Not assessed', low: 'Low', moderate: 'Moderate', high: 'High', critical: 'Critical' },
  ObservabilityCoverage: { not_assessed: 'Not assessed' },
  DocumentationCoverage: { not_assessed: 'Not assessed' },
  StaffProficiency: { not_assessed: 'Not assessed' },
  SinglePointOfFailure: { not_assessed: 'Not assessed' },
  CustomerFacing: { not_assessed: 'Not assessed', no: 'No', yes: 'Yes' },
  FocusRule: {
    critical_lifecycle: 'Critical with lifecycle risk',
    likely_unsupported: 'Support unknown, release line likely unsupported',
    critical_resilience: 'Critical with a single point of failure or thin observability',
    jira_strain: 'Heavy Jira activity',
    assessment_gap: 'Assessment incomplete',
  },
  FocusFactCode: { business_criticality: 'Business criticality', tickets: 'Tickets', unplanned: 'Unplanned', release_line: 'Release line' },
  ReleaseLineTier: { quiet: 'Quiet line', likely_unsupported: 'Likely unsupported' },
  UpgradeBand: {
    past_end: 'Past support end or EOL',
    ends_soon: 'Support ends within 6 months',
    likely_unsupported: 'Likely unsupported',
    update: 'Other confirmed updates',
  },
}

export const PROVIDERS = [
  {
    provider: 'endoflife',
    label: 'endoflife.date',
    kinds: ['lifecycle', 'release'],
    takes_key: true,
    key_hint: 'product, e.g. rhel',
    description: 'Community-maintained support dates.',
    key_label: 'endoflife.date product',
    package_types: ['software'],
    fills: [],
    also_release: true,
  },
  {
    provider: 'manual',
    label: 'Manual',
    kinds: ['lifecycle'],
    takes_key: false,
    key_hint: '',
    description: 'You enter the dates.',
    key_label: '',
    package_types: ['software'],
    fills: [],
    also_release: false,
  },
  {
    provider: 'github',
    label: 'GitHub releases',
    kinds: ['release'],
    takes_key: true,
    key_hint: 'owner/repo',
    description: 'Releases on GitHub.',
    key_label: 'GitHub repository (owner/repo)',
    package_types: ['software'],
    fills: [],
    also_release: false,
  },
  {
    provider: 'k3s-channels',
    label: 'K3s release channels',
    kinds: ['release'],
    takes_key: false,
    key_hint: '',
    description: 'K3s channels.',
    key_label: '',
    package_types: ['software'],
    fills: [],
    also_release: false,
  },
  {
    provider: 'helm',
    label: 'Helm repository index',
    kinds: ['release'],
    takes_key: false,
    key_hint: '',
    description: 'Chart index.',
    key_label: '',
    package_types: ['helm-chart'],
    fills: [],
    also_release: false,
  },
  {
    provider: 'artifacthub',
    label: 'Artifact Hub',
    kinds: ['release'],
    takes_key: true,
    key_hint: 'repository/chart',
    description: 'Chart versions from Artifact Hub.',
    key_label: 'Artifact Hub package (repository/chart)',
    package_types: ['helm-chart'],
    fills: ['chart_repo_url', 'chart_name'],
    also_release: false,
  },
  {
    provider: 'anitya',
    label: 'release-monitoring.org',
    kinds: ['release'],
    takes_key: true,
    key_hint: 'project ID, e.g. 22896',
    description: 'Release monitoring.',
    key_label: 'release-monitoring.org project ID',
    package_types: ['software'],
    fills: [],
    also_release: false,
  },
]

/** Summary cards (D-30), all zero unless a test overrides them. */
export const SUMMARY = (['red', 'amber', 'update', 'gray'] as const).map((status) => ({
  status,
  count: 0,
  total: 0,
  names: [] as string[],
  more: 0,
  parts: [] as { kind: 'platform' | 'service' | 'software'; count: number }[],
}))

export const META = {
  snapshot_id: 's1',
  assessment_date: '2026-12-24',
  generated_at: '2026-12-24T10:00:00Z',
  evidence_refreshed_at: null,
  build_warnings: [],
  teams: [
    { team_id: 'unassigned', display_name: 'Unassigned' },
    { team_id: 'ops', display_name: 'Ops' },
  ],
}

export interface Call {
  method: string
  path: string
  params: URLSearchParams
  body: unknown
}

type Handler = (call: Call) => { status?: number; body: unknown } | unknown

/** Mock `fetch` by "METHOD /path" (path without /api/v1 or query). */
export const ENVIRONMENTS = {
  values: ['production', 'staging', 'development', 'test'],
  revision: 0,
  updated_by: null,
  updated_at: null,
  in_use: [],
  service_revisions: {},
}

export function mockApi(routes: Record<string, Handler>) {
  const calls: Call[] = []
  const all: Record<string, Handler> = {
    'GET /labels': () => LABELS,
    'GET /report/status': () => META,
    'GET /teams': () => [],
    'GET /products': () => [],
    'GET /platforms': () => [],
    'GET /services': () => [],
    'GET /evidence/status': () => null,
    'GET /evidence/providers': () => PROVIDERS,
    'GET /catalog/summary': () => [],
    'GET /settings/environments': () => ENVIRONMENTS,
    ...routes,
  }
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'http://test')
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const method = init?.method ?? 'GET'
    const call: Call = {
      method,
      path,
      params: url.searchParams,
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    }
    calls.push(call)
    const handler = all[`${method} ${path}`]
    if (!handler) return new Response(JSON.stringify({ detail: `no mock for ${method} ${path}` }), { status: 404 })
    const out = handler(call) as { status?: number; body?: unknown } | unknown
    const wrapped = out && typeof out === 'object' && 'status' in out && 'body' in out
    const status = wrapped ? ((out as { status?: number }).status ?? 200) : 200
    const body = wrapped ? (out as { body: unknown }).body : out
    return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
  })
  vi.stubGlobal('fetch', fetchMock)
  return { calls, find: (m: string, p: string) => calls.filter((c) => c.method === m && c.path === p) }
}

export let currentLocation = ''
function LocationProbe() {
  const loc = useLocation()
  currentLocation = `${loc.pathname}${loc.search}`
  return null
}

export function renderApp(path: string, extra?: ReactNode) {
  const client = makeQueryClient()
  const router = createMemoryRouter(
    [
      {
        id: 'test-root',
        element: (
          <>
            <Outlet />
            <LocationProbe />
            {extra}
          </>
        ),
        children: routes,
      },
    ],
    { initialEntries: [path] },
  )
  return render(
    <Providers client={client}>
      <RouterProvider router={router} />
    </Providers>,
  )
}

export function inst(over: Record<string, unknown> = {}) {
  return {
    installation_id: 'db',
    kind: 'software',
    parent_installation_id: null,
    product_id: 'postgresql',
    product_display_name: 'PostgreSQL',
    recorded_version: '15.2',
    version_complete: true,
    provenance: 'manual',
    evidence_validity: 'valid',
    owner_chart_installation_id: null,
    is_os_layer: false,
    lifecycle_status: 'supported',
    lifecycle_provider: null,
    support_ends_band: 'green',
    support_end_date: '2027-11-11',
    support_end_rule: 'vendor',
    currency_band: 'green',
    release_provider: null,
    update_to: null,
    sort_key: [],
    ...over,
  }
}

export const ROLLUP = { red_count: 1, amber_count: 0, green_count: 2, gray_count: 0, confirmed_update_count: 1 }
export const ASSESSMENT = {
  business_criticality: 'not_assessed',
  observability_coverage: 'not_assessed',
  documentation_coverage: 'not_assessed',
  staff_proficiency: 'not_assessed',
  single_point_of_failure: 'not_assessed',
  notes: null,
  assessed_at: null,
}

const month = (m: number, counts: [number, number, number, number] = [0, 0, 0, 0]) => {
  const total = counts.reduce((a, b) => a + b, 0)
  const types = ['feature', 'maintenance', 'unplanned', 'unspecified'] as const
  return {
    month: `2026-${String(m).padStart(2, '0')}-01`,
    ticket_count: total,
    work_mix: types.map((work_type, i) => ({
      work_type,
      count: counts[i],
      percent: total ? Math.round((100 * counts[i]) / total) : 0,
    })),
  }
}

/** Completed work by month (D-46, on Completed work since D-53), as the backend sends it. */
export function workByMonth(over: Record<string, unknown> = {}) {
  const months = Array.from({ length: 12 }, (_, i) => month(i + 1))
  months[0] = month(1, [1, 2, 1, 0])
  months[9] = month(10, [0, 6, 4, 0])
  return {
    first_month: '2026-01-01',
    last_month: '2026-12-01',
    ticket_count: 14,
    months,
    quarters: [
      { first_month: '2026-01-01', last_month: '2026-03-01', ticket_count: 4, unplanned_count: 1, unplanned_percent: 25 },
      { first_month: '2026-04-01', last_month: '2026-06-01', ticket_count: 0, unplanned_count: 0, unplanned_percent: 0 },
      { first_month: '2026-07-01', last_month: '2026-09-01', ticket_count: 0, unplanned_count: 0, unplanned_percent: 0 },
      { first_month: '2026-10-01', last_month: '2026-12-01', ticket_count: 10, unplanned_count: 4, unplanned_percent: 40 },
    ],
    ...over,
  }
}

const cell = (band: string, platform_count = 0, service_count = 0) => ({
  band,
  count: platform_count + service_count,
  platform_count,
  service_count,
})
const riskRow = (business_criticality: string, cells: ReturnType<typeof cell>[]) => ({
  business_criticality,
  cells,
  count: cells.reduce((n, c) => n + c.count, 0),
})

/** Risk by criticality (D-53): Critical 2 EOL (1 platform, 1 service), High 5 EOL, Not assessed 1 Ends soon. */
export const RISK = [
  riskRow('critical', [cell('red', 1, 1), cell('amber'), cell('green'), cell('gray', 0, 1)]),
  riskRow('high', [cell('red', 5), cell('amber'), cell('green'), cell('gray')]),
  riskRow('moderate', [cell('red'), cell('amber'), cell('green', 1), cell('gray')]),
  riskRow('low', [cell('red'), cell('amber'), cell('green'), cell('gray')]),
  riskRow('not_assessed', [cell('red', 1), cell('amber', 1), cell('green'), cell('gray')]),
]

const rv = (product_id: string, name: string, version: string, band: string, end: string | null, count = 1, months: number | null = null) => ({
  product_id,
  product_display_name: name,
  version,
  support_ends_band: band,
  support_end_date: end,
  months_past_end: months,
  record_count: count,
})

/** Roadmap at a glance (D-53): 10 records past end, OpenShift 4.20 in Q2 2027, two versions in Q4 2027. */
export const GLANCE = [
  { kind: 'past_end', label: 'Past end', record_count: 10, platform_count: 8, service_count: 2, versions: [rv('postgresql', 'PostgreSQL', '9.0', 'red', '2015-10-08', 1, 134), rv('centos', 'CentOS', '7.9', 'red', '2024-06-30', 5, 29)] },
  { kind: 'quarter', label: 'Q1 2027', record_count: 0, platform_count: 0, service_count: 0, versions: [] },
  { kind: 'quarter', label: 'Q2 2027', record_count: 1, platform_count: 1, service_count: 0, versions: [rv('openshift', 'OpenShift', '4.20', 'amber', '2027-04-21')] },
  { kind: 'quarter', label: 'Q3 2027', record_count: 0, platform_count: 0, service_count: 0, versions: [] },
  { kind: 'quarter', label: 'Q4 2027', record_count: 2, platform_count: 1, service_count: 1, versions: [rv('postgresql', 'PostgreSQL', '15', 'green', '2027-11-11'), rv('rhel', 'RHEL', '9.4', 'green', '2027-12-01')] },
  { kind: 'later', label: '2028+', record_count: 0, platform_count: 0, service_count: 0, versions: [] },
]

const QUARTERS = ['Q1', 'Q2', 'Q3', 'Q4'].map((q, n) => ({
  label: `${q} 2027`,
  first_day: `2027-${String(n * 3 + 1).padStart(2, '0')}-01`,
  last_day: ['2027-03-31', '2027-06-30', '2027-09-30', '2027-12-31'][n],
}))

const row = (over: Record<string, unknown>) => ({
  business_criticality: null,
  past_end_count: 0,
  oldest_months_past_end: null,
  no_date_count: 0,
  past_end: [],
  quarters: [[], [], [], []],
  later: [],
  ...over,
})

/** Support roadmap (D-53): IRRd (a service), CentOS (OS), OpenShift (orchestration), Other platforms. */
export const ROADMAP = {
  quarters: QUARTERS,
  later_label: '2028+',
  services: [
    row({
      kind: 'service',
      key: 'irrd',
      label: 'IRRd',
      business_criticality: 'high',
      records: [{ kind: 'service', record_id: 'irrd', display_name: 'IRRd' }],
      past_end_count: 2,
      oldest_months_past_end: 134,
      no_date_count: 1,
      past_end: [rv('postgresql', 'PostgreSQL', '9.0', 'red', '2015-10-08', 2, 134), rv('python', 'Python', '3.9', 'red', '2025-10-31', 2, 13)],
      quarters: [[], [], [], [rv('postgresql', 'PostgreSQL', '15', 'green', '2027-11-11', 1)]],
    }),
  ],
  platforms: [
    row({
      kind: 'os',
      key: 'centos',
      label: 'CentOS',
      records: ['a', 'b', 'c'].map((x) => ({ kind: 'platform', record_id: x, display_name: x })),
      past_end_count: 3,
      oldest_months_past_end: 29,
      past_end: [rv('centos', 'CentOS', '7.9', 'red', '2024-06-30', 3, 29)],
    }),
    row({
      kind: 'orchestration',
      key: 'openshift',
      label: 'OpenShift',
      records: ['o1', 'o2', 'o3', 'o4'].map((x) => ({ kind: 'platform', record_id: x, display_name: x })),
      past_end_count: 3,
      oldest_months_past_end: 25,
      past_end: [rv('openshift', 'OpenShift', '4.13', 'red', '2025-11-17', 3, 25)],
      quarters: [[], [rv('openshift', 'OpenShift', '4.20', 'amber', '2027-04-21'), rv('rhel', 'RHEL', '9.4', 'amber', '2027-05-31'), rv('etcd', 'etcd', '3.5', 'amber', '2027-06-01')], [], []],
      later: [rv('openshift', 'OpenShift', '4.22', 'green', '2029-03-01', 2)],
    }),
    row({
      kind: 'other',
      key: 'other',
      label: 'Other platforms',
      records: [{ kind: 'platform', record_id: 'appliance', display_name: 'appliance' }],
    }),
  ],
  platform_count: 8,
  service_count: 1,
}

const quarter = (first_month: string, last_month: string, unplanned_count: number, ticket_count: number) => ({
  first_month,
  last_month,
  unplanned_count,
  ticket_count,
  unplanned_percent: ticket_count ? Math.round((100 * unplanned_count) / ticket_count) : 0,
})

/** Unplanned work (D-53): Oct–Dec 2026 5 of 17, Jul–Sep 3 of 16. */
export const UNPLANNED = {
  latest: quarter('2026-10-01', '2026-12-01', 5, 17),
  previous: quarter('2026-07-01', '2026-09-01', 3, 16),
}

/** By team (D-53): Ops, then Unassigned with two records; Network has no tickets. */
export const BY_TEAM = [
  {
    team_id: 'ops',
    display_name: 'Ops',
    record_count: 8,
    platform_count: 6,
    service_count: 2,
    eol_count: 7,
    ends_soon_count: 1,
    work: quarter('2026-10-01', '2026-12-01', 5, 16),
    records: [],
  },
  {
    team_id: 'net',
    display_name: 'Network',
    record_count: 1,
    platform_count: 1,
    service_count: 0,
    eol_count: 0,
    ends_soon_count: 0,
    work: quarter('2026-10-01', '2026-12-01', 0, 0),
    records: [],
  },
  {
    team_id: 'unassigned',
    display_name: 'Unassigned',
    record_count: 2,
    platform_count: 1,
    service_count: 1,
    eol_count: 2,
    ends_soon_count: 0,
    work: quarter('2026-10-01', '2026-12-01', 1, 3),
    records: [
      { kind: 'platform', record_id: 'irrd-sjc-vm', display_name: 'irrd-sjc' },
      { kind: 'service', record_id: 'irrd-sea', display_name: 'irrd.sea' },
    ],
  },
]

/** A Summary view (D-53) as `GET /report/home` sends it; override any part. */
export function homeView(over: Record<string, unknown> = {}) {
  return {
    meta: META,
    headline: null,
    summary: {
      statuses: [
        { status: 'red', count: 9, platform_count: 7, service_count: 2 },
        { status: 'amber', count: 1, platform_count: 1, service_count: 0 },
        { status: 'update', count: 11, platform_count: 8, service_count: 3 },
        { status: 'gray', count: 1, platform_count: 0, service_count: 1 },
      ],
      record_count: 11,
      platform_count: 8,
      service_count: 3,
      installation_count: 20,
      dated_installation_count: 16,
    },
    glance: GLANCE,
    unplanned: UNPLANNED,
    by_team: BY_TEAM,
    risk_by_criticality: RISK,
    customer_facing: {
      rows: [
        {
          service_id: 'rrdp',
          display_name: 'RRDP',
          business_criticality: 'critical',
          support_ends_band: 'gray',
          software: { red_count: 0, amber_count: 0, green_count: 0, gray_count: 2, confirmed_update_count: 0 },
          versions: [
            { name: 'RRDP 1.0', support_ends_band: 'gray', support_end_date: null },
            { name: 'nginx 1.20', support_ends_band: 'gray', support_end_date: null },
          ],
          hosts: [
            { platform_id: 'a-vm', display_name: 'a-vm', support_ends_band: 'green', past_end: [] },
            {
              platform_id: 'b-vm',
              display_name: 'b-vm',
              support_ends_band: 'red',
              past_end: [{ name: 'CentOS 7.9', support_ends_band: 'red', support_end_date: '2024-06-30' }],
            },
          ],
          host_past_end_count: 1,
        },
        {
          service_id: 'irrd',
          display_name: 'IRRd',
          business_criticality: 'high',
          support_ends_band: 'red',
          software: { red_count: 2, amber_count: 0, green_count: 0, gray_count: 1, confirmed_update_count: 2 },
          versions: [
            { name: 'PostgreSQL 9.0', support_ends_band: 'red', support_end_date: '2015-10-08' },
            { name: 'Python 3.9', support_ends_band: 'red', support_end_date: '2025-10-31' },
            { name: 'IRRd 4.2', support_ends_band: 'gray', support_end_date: null },
          ],
          hosts: [
            {
              platform_id: 'irrd-sea-vm',
              display_name: 'irrd.sea',
              support_ends_band: 'red',
              past_end: [{ name: 'CentOS 7.9', support_ends_band: 'red', support_end_date: '2024-06-30' }],
            },
          ],
          host_past_end_count: 1,
        },
      ],
      service_count: 3,
      not_assessed_count: 1,
    },
    ...over,
  }
}

const upgrade = (over: Record<string, unknown>) => ({
  band: 'past_end',
  product_id: 'centos',
  product_display_name: 'CentOS',
  version: '7.9',
  lifecycle_status: 'eol',
  support_ends_band: 'red',
  support_end_date: '2024-06-30',
  months: 29,
  release_line_chip: null,
  update_to: null,
  update_to_url: null,
  update_basis: 'upstream',
  chart_version: null,
  business_criticality: 'critical',
  installation_count: 3,
  records: [
    { kind: 'platform', record_id: 'db1', display_name: 'DB1' },
    { kind: 'platform', record_id: 'db2', display_name: 'DB2' },
  ],
  ...over,
})

/** Upgrades due (D-53): 7 versions, the first 5 by band. */
export const UPGRADES = {
  count: 7,
  groups: [
    {
      band: 'past_end',
      count: 3,
      rows: [
        upgrade({}),
        upgrade({
          product_id: 'nginx',
          product_display_name: 'nginx',
          version: '1.20.1',
          support_ends_band: 'gray',
          support_end_date: null,
          months: null,
          update_to: '1.28.0',
          update_to_url: 'https://nginx.org/1.28.0',
          business_criticality: 'high',
          installation_count: 1,
          records: [{ kind: 'service', record_id: 'irrd', display_name: 'IRRd' }],
        }),
      ],
    },
    {
      band: 'ends_soon',
      count: 1,
      rows: [
        upgrade({
          band: 'ends_soon',
          product_id: 'rhel',
          product_display_name: 'RHEL',
          version: '8.10',
          lifecycle_status: 'supported',
          support_ends_band: 'amber',
          support_end_date: '2027-03-31',
          months: 3,
          update_to: '9.6',
          update_to_url: null,
        }),
      ],
    },
    {
      band: 'likely_unsupported',
      count: 1,
      rows: [
        upgrade({
          band: 'likely_unsupported',
          product_id: 'irrd',
          product_display_name: 'IRRd',
          version: 'v4.2.7',
          lifecycle_status: 'unknown',
          support_ends_band: 'gray',
          support_end_date: null,
          months: null,
          release_line_chip: '4.2 line: no release in 14 months',
          update_to: '4.5.6',
          update_to_url: 'https://gh/irrd/4.5.6',
        }),
      ],
    },
    {
      band: 'update',
      count: 2,
      rows: [
        upgrade({
          band: 'update',
          product_id: 'prometheus',
          product_display_name: 'Prometheus',
          version: '3.17.0',
          lifecycle_status: 'supported',
          support_ends_band: 'gray',
          support_end_date: null,
          months: null,
          update_to: 'v3.18.0',
          update_to_url: null,
          update_basis: 'chart',
          chart_version: '96.10.0',
        }),
      ],
    },
  ],
}

/** A Priorities view (D-53) as `GET /report/priorities` sends it; override any part. */
export function prioritiesView(over: Record<string, unknown> = {}) {
  return {
    meta: META,
    record_count: 11,
    gaps: { support_dates: 4, criticality: 2, other_dimensions: 9, jira_component: 0, total: 15 },
    focus_all: false,
    focus_expanded: false,
    focus_count: 0,
    focus_page: { page: 1, page_size: 5, total: 0 },
    focus_groups: [],
    roadmap: ROADMAP,
    upgrades: UPGRADES,
    ...over,
  }
}
