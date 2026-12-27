import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { EvaluatedInstallation } from '@/api/types'
import { installationDepths } from '@/lib/installations'

import { inst, mockApi, renderApp } from './helpers'

const row = (over: Record<string, unknown>) => inst(over) as unknown as EvaluatedInstallation

test('a chart\'s components nest under the chart row, runtimes under their parent (M23)', () => {
  const rows = [
    row({ installation_id: 'irrd' }),
    row({ installation_id: 'py', kind: 'runtime_dependency', parent_installation_id: 'irrd' }),
    row({ installation_id: 'kps', kind: 'chart' }),
    row({ installation_id: 'prom', owner_chart_installation_id: 'kps' }),
    row({ installation_id: 'go', kind: 'runtime_dependency', parent_installation_id: 'prom' }),
    // Owned by a chart not in this list (e.g. the matrix's per-product rows): not nested.
    row({ installation_id: 'am', owner_chart_installation_id: 'other' }),
  ]
  expect(installationDepths(rows)).toEqual([0, 1, 0, 1, 2, 0])
})

test('Overview Services shows a chart\'s components indented under it, with a chart tag (M23)', async () => {
  const installations = [
    inst({ installation_id: 'kps', kind: 'chart', product_display_name: 'kube-prometheus-stack', recorded_version: '82.2.0' }),
    inst({ installation_id: 'prom', product_display_name: 'Prometheus', recorded_version: '3.9.1', owner_chart_installation_id: 'kps' }),
  ]
  const risk = { lifecycle_status: 'eol', support_ends_band: 'red', earliest_support_end_date: null, has_confirmed_update: false, update_count: 0, updates: [], unknown_evidence_count: 0, sort_key: [] }
  mockApi({
    'GET /report/overview/services': () => ({
      meta: { snapshot_id: 's', assessment_date: '2026-12-27', generated_at: '', evidence_refreshed_at: null, build_warnings: [], teams: [] },
      summary: [],
      status: null,
      service_rollup: { red_count: 0, amber_count: 0, green_count: 0, gray_count: 0, confirmed_update_count: 0 },
      needs_attention_count: 0,
      focus_count: 0,
      page: { page: 1, page_size: 50, total: 1 },
      rows: [
        {
          ...risk,
          service_id: 'prom1',
          display_name: 'PROM1',
          team_id: 'ops',
          team_name: 'Ops',
          jira_component: null,
          assessment: {},
          instances: [
            {
              ...risk,
              instance_id: 'prom1-i',
              display_name: 'PROM1 I',
              hosting_platform_id: 'vm',
              hosting_platform_name: 'vm',
              environment: null,
              component_profile_id: 'p',
              profile_shared_with: [],
              installations,
            },
          ],
        },
      ],
    }),
  })
  renderApp('/overview/services')
  const table = await screen.findByRole('table')
  await userEvent.click(within(table).getByRole('button', { name: /expand PROM1$/i }))
  await userEvent.click(within(table).getByRole('button', { name: /expand PROM1 I/i }))
  const chartCell = within(table).getByText('kube-prometheus-stack').closest('td')!
  const promCell = within(table).getByText('Prometheus').closest('td')!
  expect(chartCell).toHaveTextContent('kube-prometheus-stackchart')
  expect(parseFloat(promCell.style.paddingLeft)).toBeGreaterThan(parseFloat(chartCell.style.paddingLeft))
})
