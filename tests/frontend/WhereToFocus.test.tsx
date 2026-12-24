import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { META, mockApi, renderApp, ROLLUP } from './helpers'

beforeEach(() => sessionStorage.clear())

const finding = {
  code: 'support_ended',
  installation_id: 'db',
  product_id: 'postgresql',
  product_display_name: 'PostgreSQL',
  recorded_version: '10.4',
  lifecycle_status: 'eol',
  support_ends_band: 'red',
  support_end_date: '2022-11-10',
  support_end_rule: 'vendor',
  instance_ids: ['irrd-sea', 'irrd-ams'],
  installation_count: 1,
}

const view = {
  meta: META,
  service_rollup: ROLLUP,
  installation_rollup: ROLLUP,
  needs_attention: [],
  where_to_focus: [
    {
      item_type: 'service',
      item_id: 'irrd',
      display_name: 'IRRD',
      suggestions: [
        {
          rule: 'critical_lifecycle',
          default_visible: true,
          facts: [{ code: 'business_criticality', value: 'Critical' }],
          findings: [finding],
        },
        {
          rule: 'jira_strain',
          default_visible: false,
          facts: [
            { code: 'tickets', value: '8' },
            { code: 'unplanned', value: '4 of 8 (50%)' },
          ],
          findings: [],
        },
      ],
    },
    {
      item_type: 'service',
      item_id: 'quiet',
      display_name: 'QUIET',
      suggestions: [
        { rule: 'assessment_gap', default_visible: false, facts: [{ code: 'tickets', value: '5' }], findings: [] },
      ],
    },
  ],
  page: { page: 1, page_size: 50, total: 0 },
  rows: [],
}

test('shows only default rules until "Show other rules" is checked; the toggle is preserved', async () => {
  mockApi({ 'GET /report/overview/services': () => view })
  renderApp('/overview/services')
  const section = await screen.findByRole('region', { name: /where to focus/i })
  expect(await within(section).findByText('Critical with lifecycle risk')).toBeInTheDocument()
  expect(within(section).getByText('Critical')).toBeInTheDocument()
  expect(within(section).getByText(/PostgreSQL 10.4: Support ended/)).toBeInTheDocument()
  expect(within(section).queryByText('Heavy Jira activity')).toBeNull()
  expect(within(section).queryByText('QUIET')).toBeNull()

  await userEvent.click(within(section).getByRole('checkbox', { name: 'Show other rules' }))
  expect(within(section).getByText('Heavy Jira activity')).toBeInTheDocument()
  expect(within(section).getByText('4 of 8 (50%)')).toBeInTheDocument()
  expect(within(section).getByText('QUIET')).toBeInTheDocument()
  expect(JSON.parse(sessionStorage.getItem('tps:view:overview:services')!)).toMatchObject({ focus_all: '1' })
})
