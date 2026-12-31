import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, inst, META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

// D-78: a custom chart's images compare as a container's build does; its row rolls up their
// support. D-79: No end yet.

beforeEach(() => sessionStorage.clear())

const NGINX = {
  installation_id: 'chart:rrdp-rel:nginx:nginx-image:1.30.9',
  product_id: 'nginx-image',
  product_display_name: 'Nginx Official',
  repository: 'docker.io/library/nginx',
  tag: '1.30.9',
  digest: null,
  reference: 'nginx:1.30.9',
  full_reference: 'docker.io/library/nginx:1.30.9',
  content_ids: ['nginx'],
  distro_installation_id: null,
  distro_known: false,
  lifecycle_status: 'supported',
  support_ends_band: 'open',
  support_end_date: null,
  currency_band: 'amber',
  tag_provider: 'Docker Hub',
  tags_url: 'https://hub.docker.com/_/nginx/tags',
  update_to: '1.30.10',
  newer_line_tag: null,
  tags_not_checked: null,
  update_unconfirmed: false,
  rebuilt: false,
  no_longer_rebuilt: false,
  currency_note: '1.30.10 is on Docker Hub\nNo RRDP version brings 1.30.10 yet.',
  build: true,
  image_source: 'external',
  owner_chart_installation_id: 'rrdp-rel',
  provenance: 'chart-default',
  chart_image: 'nginx',
  chart_override: false,
  update_basis: 'upstream',
  chart_version: null,
  chart_comes_with: null,
}

const CHART = inst({
  installation_id: 'rrdp-rel',
  kind: 'chart',
  product_id: 'rrdp',
  product_display_name: 'RRDP',
  recorded_version: '1.0.4',
  lifecycle_status: 'supported',
  support_ends_band: 'open',
  support_end_date: null,
  support_end_rule: null,
  support_from_images: true,
  support_note: 'From the images it deploys (nginx): a custom chart has no support dates of its own.',
  currency_band: 'green',
})

const CONTENT = inst({
  installation_id: 'nginx',
  product_id: 'nginx',
  product_display_name: 'nginx',
  recorded_version: '1.30.9',
  lifecycle_status: 'supported',
  support_ends_band: 'open',
  support_end_date: null,
  lifecycle_provider: 'endoflife.date',
  support_end_rule: null,
  support_note: 'endoflife.date lists no end date for 1.30.',
  image_installation_id: NGINX.installation_id,
  image_update: 'no_newer_tag',
})

const UPDATE = {
  installation_id: NGINX.installation_id,
  product_display_name: 'nginx',
  recorded_version: '1.30.9',
  update_to: '1.30.10',
  update_basis: 'upstream',
  chart_version: null,
  newer_line_release: null,
  unconfirmed: false,
}

const risk = {
  lifecycle_status: 'supported',
  support_ends_band: 'open',
  earliest_support_end_date: null,
  has_confirmed_update: true,
  update_count: 1,
  updates: [UPDATE],
  unknown_evidence_count: 0,
  sort_key: [],
}

const RRDP = {
  ...risk,
  service_id: 'rrdp',
  display_name: 'RRDP',
  team_id: 'ops',
  team_name: 'Ops',
  jira_component: null,
  assessment: ASSESSMENT,
  instances: [
    {
      ...risk,
      instance_id: 'rrdp-iad',
      display_name: 'RRDP-IAD',
      hosting_platform_id: 'ocp',
      hosting_platform_name: 'ocp',
      environment: null,
      component_profile_id: 'p',
      profile_shared_with: [],
      installations: [CHART, CONTENT],
      base_images: [NGINX],
    },
  ],
}

async function expand() {
  mockApi({
    'GET /report/overview/services': () => ({
      meta: META,
      summary: SUMMARY,
      status: null,
      service_rollup: ROLLUP,
      installation_rollup: ROLLUP,
      focus_count: 0,
      page: { page: 1, page_size: 50, total: 1 },
      rows: [RRDP],
    }),
  })
  renderApp('/services')
  const table = await screen.findByRole('table')
  await userEvent.click(within(table).getByRole('button', { name: /expand RRDP$/i }))
  await userEvent.click(within(table).getByRole('button', { name: /expand RRDP-IAD/i }))
  const [chart, image, content] = within(table).getAllByRole('row').slice(3)
  return { chart, image, content }
}

test("a custom chart's image shows its newer registry tag and names the chart version that would bring it", async () => {
  const { image } = await expand()
  expect(image).toHaveTextContent(/1\.30\.9.*→ 1\.30\.10/)
  expect(within(image).getByRole('link', { name: /update available to 1\.30\.10, tags page/ })).toHaveAttribute(
    'href',
    'https://hub.docker.com/_/nginx/tags',
  )
  expect(within(image).getByRole('button', { name: 'Copy 1.30.10' })).toBeInTheDocument()
  expect(within(image).getByLabelText(/No RRDP version brings 1\.30\.10 yet\..*compares with its registry's tags/s)).toBeInTheDocument()
})

test("the custom chart row's support rolls up from its images, and says so in the hover", async () => {
  const { chart } = await expand()
  expect(within(chart).getByLabelText(/^Support ends: no date \(No end yet\. From the images it deploys \(nginx\)/)).toBeInTheDocument()
})

test('No end yet is a grey solid circle with the word, and the hover names the source and line', async () => {
  const { content } = await expand()
  const badge = within(content).getByRole('img', { name: 'Support ends: No end yet' })
  expect(badge).toHaveTextContent('No end yet')
  expect(badge.querySelector('[data-shape="solid-circle"]')).not.toBeNull()
  expect(badge).toHaveAttribute('data-tone', 'open')
  expect(within(content).getByLabelText(/endoflife\.date lists no end date for 1\.30\./)).toBeInTheDocument()
})
