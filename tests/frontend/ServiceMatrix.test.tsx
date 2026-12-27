import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { META, ROLLUP, inst, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const instance = (id: string, name: string, over: Record<string, unknown> = {}) => ({
  instance_id: id,
  display_name: name,
  hosting_platform_id: `${id}-vm`,
  hosting_platform_name: `${name} VM`,
  environment: null,
  component_profile_id: 'p',
  profile_shared_with: [],
  lifecycle_status: 'eol',
  support_ends_band: 'red',
  has_confirmed_update: true,
  rollup: ROLLUP,
  updates: [
    { installation_id: 'web', product_display_name: 'nginx', recorded_version: '1.24', update_to: '1.24.9', update_basis: 'upstream', chart_version: null, newer_line_release: '1.26' },
  ],
  software: [
    inst({ product_display_name: 'PostgreSQL', recorded_version: '10.4', lifecycle_status: 'eol', support_ends_band: 'red', support_end_date: '2022-11-10', release_line: '10', newest_stable: '17.2', newer_line_release: '17.2', update_reason: 'Lifecycle: 10 support has ended, so 17.2 is the update' }),
    inst({ installation_id: 'web', product_id: 'nginx', product_display_name: 'nginx', recorded_version: '1.24', update_to: '1.24.9', release_line: '1.24', latest_in_line: '1.24.9', newest_stable: '1.26', newer_line_release: '1.26', line_maintained: true, update_reason: '3 of 4 older lines got patches after their successor, so only 1.24.x updates count' }),
  ],
  ...over,
})

const MATRIX = {
  meta: META,
  services: [
    {
      service_id: 'irrd',
      display_name: 'IRRD',
      team_id: 'ops',
      team_name: 'Ops',
      instances: [instance('irrd-sea', 'SEA'), instance('irrd-iad', 'IAD', { software: [], updates: [], rollup: { ...ROLLUP, red_count: 0, green_count: 0 } })],
    },
  ],
}

test('services × status: rollup per instance, no product columns, expand lists the software', async () => {
  const api = mockApi({ 'GET /report/service-matrix': () => MATRIX })
  renderApp('/matrix')
  const table = await screen.findByRole('table', { name: 'Service matrix' })
  const heads = within(table).getAllByRole('columnheader').map((h) => h.textContent)
  expect(heads).not.toContain('PostgreSQL')
  expect(heads.filter(Boolean)).toEqual(['Service / instance', 'Host', 'Lifecycle', 'Support ends', 'Software', 'Updates', 'Actions'])

  const sea = within(table).getByRole('row', { name: /SEA VM/ })
  expect(await within(sea).findByRole('img', { name: 'Lifecycle: EOL' })).toBeInTheDocument()
  expect(sea).toHaveTextContent('1 EOL')
  expect(sea).toHaveTextContent('2 Supported')
  expect(within(table).getByRole('row', { name: /IAD VM/ })).toHaveTextContent('No software')
  expect(within(table).queryByText('10.4')).not.toBeInTheDocument()

  await userEvent.click(within(table).getByRole('button', { name: 'Expand IRRD SEA' }))
  expect(within(table).getByText('10.4')).toBeInTheDocument()
  expect(within(table).getByText('→ 1.24.9')).toBeInTheDocument()
  // D-39: the newer line in grey parentheses, information only; the hover names the step.
  expect(within(table).getByRole('img', { name: 'Newer line: 1.26, information only' })).toHaveTextContent('(1.26)')
  expect(within(table).getByRole('img', { name: 'Newer line: 17.2, information only' })).toHaveTextContent('(17.2)')
  expect(within(table).getByLabelText(/^1\.24, update available to 1\.24\.9\. 3 of 4 older lines got patches/)).toBeInTheDocument()

  // The Updates count lists each product's update without expanding.
  expect(
    within(table).getAllByRole('button', { name: /^1 update for IRRD SEA: nginx 1\.24 → 1\.24\.9 \(1\.26\)$/ }),
  ).toHaveLength(1)

  // Expand all / Collapse all (only instances with software).
  await userEvent.click(screen.getByRole('button', { name: 'Collapse all' }))
  expect(within(table).queryByText('10.4')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Expand all' }))
  expect(within(table).getByText('10.4')).toBeInTheDocument()
  expect(within(table).getByRole('link', { name: 'Edit IRRD SEA' })).toHaveAttribute('href', '/edit/service/irrd?instance=irrd-sea')

  // Search narrows to matching instances (presentation only); team goes to the API.
  await userEvent.type(screen.getByLabelText('Search services'), 'iad')
  expect(within(table).queryByRole('row', { name: /SEA VM/ })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Filter/ }))
  await userEvent.click(await screen.findByRole('menuitemradio', { name: 'Ops' }))
  await waitFor(() => expect(api.find('GET', '/report/service-matrix').at(-1)!.params.get('team_id')).toBe('ops'))
})

test('chart-owned software shows its chart upgrade; an unlisted chart has no chart comparison (D-34)', async () => {
  const software = [
    inst({
      installation_id: 'prom',
      product_id: 'prometheus',
      product_display_name: 'Prometheus',
      recorded_version: '3.17.0',
      update_to: '3.18.0',
      update_basis: 'chart',
      chart_version: '96.10.0',
      currency_band: 'amber',
      currency_note: 'kube-prometheus-stack chart 96.10.0 brings 3.18.0.',
      release_line: '3.17',
      newest_stable: '3.19.0',
      newer_line_release: '3.19.0',
    }),
    inst({
      installation_id: 'loki',
      product_id: 'loki',
      product_display_name: 'Loki',
      recorded_version: '3.1.0',
      update_basis: 'chart',
      currency_band: 'gray',
      currency_note: "No chart comparison: Artifact Hub doesn't list Private chart.",
      releases_url: 'https://github.com/grafana/loki/releases',
    }),
  ]
  mockApi({
    'GET /report/service-matrix': () => ({
      ...MATRIX,
      services: [
        {
          ...MATRIX.services[0],
          instances: [
            instance('irrd-sea', 'SEA', {
              software,
              updates: [
                { installation_id: 'prom', product_display_name: 'Prometheus', recorded_version: '3.17.0', update_to: '3.18.0', update_basis: 'chart', chart_version: '96.10.0', newer_line_release: '3.19.0' },
              ],
            }),
          ],
        },
      ],
    }),
  })
  renderApp('/matrix')
  const table = await screen.findByRole('table', { name: 'Service matrix' })
  expect(
    await within(table).findByRole('button', {
      name: /^1 update for IRRD SEA: Prometheus 3\.17\.0 → 3\.18\.0 \(3\.19\.0\) with chart 96\.10\.0$/,
    }),
  ).toBeInTheDocument()
  await userEvent.click(within(table).getByRole('button', { name: 'Expand IRRD SEA' }))
  expect(within(table).getByLabelText('chart 96.10.0 brings 3.18.0')).toHaveTextContent('→ 3.18.0')
  expect(within(table).getByRole('img', { name: 'Newest upstream release: 3.19.0, information only' })).toBeInTheDocument()
  const none = within(table).getByRole('link', { name: /^No chart comparison\./ })
  expect(none).toHaveAttribute('href', 'https://github.com/grafana/loki/releases')
})

test('a custom chart component compares with upstream: the hover names why, and there is no chart chip (D-44)', async () => {
  const software = [
    inst({
      installation_id: 'nginx',
      product_id: 'nginx',
      product_display_name: 'nginx',
      recorded_version: '1.27.3',
      update_to: 'v1.27.5', // shown and named without the leading v (M22)
      update_basis: 'upstream',
      currency_band: 'amber',
      currency_note: "Compared with upstream nginx: RRDP is a custom chart, its versions aren't tracked.",
      update_reason: 'No lifecycle evidence: the newest 1.27.x counts',
      release_line: '1.27',
      latest_in_line: '1.27.5',
      newest_stable: '1.27.5',
    }),
  ]
  mockApi({
    'GET /report/service-matrix': () => ({
      ...MATRIX,
      services: [{ ...MATRIX.services[0], instances: [instance('irrd-sea', 'SEA', { software, updates: [] })] }],
    }),
  })
  renderApp('/matrix')
  const table = await screen.findByRole('table', { name: 'Service matrix' })
  await userEvent.click(await within(table).findByRole('button', { name: 'Expand IRRD SEA' }))
  // The hover's lines read as sentences: no doubled period after one that already ends.
  const version = within(table).getByLabelText(/RRDP is a custom chart, its versions aren't tracked\. No lifecycle evidence/)
  expect(version.getAttribute('aria-label')).not.toContain('..')
  expect(within(table).getByLabelText('update available to 1.27.5')).toHaveTextContent('→ 1.27.5')
  expect(within(table).queryByText('No chart comparison')).toBeNull()
})
