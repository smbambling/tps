import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'

import { ABBREVIATIONS, TERMS, termAnchor } from '@/components/report/terms'
import { TipBody } from '@/components/report/TipBody'
import { HELP_GROUPS, HELP_SECTIONS, HELP_SUBSECTIONS, TOOLTIPS, type Tip } from '@/components/report/tooltips'

import { ASSESSMENT, inst, META, mockApi, renderApp, ROLLUP, SUMMARY } from './helpers'

beforeEach(() => sessionStorage.clear())

// D-49: a sentence ends at . ! or ? followed by a space or the end ("4.2.9" doesn't count).
const sentences = (text: string) => text.match(/[.!?](?=\s|$)/g)?.length ?? 0

test('every tooltip is at most two sentences and names a real help section', () => {
  for (const [key, tip] of Object.entries(TOOLTIPS) as [string, Tip][]) {
    expect(sentences(tip.text), `${key}: "${tip.text}"`).toBeLessThanOrEqual(2)
    expect(tip.text, key).not.toMatch(/\be\.g\./) // would hide a sentence break
    if (tip.help) expect([...Object.keys(HELP_SECTIONS), ...Object.keys(HELP_SUBSECTIONS)]).toContain(tip.help)
  }
})

test('the help page has one anchored section per topic, reached from the sidebar footer', async () => {
  mockApi({})
  renderApp('/help')
  expect(await screen.findByRole('heading', { level: 1, name: 'How to read the report' })).toBeInTheDocument()
  const toc = screen.getByRole('navigation', { name: 'On this page' })
  for (const [id, title] of Object.entries(HELP_SECTIONS)) {
    const section = screen.getByRole('region', { name: title })
    expect(section).toHaveAttribute('id', id)
    expect(within(toc).getByRole('link', { name: title })).toHaveAttribute('href', `#${id}`)
  }
  // Not a sidebar item: a footer icon link.
  expect(within(screen.getByRole('navigation', { name: 'Reports' })).queryByRole('link', { name: /how to read/i })).toBeNull()
  expect(screen.getByRole('link', { name: 'How to read the report' })).toHaveAttribute('href', '/help')
  // The five statuses, worded as the badges are.
  const statuses = screen.getByRole('region', { name: 'The five statuses' })
  for (const word of ['EOL', 'Ends soon', 'Supported', 'Unknown', 'No end yet']) expect(await within(statuses).findByRole('img', { name: word })).toBeInTheDocument()
})

test('the contents group every section once; images are split into anchored parts the tooltips link to (M70)', async () => {
  expect(HELP_GROUPS.flatMap((g) => g.sections).sort()).toEqual(Object.keys(HELP_SECTIONS).sort())
  // No tooltip links to the top of the long images section any more: each names its part.
  expect(Object.values(TOOLTIPS as Record<string, Tip>).filter((t) => t.help === 'base-images')).toEqual([])
  mockApi({})
  renderApp('/help')
  const toc = await screen.findByRole('navigation', { name: 'On this page' })
  for (const g of HELP_GROUPS) expect(within(toc).getByRole('list', { name: g.title })).toBeInTheDocument()
  const images = screen.getByRole('region', { name: 'Container images and builds' })
  for (const [id, { title }] of Object.entries(HELP_SUBSECTIONS)) {
    const part = within(images).getByRole('region', { name: title })
    expect(part).toHaveAttribute('id', id)
    expect(within(toc).getByRole('link', { name: title })).toHaveAttribute('href', `#${id}`)
  }
  // Every section opens with its short answer.
  for (const title of Object.values(HELP_SECTIONS)) {
    const section = screen.getByRole('region', { name: title })
    expect(section.querySelector(':scope > h2 + p')).toHaveClass('font-medium')
  }
})

test('a tooltip links to its part of the images section (M70)', () => {
  const tip = TOOLTIPS.rebuiltTag
  expect(tip.help).toBe('image-tags')
  render(
    <MemoryRouter>
      <TipBody text={tip.text} help={tip.help} />
    </MemoryRouter>,
  )
  expect(screen.getByRole('link', { name: 'Image tags and registries' })).toHaveAttribute('href', '/help#image-tags')
})

test('Terms filter by term, full name or explanation; no match offers Clear filter (M70)', async () => {
  mockApi({})
  renderApp('/help')
  const section = await screen.findByRole('region', { name: 'Terms and abbreviations' })
  const total = ABBREVIATIONS.length + TERMS.length
  expect(within(section).getByText(`${total} terms`)).toBeInTheDocument()
  const box = within(section).getByRole('searchbox', { name: 'Filter terms' })
  await userEvent.type(box, 'bill of materials')
  const shown = within(section).getAllByRole('term')
  expect(shown.length).toBeGreaterThan(0)
  expect(shown.length).toBeLessThan(total)
  expect(section.querySelector('#term-obom')).not.toBeNull()
  expect(within(section).getByText(`${shown.length} of ${total}`)).toBeInTheDocument()
  await userEvent.clear(box)
  await userEvent.type(box, 'zzzz')
  expect(within(section).queryAllByRole('term')).toHaveLength(0)
  expect(within(section).getByText('No term matches "zzzz".')).toBeInTheDocument()
  await userEvent.click(within(section).getByRole('button', { name: 'Clear filter' }))
  expect(within(section).getAllByRole('term')).toHaveLength(total)
})

const platformRow = {
  platform_id: 'zeta-vm',
  display_name: 'ZETA-VM',
  category: 'vm',
  platform_model: 'layered',
  expandable: true,
  team_id: 'ops',
  team_name: 'Ops',
  jira_component: null,
  assessment: ASSESSMENT,
  lifecycle_status: 'unknown',
  support_ends_band: 'gray',
  earliest_support_end_date: null,
  has_confirmed_update: true,
  update_count: 1,
  updates: [],
  unknown_evidence_count: 0,
  sort_key: [],
}
const quiet = {
  line: '4.2', last_release: '4.2.9', last_release_on: '2026-03-12', months_since: 9, newest_line: '4.5',
  newest_release: '4.5.6', newest_release_on: '2026-12-14', tier: 'quiet', chip: '4.2 line: no release in 9 months', note: 'Quiet facts.',
}
const irrd = inst({
  installation_id: 'irrd', product_display_name: 'IRRd', recorded_version: '4.2.7', lifecycle_status: 'unknown',
  support_ends_band: 'gray', support_end_date: null, currency_band: 'amber', update_to: 'v4.2.9',
  update_to_url: 'https://github.com/irrdnet/irrd/releases/tag/v4.2.9', release_line_activity: quiet,
})

test('a list row links the update target, offers no copy button and drops the Quiet line', async () => {
  mockApi({
    'GET /report/overview/platforms': () => ({
      meta: META, summary: SUMMARY, status: null, platform_rollup: ROLLUP, installation_rollup: ROLLUP, focus_count: 0,
      page: { page: 1, page_size: 50, total: 1 },
      rows: [{ ...platformRow, platform_model: 'integrated', expandable: false, installations: [irrd] }],
    }),
  })
  renderApp('/platforms')
  const table = await screen.findByRole('table')
  const link = within(table).getByRole('link', { name: 'update available to 4.2.9, release page (opens in a new tab)' })
  expect(link).toHaveAttribute('href', 'https://github.com/irrdnet/irrd/releases/tag/v4.2.9')
  expect(link).toHaveAttribute('target', '_blank')
  expect(within(table).queryByRole('button', { name: /^Copy/ })).toBeNull()
  expect(table.querySelector('[data-tier="quiet"]')).toBeNull()

  // The Version header's tooltip keeps the short text as its name and links to the help page.
  const header = screen.getByLabelText(/^Version: Recorded version; the arrow/)
  await userEvent.hover(header)
  expect(await screen.findByRole('link', { name: 'How to read versions' })).toHaveAttribute('href', '/help#versions')
})

test('a record page shows the Quiet line and copies the target version', async () => {
  // userEvent.setup() installs its own clipboard; spy on it after.
  const user = userEvent.setup()
  const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined)
  mockApi({
    'GET /report/platforms/zeta-vm': () => ({
      meta: { ...META, teams: [] },
      platform: { ...platformRow, installations: [irrd] },
      findings: [],
      focus: [],
      work: {
        record_type: 'platform', record_id: 'zeta-vm', display_name: 'ZETA-VM', team_id: 'ops', ticket_count: 0, shared_ticket_count: 0,
        work_mix: [], participant_count: 0, participants: [], driver_counts: {}, instances: [],
      },
      hosted: [],
    }),
  })
  renderApp('/platforms/zeta-vm')
  const table = await screen.findByRole('table', { name: 'Platform software' })
  expect(within(table).getByLabelText('Quiet line: Quiet facts.')).toHaveTextContent('4.2 line: no release in 9 months')
  expect(within(table).getByRole('link', { name: /release page \(opens in a new tab\)/ })).toHaveAttribute(
    'href',
    'https://github.com/irrdnet/irrd/releases/tag/v4.2.9',
  )
  await user.click(within(table).getByRole('button', { name: 'Copy 4.2.9' }))
  await waitFor(() => expect(writeText).toHaveBeenCalledWith('4.2.9'))
  expect(await screen.findByText('Copied 4.2.9')).toBeInTheDocument()
})

// D-50: every term the help page explains is defined in docs/GLOSSARY.md (a bold entry).
test('every help term and abbreviation is in GLOSSARY, each with its own anchor', async () => {
  const { default: glossary } = await import('../../docs/GLOSSARY.md?raw')
  const bold = [...glossary.matchAll(/\*\*([^*]+)\*\*/g)].map((m) => m[1].toLowerCase())
  for (const t of [...ABBREVIATIONS, ...TERMS]) {
    expect(bold.some((b) => b.includes(t.term.toLowerCase())), `${t.term} not in GLOSSARY.md`).toBe(true)
  }
  for (const id of ['eol', 'obom', 'sbom', 'os', 'vm', 'k3s', 'rke2', 'rgs', 'oci', 'csv', 'jql', 'n-2']) {
    expect(ABBREVIATIONS.map((a) => a.id)).toContain(id)
  }
  mockApi({})
  renderApp('/help#term-obom')
  const section = await screen.findByRole('region', { name: 'Terms and abbreviations' })
  const ids = [...ABBREVIATIONS, ...TERMS].map((t) => termAnchor(t.id))
  expect(new Set(ids).size).toBe(ids.length)
  for (const id of ids) expect(section.querySelector(`#${CSS.escape(id)}`)).not.toBeNull()
  const obom = section.querySelector('#term-obom abbr')
  expect(obom).toHaveTextContent('OBOM')
  expect(obom).toHaveAttribute('title', 'Operational bill of materials')
  expect(within(section).getByText(/^Operational bill of materials\.$/)).toBeInTheDocument()
})
