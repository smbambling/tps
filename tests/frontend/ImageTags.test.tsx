import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ASSESSMENT, inst, META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

// D-72: an image's tag is its version; its contents' newer versions come with it.

beforeEach(() => sessionStorage.clear())

const TAGS = {
  currency_band: 'amber',
  tag_provider: 'Docker Hub',
  tags_url: 'https://hub.docker.com/_/postgres/tags',
  update_to: '15.21-trixie',
  update_to_pushed_on: '2026-12-26',
  newer_line_tag: '19.0-trixie',
  newer_line_pushed_on: '2026-12-22',
  tags_not_checked: null,
  update_unconfirmed: false,
  rebuilt: true,
  currency_note: 'Docker Hub pushed 15.21-trixie on 2026-12-26',
}

const image = (over: Record<string, unknown> = {}) => ({
  installation_id: 'pg',
  product_id: 'postgres-image',
  product_display_name: 'postgres',
  repository: 'docker.io/library/postgres',
  tag: '15.20-trixie',
  digest: 'sha256:old',
  reference: 'postgres:15.20-trixie',
  full_reference: 'docker.io/library/postgres:15.20-trixie@sha256:old',
  content_ids: ['pg-debian'],
  distro_installation_id: 'pg-debian',
  distro_known: true,
  lifecycle_status: 'supported',
  support_ends_band: 'green',
  support_end_date: '2030-06-30',
  ...TAGS,
  ...over,
})

const debian = (image_update: string) =>
  inst({
    installation_id: 'pg-debian',
    product_id: 'debian',
    product_display_name: 'Debian',
    recorded_version: '13',
    is_os_layer: true,
    currency_band: 'amber',
    update_to: '13.8',
    image_installation_id: 'pg',
    image_update,
  })

const risk = (updates: unknown[]) => ({
  lifecycle_status: 'supported',
  support_ends_band: 'green',
  earliest_support_end_date: '2030-06-30',
  has_confirmed_update: updates.length > 0,
  update_count: updates.length,
  updates,
  unknown_evidence_count: 0,
  sort_key: [],
})

// D-73: the image is the build a service instance runs.
const service = (base: Record<string, unknown>, content: Record<string, unknown>, updates: unknown[]) => ({
  ...risk(updates),
  service_id: 'pg',
  display_name: 'PG',
  team_id: 'ops',
  team_name: 'Ops',
  jira_component: null,
  assessment: ASSESSMENT,
  instances: [
    {
      ...risk(updates),
      instance_id: 'pg-i',
      display_name: 'PG-I',
      hosting_platform_id: 'vm',
      hosting_platform_name: 'vm',
      environment: null,
      component_profile_id: 'p',
      profile_shared_with: [],
      installations: [content],
      base_images: [base],
    },
  ],
})

async function expand(row: Record<string, unknown>) {
  mockApi({
    'GET /report/overview/services': () => ({
      meta: META,
      summary: SUMMARY,
      status: null,
      service_rollup: ROLLUP,
      installation_rollup: ROLLUP,
      focus_count: 0,
      page: { page: 1, page_size: 50, total: 1 },
      rows: [row],
    }),
  })
  renderApp('/services')
  const table = await screen.findByRole('table')
  await userEvent.click(within(table).getByRole('button', { name: /expand PG$/i }))
  await userEvent.click(within(table).getByRole('button', { name: /expand PG-I/i }))
  const [ref, content] = within(table).getAllByRole('row').slice(3)
  return { table, ref, content }
}

test('a newer tag is the image row arrow, the newest line in parentheses, and contents point to it', async () => {
  const update = { installation_id: 'pg', product_display_name: 'postgres', recorded_version: '15.20-trixie', update_to: '15.21-trixie', update_basis: 'upstream', chart_version: null, newer_line_release: '19.0-trixie', unconfirmed: false }
  const { table, ref, content } = await expand(service(image(), debian('upgrade_image'), [update]))
  expect(ref).toHaveTextContent(/15\.20-trixie.*→ 15\.21-trixie.*\(19\.0-trixie\).*Rebuilt/)
  const arrow = within(ref).getByRole('link', { name: /update available to 15\.21-trixie, tags page/ })
  expect(arrow).toHaveAttribute('href', 'https://hub.docker.com/_/postgres/tags')
  expect(within(ref).getByRole('button', { name: 'Copy 15.21-trixie' })).toBeInTheDocument()
  expect(within(ref).getByLabelText(/Rebuilt since your digest was recorded/)).toBeInTheDocument()
  // The content shows its version alone: no arrow, copy button or note beside it; the hover
  // keeps the newer upstream version and the image's newer tag.
  expect(content).toHaveTextContent(/^Debian\s*distro\s*13\s*/)
  expect(content).not.toHaveTextContent(/→|Upgrade the image|No newer tag yet|Check the image/)
  expect(within(content).queryByRole('button', { name: /^Copy/ })).toBeNull()
  expect(within(content).getByLabelText(/^13\. Newer upstream: 13\.8\..*Upgrade postgres to 15\.21-trixie\./)).toBeInTheDocument()
  // One update for the record: the image.
  expect(within(table).getAllByRole('button', { name: /1 update for PG: postgres 15\.20-trixie → 15\.21-trixie \(19\.0-trixie\)/ })[0]).toBeInTheDocument()
})

test('no newer tag yet', async () => {
  const base = image({ currency_band: 'green', update_to: null, rebuilt: false, currency_note: 'No newer -trixie tag in the 15 line on Docker Hub' })
  const { ref, content } = await expand(service(base, debian('no_newer_tag'), []))
  expect(ref).toHaveTextContent(/15\.20-trixie.*\(19\.0-trixie\)/)
  expect(ref).not.toHaveTextContent('→')
  expect(ref).not.toHaveTextContent('Rebuilt')
  expect(within(content).getByLabelText(/which has no newer tag yet/)).not.toHaveTextContent('No newer tag yet')
})

test('tags not checked names the registry, and the image counts once, unconfirmed', async () => {
  const base = image({ ...Object.fromEntries(Object.keys(TAGS).map((k) => [k, null])), currency_band: 'gray', rebuilt: false, update_unconfirmed: true, tags_not_checked: "ghcr.io needs a login to list owner/app's tags" })
  const update = { installation_id: 'pg', product_display_name: 'postgres', recorded_version: '15.20-trixie', update_to: null, update_basis: 'upstream', chart_version: null, newer_line_release: null, unconfirmed: true }
  const { table, ref, content } = await expand(service(base, debian('tags_not_checked'), [update]))
  expect(within(ref).getByLabelText(/Tags not checked: ghcr\.io needs a login to list owner\/app's tags\./)).toHaveTextContent('Tags not checked')
  expect(within(content).getByLabelText(/check the image for a newer tag/)).toBeInTheDocument()
  expect(within(table).getAllByRole('button', { name: /1 update for PG: postgres 15\.20-trixie: newer contents, tags not checked/ })[0]).toBeInTheDocument()
})

test('no longer rebuilt is a note chip beside the tag', async () => {
  const base = image({ currency_band: 'green', update_to: null, rebuilt: false, no_longer_rebuilt: true, currency_note: 'No newer -trixie tag in the 15 line on Docker Hub' })
  const { ref } = await expand(service(base, debian('no_newer_tag'), []))
  expect(within(ref).getByLabelText(/No longer rebuilt: the Docker official-images list no longer builds this tag/)).toHaveTextContent('No longer rebuilt')
  expect(ref).not.toHaveTextContent(/Rebuilt(?! )/)
})

// D-84: an overwritten tag (bind9's 9.18) has no newer tag; its build steps say what a re-pull ships.
test('an overwritten tag shows what a re-pull ships, with its hover, counted once', async () => {
  const base = image({
    tag: '9.18',
    reference: 'bind9:9.18',
    currency_band: 'amber',
    update_to: null,
    newer_line_tag: '9.21',
    rebuilt: false,
    ships: 'bind9 9.18.50',
    currency_note:
      "No newer tag in the 9.18 line on Docker Hub\nRe-pull 9.18: ships bind9 9.18.50 (ARG BIND9_VERSION=9.18.50 in its build steps, sha256:1ffb29c718ee, read 2026-12-31 from Docker Hub)",
  })
  const update = { installation_id: 'pg', product_display_name: 'bind9', recorded_version: '9.18', update_to: null, update_basis: 'upstream', chart_version: null, newer_line_release: '9.21', unconfirmed: false, ships: 'bind9 9.18.50', same_line: true, newer_line: true }
  const { table, ref } = await expand(service(base, debian('upgrade_image'), [update]))
  expect(ref).toHaveTextContent(/9\.18.*Re-pull: ships bind9 9\.18\.50.*\(9\.21\)/)
  expect(ref).not.toHaveTextContent('→')
  expect(within(ref).getByLabelText(/^9\.18, Re-pull 9\.18: ships bind9 9\.18\.50\..*BIND9_VERSION=9\.18\.50/)).toBeInTheDocument()
  expect(
    within(table).getAllByRole('button', { name: /1 update for PG: bind9 9\.18: re-pull, ships bind9 9\.18\.50 \(9\.21\)/ })[0],
  ).toBeInTheDocument()
})

// D-85: the tag ships another distro than the one marked: a note chip, nothing counted.
test('a differing distro is a New distro note chip with its source', async () => {
  const base = image({
    currency_band: 'green',
    update_to: null,
    rebuilt: false,
    distro_note: 'You recorded Debian 12; the tag now ships Debian 13.',
    distro_note_hover: "Debian 13 from Docker's official-images list (3.12.16-slim-trixie, read 2026-12-31)",
    currency_note: 'No newer -trixie tag in the 15 line on Docker Hub',
  })
  const { ref } = await expand(service(base, debian('no_newer_tag'), []))
  expect(
    within(ref).getByLabelText(/^You recorded Debian 12; the tag now ships Debian 13\. Debian 13 from Docker's official-images list/),
  ).toHaveTextContent('New distro')
})
