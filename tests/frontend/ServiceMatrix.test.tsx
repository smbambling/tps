import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { META, ROLLUP, inst, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const instance = (id: string, name: string, over: Record<string, unknown> = {}) => ({
  instance_id: id,
  display_name: name,
  hosting_platform_id: `${id}-vm`,
  hosting_platform_name: `${name} VM`,
  environments: [],
  component_profile_id: 'p',
  profile_shared_with: [],
  lifecycle_status: 'eol',
  support_ends_band: 'red',
  has_confirmed_update: true,
  rollup: ROLLUP,
  updates: [
    { installation_id: 'web', product_display_name: 'nginx', recorded_version: '1.24', update_to: '1.26', update_basis: 'upstream', chart_version: null, newest_stable: '1.26' },
  ],
  software: [
    inst({ product_display_name: 'PostgreSQL', recorded_version: '10.4', lifecycle_status: 'eol', support_ends_band: 'red', support_end_date: '2022-11-10', release_line: '10', newest_stable: '17.2' }),
    inst({ installation_id: 'web', product_id: 'nginx', product_display_name: 'nginx', recorded_version: '1.24', update_to: '1.26', release_line: '1.24', latest_in_line: '1.24.9', newest_stable: '1.26' }),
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
  expect(within(table).getByText('→ 1.26')).toBeInTheDocument()
  // Both scopes side by side (D-31): the other one in grey, never repeating the arrow target.
  expect(within(table).getByRole('img', { name: 'Newest in 1.24: 1.24.9' })).toBeInTheDocument()
  expect(within(table).getByRole('img', { name: 'Latest stable release: 17.2' })).toBeInTheDocument()
  expect(within(table).queryByRole('img', { name: 'Latest stable release: 1.26' })).not.toBeInTheDocument()

  // The Updates count lists each product's update without expanding.
  expect(
    within(table).getAllByRole('button', { name: /^1 update for IRRD SEA: nginx 1\.24 → 1\.26$/ }),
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
                { installation_id: 'prom', product_display_name: 'Prometheus', recorded_version: '3.17.0', update_to: '3.18.0', update_basis: 'chart', chart_version: '96.10.0', newest_stable: '3.19.0' },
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
      name: /^1 update for IRRD SEA: Prometheus 3\.17\.0 → 3\.18\.0 with chart 96\.10\.0 \(upstream latest 3\.19\.0\)$/,
    }),
  ).toBeInTheDocument()
  await userEvent.click(within(table).getByRole('button', { name: 'Expand IRRD SEA' }))
  expect(within(table).getByLabelText('chart 96.10.0 brings 3.18.0')).toHaveTextContent('→ 3.18.0')
  expect(within(table).getByRole('img', { name: 'Upstream: Latest stable release: 3.19.0' })).toBeInTheDocument()
  const none = within(table).getByRole('link', { name: /^No chart comparison\./ })
  expect(none).toHaveAttribute('href', 'https://github.com/grafana/loki/releases')
})
