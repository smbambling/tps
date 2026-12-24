import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, useLocation } from 'react-router'
import { vi } from 'vitest'

import { AppRoutes, Providers } from '@/App'
import { makeQueryClient } from '@/lib/queryClient'

export const LABELS = {
  LifecycleStatus: { supported: 'Supported', maintenance: 'Maintenance', extended: 'Extended', eol: 'EOL', unknown: 'Unknown' },
  SupportEndsBand: { red: 'Red', amber: 'Amber', green: 'Green', gray: 'Gray' },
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
  BusinessCriticality: { not_assessed: 'Not assessed', low: 'Low' },
  ObservabilityCoverage: { not_assessed: 'Not assessed' },
  DocumentationCoverage: { not_assessed: 'Not assessed' },
  StaffProficiency: { not_assessed: 'Not assessed' },
  SinglePointOfFailure: { not_assessed: 'Not assessed' },
  FocusRule: {
    critical_lifecycle: 'Critical with lifecycle risk',
    critical_resilience: 'Critical with a single point of failure or thin observability',
    jira_strain: 'Heavy Jira activity',
    assessment_gap: 'Assessment incomplete',
  },
  FocusFactCode: { business_criticality: 'Business criticality', tickets: 'Tickets', unplanned: 'Unplanned' },
}

export const PROVIDERS = [
  { provider: 'endoflife', label: 'endoflife.date', kinds: ['lifecycle', 'release'], takes_key: true, key_hint: 'product, e.g. rhel' },
  { provider: 'manual', label: 'Manual', kinds: ['lifecycle'], takes_key: false, key_hint: '' },
  { provider: 'github', label: 'GitHub releases', kinds: ['release'], takes_key: true, key_hint: 'owner/repo' },
  { provider: 'k3s-channels', label: 'K3s release channels', kinds: ['release'], takes_key: false, key_hint: '' },
]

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
  return render(
    <Providers client={client}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
        <LocationProbe />
        {extra}
      </MemoryRouter>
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
