import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { homeView, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

/** Labels load with the page; the summary line's EOL link needs them. */
const ready = () => screen.findByRole('link', { name: /^9 EOL/ })

test('Overview opens with the summary line, not the four cards; each number links to its list page, filtered (D-47)', async () => {
  sessionStorage.setItem('tps:view:overview', JSON.stringify({ team_id: 'ops' }))
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  const eol = await screen.findByRole('link', { name: '9 EOL: 7 platforms, 2 services' })
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Overview')
  expect(document.title).toBe('Overview | TPS')
  // The search and page are cleared so the list holds what Overview counted.
  expect(eol).toHaveAttribute('href', '/platforms?status=red&team_id=ops&q=&page=')
  // Unknown is only a service here, so it opens the Services page.
  expect(screen.getByRole('link', { name: '1 Unknown: 0 platforms, 1 service' })).toHaveAttribute(
    'href',
    '/services?status=gray&team_id=ops&q=&page=',
  )
  expect(eol.parentElement).toHaveTextContent('of 11 records (8 platforms, 3 services)')
  expect(screen.getByText(/installations have support dates/)).toHaveTextContent('16 of 20 installations have support dates')
  // D-46: no summary cards and no Needs attention on Overview.
  expect(screen.queryByRole('link', { name: /^EOL: \d+ of \d+/ })).toBeNull()
  expect(screen.queryByRole('region', { name: /needs attention/i })).toBeNull()
})

test('Support ends lists ended versions with months past end, the next 12 months and versions with no date', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = await screen.findByRole('region', { name: /^Support ends/ })
  const rows = within(panel).getAllByRole('listitem')
  expect(rows[0]).toHaveTextContent('PostgreSQL 9.0 IRRd')
  expect(rows[0]).toHaveTextContent('PostgreSQL 9.0: support ended 2015-10-08, 134 mo past end')
  expect(within(rows[0]).getByRole('link', { name: 'IRRd' })).toHaveAttribute('href', '/services/irrd')
  // Several records read as a count, with the names on hover or focus.
  expect(rows[1]).toHaveTextContent('CentOS 7.9 2 platforms')
  expect(within(rows[1]).getByLabelText('irrd-sjc, irrd.iad')).toBeInTheDocument()
  expect(panel).toHaveTextContent('Next 12 months:OpenShift 4.20 on cul-ops-okd-primary ends 2027-04-21')
  expect(panel).toHaveTextContent('No support dates:RRDP 1.0')
  expect(panel).toHaveTextContent('Bars scaled to 36 months')
})

test('Completed work by month writes every bar\'s count and names it, with the unplanned share per quarter', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const panel = await screen.findByRole('region', { name: /^Completed work by month/ })
  expect(panel).toHaveTextContent('14 tickets resolved Jan–Dec 2026, each counted once')
  expect(within(panel).getByLabelText('January 2026: 4 tickets (1 unplanned, 2 maintenance, 1 feature)')).toHaveTextContent('4')
  expect(within(panel).getByLabelText('February 2026: 0 tickets')).toBeInTheDocument()
  expect(within(panel).getByText('Oct–Dec 2026 unplanned').nextSibling).toHaveTextContent('40% 4 of 10')
  // The legend lists only the work types that occur.
  expect(within(panel).getByRole('list', { name: 'Work types' })).toHaveTextContent('UnplannedMaintenanceFeature')
})

test('Completed work with no tickets says so and offers the Jira import', async () => {
  const empty = homeView().completed_work
  mockApi({ 'GET /report/home': () => homeView({ completed_work: { ...empty, ticket_count: 0 } }) })
  renderApp('/')
  const panel = await screen.findByRole('region', { name: /^Completed work by month/ })
  expect(panel).toHaveTextContent('No tickets resolved Jan–Dec 2026.')
  expect(within(panel).getByRole('link', { name: 'Import from Jira' })).toHaveAttribute('href', '/jira')
})

test('Status by service and Platforms most at risk show the backend\'s top 5 with their facts and totals', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  const services = await screen.findByRole('region', { name: /^Status by service/ })
  expect(within(services).getByRole('link', { name: 'IRRd' })).toHaveAttribute('href', '/services/irrd')
  expect(services).toHaveTextContent('3 products, 2 instances')
  expect(within(services).getByRole('img', { name: 'Software: 2 EOL, 1 Unknown' })).toBeInTheDocument()
  expect(services).toHaveTextContent('2 EOL (PostgreSQL 9.0, Python 3.9), oldest ended 2015-10-08')
  expect(services).toHaveTextContent('17 tickets, 4 unplanned')
  expect(within(services).getByRole('link', { name: 'All 1 shown' })).toHaveAttribute('href', '/services?status=&team_id=&q=&page=')

  const platforms = screen.getByRole('region', { name: /^Platforms most at risk/ })
  expect(within(platforms).getByRole('link', { name: 'Top 1 of 8, all on Platforms' })).toHaveAttribute(
    'href',
    '/platforms?status=&team_id=&q=&page=',
  )
  const [, row] = within(platforms).getAllByRole('row')
  expect(within(row).getByRole('link', { name: 'irrd.iad' })).toHaveAttribute('href', '/platforms/irrd.iad')
  expect(within(row).getByLabelText('Support ends: EOL 2024-06-30')).toBeInTheDocument()
  expect(row).toHaveTextContent('2 EOLCentOS 7.9, Docker 26.1')
  expect(within(row).getByLabelText('8 tickets, 3 unplanned')).toHaveTextContent('8 (3)')
})

test('empty states: nothing yet, no matches for a team, failed with Retry', async () => {
  const none = homeView()
  const empty = { ...none, summary: { ...none.summary, record_count: 0 } }
  mockApi({ 'GET /report/home': () => empty })
  const { unmount } = renderApp('/')
  expect(await screen.findByText('No platforms or services yet')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open Inventory' })).toHaveAttribute('href', '/inventory')
  unmount()

  sessionStorage.setItem('tps:view:overview', JSON.stringify({ team_id: 'ops' }))
  mockApi({ 'GET /report/home': () => empty })
  const second = renderApp('/')
  expect(await screen.findByText('No matches for these filters')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  second.unmount()

  mockApi({ 'GET /report/home': () => ({ status: 500, body: { detail: 'boom' } }) })
  renderApp('/')
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load Overview')
  expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
})

test('the headline sits above the summary line, links to Where to focus and is hidden at 0 (D-48)', async () => {
  mockApi({
    'GET /report/home': () =>
      homeView({
        headline: { record_count: 5, rule: 'critical_lifecycle', rule_count: 5, text: '5 critical records have lifecycle risk' },
      }),
  })
  const { unmount } = renderApp('/')
  const link = await screen.findByRole('link', { name: '5 critical records have lifecycle risk' })
  expect(link).toHaveAttribute('href', '#where-to-focus')
  expect(document.getElementById('where-to-focus')).toBeInTheDocument()
  // Above the summary line.
  const eol = await ready()
  expect(link.compareDocumentPosition(eol) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  unmount()
  mockApi({ 'GET /report/home': () => homeView({ headline: null }) })
  renderApp('/')
  await ready()
  expect(screen.queryByRole('link', { name: /critical record/ })).toBeNull()
})

test('"N of M installations have support dates" links to Missing data (D-48)', async () => {
  mockApi({ 'GET /report/home': () => homeView() })
  renderApp('/')
  await ready()
  expect(screen.getByRole('link', { name: '16 of 20 installations have support dates' })).toHaveAttribute('href', '/missing-data')
})
