import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { homeView, META, mockApi, prioritiesView, renderApp, RISK, ROADMAP, workByMonth } from './helpers'

// D-66: container images are their own kind on Priorities, Summary and Completed work.

beforeEach(() => sessionStorage.clear())

const IMAGE_ROW = {
  item_type: 'image',
  item_id: 'a-image',
  display_name: 'ops-age',
  business_criticality: 'high',
  rule: 'critical_lifecycle',
  chips: [],
  oldest_end_date: '2026-04-01',
  oldest_months: 8,
  oldest_past: true,
  why: [{ code: 'support_ended', support_ends_band: 'red', count: 1, text: '1 past end', versions: ['Alpine Linux 3.20.3: Support ended (2026-04-01)'] }],
  likely_unsupported: null,
  documentation: 'Basic',
  documentation_thin: true,
  observability: null,
  assessment_short: 'Basic docs',
  fold_label: 'Alpine Linux 3.20',
  members: ['a-image', 'b-image'].map((id) => ({ item_id: id, display_name: id, oldest_end_date: '2026-04-01', oldest_months: 8, oldest_past: true })),
}

const go = {
  product_id: 'go',
  product_display_name: 'Go',
  version: '1.23',
  support_ends_band: 'amber',
  support_end_date: '2027-02-11',
  months_past_end: null,
  record_count: 2,
  image_role: 'build',
}

const IMAGES = [
  {
    kind: 'image',
    key: 'golang-image',
    label: 'golang',
    business_criticality: null,
    records: ['a-image', 'b-image'].map((x) => ({ kind: 'image', record_id: x, display_name: x })),
    no_date_count: 0,
    quarters: [[go], [], [], []],
    later: [],
  },
  {
    kind: 'image',
    key: 'tools',
    label: 'Tools in images',
    business_criticality: null,
    records: [{ kind: 'image', record_id: 'a-image', display_name: 'a-image' }],
    no_date_count: 0,
    quarters: [[], [], [], []],
    later: [{ ...go, product_id: 'age', product_display_name: 'age', version: '1.2', support_end_date: '2029-02-01', image_role: null, record_count: 1 }],
  },
]

test('Kind offers Container images: sent as focus_kind=image, kept in the URL, rows say Container image and fold as images', async () => {
  const api = mockApi({
    'GET /report/priorities': (c) =>
      c.params.get('focus_kind') === 'image'
        ? prioritiesView({
            focus_kind: 'image',
            focus_count: 2,
            focus_row_count: 1,
            focus_page: { page: 1, page_size: 5, total: 1 },
            focus_groups: [{ rule: 'critical_lifecycle', record_count: 2, rows: [IMAGE_ROW] }],
          })
        : prioritiesView(),
  })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  await userEvent.click(within(section).getByRole('button', { name: 'Container images' }))
  await waitFor(() => expect(api.find('GET', '/report/priorities').at(-1)!.params.get('focus_kind')).toBe('image'))
  const row = await within(section).findByRole('row', { name: /^Alpine Linux 3\.20/ })
  expect(row).toHaveTextContent('2 container images')
  expect(within(row).getByRole('button', { name: /on 2 container images/ })).toBeInTheDocument()
  expect(JSON.parse(sessionStorage.getItem('tps:view:priorities')!)).toMatchObject({ focus_kind: 'image' })
})

test('an image that is not folded is named Container image and opens its platform page', async () => {
  mockApi({
    'GET /report/priorities': () =>
      prioritiesView({
        focus_count: 1,
        focus_page: { page: 1, page_size: 5, total: 1 },
        focus_groups: [{ rule: 'critical_lifecycle', record_count: 1, rows: [{ ...IMAGE_ROW, fold_label: null, members: [] }] }],
      }),
  })
  renderApp('/priorities')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  const link = await within(section).findByRole('link', { name: 'ops-age' })
  expect(link).toHaveAttribute('href', '/platforms/a-image')
  expect(link.closest('tr')).toHaveTextContent('Container image')
})

test('Kind from the URL: no container image says so', async () => {
  mockApi({ 'GET /report/priorities': (c) => prioritiesView({ focus_kind: c.params.get('focus_kind') ?? 'all' }) })
  renderApp('/priorities?focus_kind=image')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(within(section).getByRole('button', { name: 'Container images' })).toHaveAttribute('aria-pressed', 'true')
  expect(within(section).getByText('No container image matches a rule.')).toBeInTheDocument()
})

test('Every record with upgrade work names container images and opens Platforms filtered to Container image', async () => {
  mockApi({ 'GET /report/priorities': () => prioritiesView({ upgrade_image_count: 2 }) })
  renderApp('/priorities?team_id=ops')
  const section = await screen.findByRole('region', { name: /^Where to focus/ })
  expect(within(section).getByText(/Every record with upgrade work/)).toHaveTextContent('9 platforms, 2 container images, 2 services')
  expect(within(section).getByRole('link', { name: '2 container images' })).toHaveAttribute(
    'href',
    '/platforms?status=&team_id=ops&q=&page=&criticality=&software=&version=&category=image&upgrades=1',
  )
})

test('the Support roadmap groups container images by base image; build stages are named in the hover', async () => {
  mockApi({ 'GET /report/priorities': () => prioritiesView({ roadmap: { ...ROADMAP, images: IMAGES, image_count: 2 } }) })
  renderApp('/priorities?team_id=ops')
  const panel = await screen.findByRole('region', { name: /^Support roadmap/ })
  expect(panel).toHaveTextContent('Container images by base image2 container images')
  const golang = within(panel).getByRole('link', { name: 'golang: open Platforms filtered to Container image and golang' })
  expect(golang).toHaveAttribute('href', '/platforms?status=&team_id=ops&q=&page=&criticality=&software=golang-image&version=&category=image&upgrades=')
  const row = golang.closest('tr')!
  expect(row).toHaveTextContent('golang2 container images')
  expect(within(row).getAllByLabelText('Go 1.23: support ends 2027-02-11 on 2 container images, in a build stage')[0]).toBeInTheDocument()
  const tools = within(panel).getByRole('link', { name: 'Tools in images: open Platforms filtered to Container image' })
  expect(tools).toHaveAttribute('href', '/platforms?status=&team_id=ops&q=&page=&criticality=&software=&version=&category=image&upgrades=')
  expect(tools.closest('tr')).toHaveTextContent('Tools in images1 container image')
})

test('Summary: counts split by kind in their names; a count of images only opens Platforms filtered to Container image', async () => {
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'ops' }))
  const risk = RISK.map((r) =>
    r.business_criticality === 'low'
      ? { ...r, count: 2, cells: r.cells.map((c) => (c.band === 'red' ? { ...c, count: 2, platform_count: 0, image_count: 2, service_count: 0 } : c)) }
      : r,
  )
  mockApi({ 'GET /report/home': () => homeView({ risk_by_criticality: risk }) })
  renderApp('/')
  const panel = await screen.findByRole('region', { name: /^Risk by criticality/ })
  expect(await within(panel).findByRole('link', { name: '2 Low EOL: 0 platforms, 2 container images, 0 services' })).toHaveAttribute(
    'href',
    '/platforms?status=red&team_id=ops&q=&page=&criticality=low&software=&version=&category=image&upgrades=',
  )
})

test('Completed work: the Kind control is sent as kind, shows as a removable filter, and rows say Container image', async () => {
  const image = {
    record_type: 'image',
    record_id: 'a-image',
    display_name: 'ops-age',
    team_id: 'ops',
    ticket_count: 3,
    shared_ticket_count: 0,
    work_mix: [{ work_type: 'maintenance', count: 3, percent: 100 }],
    participant_count: 1,
    participants: ['Ana'],
    driver_counts: {},
    instances: [],
  }
  const api = mockApi({
    'GET /report/completed-work': (c) => ({ meta: META, work_type: 'all', kind: c.params.get('kind') ?? 'all', sort: 'most_tickets', by_month: workByMonth(), rows: [image] }),
  })
  renderApp('/work')
  const link = await screen.findByRole('link', { name: 'ops-age' })
  expect(link).toHaveAttribute('href', '/platforms/a-image')
  expect(link.closest('td')).toHaveTextContent('Container image')
  const kind = screen.getByRole('group', { name: 'Kind' })
  expect(within(kind).getAllByRole('button').map((b) => b.textContent)).toEqual(['All', 'Platforms', 'Container images', 'Services'])
  await userEvent.click(within(kind).getByRole('button', { name: 'Container images' }))
  await waitFor(() => expect(api.find('GET', '/report/completed-work').at(-1)!.params.get('kind')).toBe('image'))
  await userEvent.click(screen.getByRole('button', { name: /Remove filter Kind: Container images/ }))
  await waitFor(() => expect(api.find('GET', '/report/completed-work').at(-1)!.params.get('kind')).toBeNull())
})
