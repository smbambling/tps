import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { META, inst, mockApi, renderApp, SUMMARY } from './helpers'

beforeEach(() => sessionStorage.clear())

const RISK = {
  lifecycle_status: 'eol',
  support_ends_band: 'red',
  earliest_support_end_date: '2024-06-30',
  has_confirmed_update: false,
  update_count: 0,
  updates: [],
  unknown_evidence_count: 0,
  sort_key: [],
}
const ASSESSMENT = {
  business_criticality: 'low',
  observability_coverage: 'not_assessed',
  documentation_coverage: 'not_assessed',
  staff_proficiency: 'not_assessed',
  single_point_of_failure: 'not_assessed',
  notes: null,
  assessed_at: null,
}
const WORK = {
  record_type: 'service',
  record_id: 'irrd',
  display_name: 'IRRd',
  team_id: 'ops',
  ticket_count: 5,
  shared_ticket_count: 1,
  work_mix: [{ work_type: 'unplanned', count: 5, percent: 100 }],
  participant_count: 1,
  participants: ['ann'],
  driver_counts: {},
  instances: [],
}
const FINDING = {
  code: 'eol',
  installation_id: 'db',
  product_id: 'postgresql',
  product_display_name: 'PostgreSQL',
  recorded_version: '10.4',
  lifecycle_status: 'eol',
  support_ends_band: 'red',
  support_end_date: '2022-11-10',
  support_end_rule: 'vendor',
  instance_ids: ['irrd-sea'],
  instance_names: ['IRRd SEA'],
  installation_count: 1,
}

const SERVICE = {
  meta: { ...META, teams: [] },
  service: {
    ...RISK,
    service_id: 'irrd',
    display_name: 'IRRd',
    team_id: 'ops',
    team_name: 'Ops',
    jira_component: 'irrd',
    assessment: ASSESSMENT,
    instances: [
      {
        ...RISK,
        instance_id: 'irrd-sea',
        display_name: 'irrd-sea',
        hosting_platform_id: 'sea-vm',
        hosting_platform_name: 'SEA VM',
        environment: 'production',
        component_profile_id: 'p',
        profile_shared_with: [],
        installations: [inst({ recorded_version: '10.4', lifecycle_status: 'eol', support_ends_band: 'red' })],
      },
    ],
  },
  findings: [FINDING],
  focus: [
    {
      rule: 'jira_strain',
      default_visible: false,
      facts: [{ code: 'tickets', value: '5' }],
      findings: [],
    },
  ],
  work: WORK,
}

test('service detail shows status, findings, focus, instances and work, with links', async () => {
  mockApi({ 'GET /report/services/irrd': () => SERVICE })
  renderApp('/services/irrd')
  expect(await screen.findByRole('heading', { name: 'IRRd' })).toBeInTheDocument()
  expect(within(screen.getByLabelText('Status')).getByText('2024-06-30')).toBeInTheDocument()
  expect((await screen.findAllByLabelText('Lifecycle: EOL')).length).toBeGreaterThan(0)
  const attention = screen.getByRole('region', { name: 'Needs attention' })
  expect(within(attention).getByRole('link', { name: 'PostgreSQL' })).toHaveAttribute('href', '/products/postgresql')
  expect(screen.getByRole('region', { name: 'Where to focus' })).toHaveTextContent('Heavy Jira activity')
  expect(screen.getByRole('link', { name: 'SEA VM' })).toHaveAttribute('href', '/platforms/sea-vm')
  expect(screen.getByRole('region', { name: 'Completed work' })).toHaveTextContent('Unplanned 5 (100%)')
  expect(screen.getByRole('link', { name: 'Edit' })).toHaveAttribute('href', '/edit/service/irrd')
})

test('unknown record shows a not-found state', async () => {
  mockApi({ 'GET /report/platforms/nope': () => ({ status: 404, body: { detail: 'platform nope not found' } }) })
  renderApp('/platforms/nope')
  expect(await screen.findByRole('heading', { name: 'Record not found' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Back to Overview' })).toHaveAttribute('href', '/overview/platforms')
})

test('inventory search filters both lists and names open the detail page', async () => {
  mockApi({
    'GET /platforms': () => [
      { platform_id: 'sea-vm', display_name: 'SEA VM', category: 'vm', team_id: 'ops' },
      { platform_id: 'edge', display_name: 'Edge cluster', category: 'cluster', team_id: 'ops' },
    ],
    'GET /services': () => [{ service_id: 'irrd', display_name: 'IRRd', team_id: 'ops', instances: [] }],
  })
  renderApp('/inventory')
  expect(await screen.findByRole('link', { name: 'SEA VM' })).toHaveAttribute('href', '/platforms/sea-vm')
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search inventory' }), 'edge')
  expect(screen.queryByRole('link', { name: 'SEA VM' })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Edge cluster' })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'IRRd' })).not.toBeInTheDocument()
})

test('settings holds teams and Jira drivers; /teams redirects there', async () => {
  mockApi({
    'GET /jira/status': () => ({ ticket_count: 0, last_import: null, unattributed: [], unknown_drivers: [] }),
    'GET /jira/drivers': () => ({ values: ['Security'], revision: 1, updated_by: 'u', updated_at: null }),
  })
  renderApp('/teams')
  expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Teams' })).toBeInTheDocument()
  expect(await screen.findByRole('region', { name: 'Jira drivers' })).toBeInTheDocument()
})

test('home shows headline numbers, focus without repeating findings, and the full attention list', async () => {
  const rollup = { red_count: 1, amber_count: 0, green_count: 2, gray_count: 0, confirmed_update_count: 1 }
  mockApi({
    'GET /report/home': () => ({
      meta: { ...META, teams: [] },
      summary: SUMMARY.map((c) =>
        c.status === 'red'
          ? { ...c, count: 1, total: 3, names: ['IRRd'], parts: [{ kind: 'service' as const, count: 1 }] }
          : { ...c, total: 3 },
      ),
      platform_rollup: rollup,
      service_rollup: rollup,
      installation_rollup: rollup,
      kind: null,
      focus_all: false,
      focus_count: 1,
      focus_page: { page: 1, page_size: 10, total: 1 },
      needs_attention_count: 1,
      where_to_focus: [
        {
          item_type: 'service',
          item_id: 'irrd',
          display_name: 'IRRd',
          suggestions: [{ rule: 'critical_lifecycle', default_visible: true, facts: [], findings: [FINDING] }],
        },
      ],
      needs_attention: [{ item_type: 'service', item_id: 'irrd', display_name: 'IRRd', findings: [FINDING] }],
    }),
  })
  renderApp('/')
  expect(await screen.findByRole('heading', { name: 'Home' })).toBeInTheDocument()
  // A Home card links to the Overview tab holding its records, filtered to its status.
  const eol = await screen.findByRole('link', { name: /^EOL: 1 of 3 platforms and services/ })
  expect(eol).toHaveTextContent('IRRd')
  expect(eol).toHaveAttribute('href', '/overview/services?status=red')
  const focus = screen.getByRole('region', { name: /where to focus/i })
  expect(within(focus).getByText(/in Needs attention/)).toBeInTheDocument()
  expect(within(focus).queryByText(/PostgreSQL/)).not.toBeInTheDocument()
  const attention = screen.getByRole('region', { name: /needs attention/i })
  expect(within(attention).getByText(/PostgreSQL/)).toBeInTheDocument()
  expect(within(attention).getByRole('link', { name: 'IRRd' })).toHaveAttribute('href', '/services/irrd')
})

test('findings name instances by display name, drop the leading v, and use no middle dot (M22)', async () => {
  const f = { ...FINDING, recorded_version: 'v10.4' }
  mockApi({ 'GET /report/services/irrd': () => ({ ...SERVICE, findings: [f] }) })
  renderApp('/services/irrd')
  const attention = await screen.findByRole('region', { name: 'Needs attention' })
  expect(attention).toHaveTextContent('PostgreSQL10.4eol(2022-11-10)on IRRd SEA')
  expect(attention).toHaveTextContent('on IRRd SEA')
  expect(attention).not.toHaveTextContent('irrd-sea')
  expect(attention).not.toHaveTextContent('v10.4')
})

test('Home Needs attention reads as one line of text per finding (M22)', async () => {
  mockApi({
    'GET /report/home': () => ({
      meta: { ...META, teams: [] },
      summary: SUMMARY,
      kind: null,
      focus_all: false,
      focus_count: 0,
      focus_page: { page: 1, page_size: 10, total: 0 },
      needs_attention_count: 1,
      where_to_focus: [],
      needs_attention: [
        { item_type: 'service', item_id: 'irrd', display_name: 'IRRd', findings: [{ ...FINDING, recorded_version: 'v10.4' }] },
      ],
    }),
  })
  renderApp('/')
  const attention = await screen.findByRole('region', { name: /needs attention/i })
  expect(attention).toHaveTextContent('PostgreSQL 10.4: eol (2022-11-10) on IRRd SEA')
  expect(attention).not.toHaveTextContent('·')
})

test('instances sharing a software set show one software list headed by their names (M24)', async () => {
  const [one] = SERVICE.service.instances
  const instances = [
    { ...one, profile_shared_with: ['irrd-ams'] },
    { ...one, instance_id: 'irrd-ams', display_name: 'IRRd AMS', profile_shared_with: ['irrd-sea'] },
  ]
  mockApi({ 'GET /report/services/irrd': () => ({ ...SERVICE, service: { ...SERVICE.service, instances } }) })
  renderApp('/services/irrd')
  const set = await screen.findByRole('region', { name: 'All 2 instances run the same software' })
  expect(within(set).getByRole('list', { name: 'Instances' })).toHaveTextContent(/irrd-sea.*IRRd AMS/)
  expect(within(set).getAllByRole('table')).toHaveLength(1)
  expect(screen.queryByText(/irrd-ams/)).not.toBeInTheDocument()
})

test('hosted services show the support-ends band as a worded badge, not a bare shape (M22)', async () => {
  mockApi({
    'GET /report/platforms/sea-vm': () => ({
      meta: { ...META, teams: [] },
      platform: {
        ...RISK,
        platform_id: 'sea-vm',
        display_name: 'SEA VM',
        category: 'vm',
        platform_model: 'layered',
        team_id: 'ops',
        team_name: 'Ops',
        jira_component: null,
        assessment: ASSESSMENT,
        installations: [],
      },
      findings: [],
      focus: [],
      work: { ...WORK, record_type: 'platform', record_id: 'sea-vm', ticket_count: 0 },
      hosted: [
        {
          service_id: 'irrd',
          service_display_name: 'IRRd',
          instance_id: 'irrd-sea',
          instance_display_name: 'IRRd SEA',
          lifecycle_status: 'eol',
          support_ends_band: 'red',
        },
      ],
    }),
  })
  renderApp('/platforms/sea-vm')
  const hosted = await screen.findByRole('region', { name: 'Hosted services' })
  expect(within(hosted).getByLabelText('Support ends: EOL')).toHaveTextContent('EOL')
  expect(within(hosted).getByLabelText('Lifecycle: EOL')).toBeInTheDocument()
})
