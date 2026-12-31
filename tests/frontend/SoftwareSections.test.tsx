import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { inst, META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

beforeEach(() => sessionStorage.clear())

/** D-81 (M67): the Software page groups by kind and links images to what's inside them. */

const PYTHON = inst({
  installation_id: 'py',
  product_id: 'python',
  product_display_name: 'Python',
  recorded_version: '3.12.16',
  image_installation_id: 'irrd-iad:py-image',
  image_reference: 'python:3.12.16-slim',
})
const IMAGE = inst({
  installation_id: 'irrd-iad:py-image',
  kind: 'base_image',
  product_id: 'python-image',
  product_display_name: 'python',
  recorded_version: '3.12.16-slim',
  image_installation_id: 'irrd-iad:py-image',
  lifecycle_note: 'From the products inside it: the earliest support end among them',
  support_end_date: '2028-10-31',
  support_from: 'Python 3.12.16',
})
const CONTENTS = [
  {
    installation_id: 'py',
    product_id: 'python',
    name: 'Python',
    version: '3.12.16',
    lifecycle_status: 'supported',
    support_ends_band: 'green',
    is_os_layer: false,
  },
  {
    installation_id: 'deb',
    product_id: 'debian',
    name: 'Debian',
    version: '13',
    lifecycle_status: 'supported',
    support_ends_band: 'green',
    is_os_layer: true,
  },
]

function usage(installation: unknown, owner: string, contents: unknown[] = []) {
  return {
    owner_type: 'instance',
    owner_id: owner,
    owner_display_name: owner === 'irrd-iad' ? 'IRRd IAD' : 'IRRd SEA',
    service_id: 'irrd',
    service_display_name: 'IRRd',
    team_id: 'net',
    installation,
    contents,
  }
}

function row(id: string, name: string, kind: string, over: Record<string, unknown> = {}) {
  return {
    product_id: id,
    display_name: name,
    package_type: kind,
    kind_group: kind,
    has_source: true,
    chart_deprecated: false,
    chart_page_url: null,
    installation_count: 1,
    most_at_risk: inst({ product_id: id, product_display_name: name }),
    installations: [],
    ...over,
  }
}

const ROWS = [
  row('zlib', 'zlib', 'software'),
  row('python', 'Python', 'software', {
    installation_count: 2,
    most_at_risk: PYTHON,
    installations: [usage(PYTHON, 'irrd-iad'), usage(PYTHON, 'irrd-sea')],
  }),
  row('rrdp', 'RRDP', 'helm-chart'),
  row('python-image', 'python', 'image', {
    most_at_risk: IMAGE,
    installations: [usage(IMAGE, 'irrd-iad', CONTENTS)],
  }),
]

function view(over: Record<string, unknown> = {}) {
  return {
    meta: META,
    summary: SUMMARY,
    status: null,
    installation_rollup: ROLLUP,
    focus_count: 0,
    page: { page: 1, page_size: 50, total: 4 },
    kind_counts: { software: 2, 'helm-chart': 1, image: 1 },
    rows: ROWS,
    ...over,
  }
}

function headings() {
  return screen.getAllByRole('rowheader').map((h) => h.textContent)
}

test('sections in the backend order with their counts', async () => {
  mockApi({ 'GET /report/overview/software': () => view() })
  renderApp('/software')
  await screen.findByRole('table')
  expect(headings()).toEqual(['Software2', 'Helm charts1', 'Container images1'])
  // The first section's heading and header row are the thead; its rows follow.
  const thead = document.querySelector('thead')!
  expect(within(thead).getAllByRole('row').map((r) => r.textContent?.split(/\d/)[0])).toEqual(['Software', 'ProductInstallsVersionLifecycleSupport endsActions'])
  const software = screen.getByRole('rowgroup', { name: 'Software' })
  expect(within(software).getAllByRole('row').map((r) => r.textContent?.split(/\d/)[0])).toEqual(['zlib', 'Python'])
  expect(within(screen.getByRole('rowgroup', { name: 'Container images' })).getByRole('link', { name: 'python' })).toBeInTheDocument()
})

test('D-88: every section repeats the same column header row under its heading; only the first sticks', async () => {
  mockApi({ 'GET /report/overview/software': () => view() })
  renderApp('/software')
  await screen.findByRole('table')
  const heads = (el: HTMLElement) =>
    within(el)
      .getAllByRole('columnheader')
      .map((h) => h.textContent)
  const first = heads(document.querySelector('thead')!)
  expect(first).toEqual(['', 'Product', 'Installs', 'Version', 'Lifecycle', 'Support ends', 'Actions'])
  for (const name of ['Helm charts', 'Container images']) {
    const group = screen.getByRole('rowgroup', { name })
    const rows = within(group).getAllByRole('row')
    expect(rows[0]).toHaveTextContent(name)
    expect(heads(rows[1])).toEqual(first)
    expect(within(rows[1]).getByRole('columnheader', { name: /Product/ })).toHaveClass('static')
  }
})

test('column sorting sorts within each section', async () => {
  mockApi({ 'GET /report/overview/software': () => view() })
  renderApp('/software?sort=name')
  await screen.findByRole('table')
  const names = within(screen.getByRole('rowgroup', { name: 'Software' }))
    .getAllByRole('link')
    .map((a) => a.textContent)
    .filter(Boolean)
  expect(names.slice(0, 2)).toEqual(['Python', 'zlib'])
  expect(headings()[0]).toBe('Software2')
})

test('a section continued on the next page repeats its heading with the full count', async () => {
  mockApi({
    'GET /report/overview/software': () =>
      view({
        page: { page: 2, page_size: 1, total: 4 },
        kind_counts: { software: 2, 'helm-chart': 1, image: 1 },
        rows: [ROWS[1]],
      }),
  })
  renderApp('/software?page=2')
  await screen.findByRole('table')
  expect(headings()).toEqual(['Software2'])
})

test('Kind narrows to one section; empty and filtered states are unchanged', async () => {
  mockApi({
    'GET /report/overview/software': () =>
      view({ kind: 'image', kind_counts: { image: 1 }, rows: [ROWS[3]], page: { page: 1, page_size: 50, total: 1 } }),
  })
  renderApp('/software?kind=image')
  await screen.findByRole('table')
  expect(headings()).toEqual(['Container images1'])
})

test('Kind quick chips carry every section\'s count and toggle the filter', async () => {
  const api = mockApi({ 'GET /report/overview/software': () => view() })
  renderApp('/software')
  await screen.findByRole('table')
  const chips = ['Software', 'Helm charts', 'Container images'].map((n) =>
    screen.getByRole('button', { name: new RegExp(`^${n}`) }),
  )
  expect(chips.map((c) => c.textContent)).toEqual(['Software2', 'Helm charts1', 'Container images1'])
  await userEvent.click(chips[1])
  expect(api.find('GET', '/report/overview/software').at(-1)!.params.get('kind')).toBe('helm-chart')
  expect(chips[1]).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(chips[1])
  expect(api.find('GET', '/report/overview/software').at(-1)!.params.get('kind')).toBeNull()
})

test('no rows shows the empty state and no section heading', async () => {
  mockApi({
    'GET /report/overview/software': () => view({ rows: [], kind_counts: {}, page: { page: 1, page_size: 50, total: 0 } }),
  })
  renderApp('/software')
  expect(await screen.findByText('No software installed yet')).toBeInTheDocument()
  expect(screen.queryAllByRole('rowheader')).toEqual([])
})

test("an image's expanded row lists what is inside it, the instances muted", async () => {
  mockApi({ 'GET /report/overview/software': () => view() })
  renderApp('/software')
  await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: 'Expand python' }))
  const inside = screen.getByLabelText('Inside: Python 3.12.16, Debian 13')
  const links = within(inside).getAllByRole('link')
  expect(links.map((a) => a.getAttribute('href'))).toEqual(['/products/python', '/products/debian'])
  expect(links[1]).toHaveAccessibleName('Debian 13 (distro): Supported, support ends Supported')
  const r = inside.closest('tr')!
  expect(r).toHaveTextContent('IRRd IRRd IAD')
})

test('a product inside an image names the image, the instances in its hover', async () => {
  mockApi({ 'GET /report/overview/software': () => view() })
  renderApp('/software')
  await screen.findByRole('table')
  await userEvent.click(screen.getByRole('button', { name: 'Expand Python' }))
  const chip = screen.getByText('in python:3.12.16-slim')
  const r = chip.closest('tr')!
  expect(r).not.toHaveTextContent('IRRd IAD')
  expect(chip.closest('[aria-label]')).toHaveAccessibleName(/^In python:3\.12\.16-slim on IRRd IAD, IRRd SEA\./)
})

test('an image row adds a muted "from" after Lifecycle and Support ends', async () => {
  mockApi({ 'GET /report/overview/software': () => view() })
  renderApp('/software')
  await screen.findByRole('table')
  const r = screen.getByRole('rowgroup', { name: 'Container images' }).querySelectorAll('tr')[2]
  expect(within(r as HTMLElement).getAllByText('from Python 3.12.16')).toHaveLength(2)
  // A product row has none.
  expect(within(screen.getByRole('rowgroup', { name: 'Software' })).queryByText(/^from /)).toBeNull()
})
