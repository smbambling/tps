import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { homeView, mockApi, prioritiesView, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

const open = async (path = '/priorities') => {
  mockApi({ 'GET /report/priorities': () => prioritiesView(), 'GET /report/home': () => homeView() })
  renderApp(path)
  return screen.findByRole('region', { name: /^Support roadmap/ })
}

test('the Support roadmap sits between the data gaps line and Where to focus, quarters from the backend (D-53)', async () => {
  const panel = await open()
  const regions = screen.getAllByRole('region').map((r) => r.getAttribute('aria-labelledby'))
  expect(regions.indexOf('support-roadmap')).toBeLessThan(regions.indexOf('where-to-focus'))
  const heads = within(panel.querySelector('thead')!).getAllByRole('columnheader').map((h) => h.textContent)
  expect(heads).toEqual(['Row', 'Past end', 'Q1 2027', 'Q2 2027', 'Q3 2027', 'Q4 2027', '2028+', 'Support ends'])
  expect(panel).toHaveTextContent('Services1 service')
  expect(panel).toHaveTextContent('Platforms by OS and orchestration8 platforms')
})

test('a service row counts versions and opens the service; its ends carry the versions in the hover', async () => {
  const panel = await open()
  const link = within(panel).getByRole('link', { name: 'IRRd: open the service' })
  expect(link).toHaveAttribute('href', '/services/irrd')
  const row = link.closest('tr')!
  expect(await within(row).findByText('High')).toBeInTheDocument()
  expect(row).toHaveTextContent('2 past endoldest 134 mo1 no date')
  expect(
    within(row).getByLabelText(
      'PostgreSQL 9.0: support ended 2015-10-08, 134 months ago on 2 instances; Python 3.9: support ended 2025-10-31, 13 months ago on 2 instances',
    ),
  ).toBeInTheDocument()
  // Another product than the row's: named in full, with its date.
  expect(within(row).getAllByLabelText('PostgreSQL 15: support ends 2027-11-11 on 1 instance')[0]).toHaveTextContent('PostgreSQL 15Nov 11')
})

test('platform rows group by OS and orchestration, open Platforms filtered to the software, and fold past two ends', async () => {
  sessionStorage.setItem('tps:view:priorities', JSON.stringify({ team_id: 'ops' }))
  const panel = await open()
  const centos = within(panel).getByRole('link', { name: 'CentOS: open Platforms filtered to CentOS' })
  expect(centos).toHaveAttribute('href', '/platforms?status=&team_id=ops&q=&page=&criticality=&software=centos&version=')
  expect(centos.closest('tr')).toHaveTextContent('OS, 3 platforms')
  expect(centos.closest('tr')).toHaveTextContent('3 of 3 past end')
  const os = within(panel).getByRole('link', { name: 'OpenShift: open Platforms filtered to OpenShift' }).closest('tr')!
  expect(os).toHaveTextContent('Orchestration, 4 platforms')
  // jsdom has no container queries: the folded cell renders too, after the quarter cells.
  // The row's own product shows its version only; two chips, then +1 with the rest in its hover.
  expect(within(os).getAllByLabelText('OpenShift 4.20: support ends 2027-04-21 on 1 platform')[0]).toHaveTextContent('4.20Apr 21')
  expect(within(os).getAllByLabelText('RHEL 9.4: support ends 2027-05-31 on 1 platform')[0]).toHaveTextContent('RHEL 9.4May 31')
  expect(within(os).getAllByLabelText('etcd 3.5: support ends 2027-06-01 on 1 platform')[0]).toHaveTextContent('+1')
  expect(within(os).getAllByLabelText('OpenShift 4.22: support ends 2029-03-01 on 2 platforms')[0]).toHaveTextContent('Mar 2029')
  // Other platforms is not a link: its hover names them.
  const other = within(panel).getByLabelText('Other platforms: appliance')
  expect(other.closest('a')).toBeNull()
  expect(other.closest('tr')).toHaveTextContent('None')
})

test('Roadmap at a glance opens Priorities at the Support roadmap for the same team', async () => {
  sessionStorage.setItem('tps:view:summary', JSON.stringify({ team_id: 'ops' }))
  const api = mockApi({ 'GET /report/priorities': () => prioritiesView(), 'GET /report/home': () => homeView() })
  renderApp('/')
  const glance = await screen.findByRole('region', { name: /^Roadmap at a glance/ })
  await userEvent.click(within(glance).getByRole('link', { name: /^Q2 2027: 1 record/ }))
  expect(await screen.findByRole('region', { name: /^Support roadmap/ })).toBeInTheDocument()
  expect(api.find('GET', '/report/priorities').at(-1)!.params.get('team_id')).toBe('ops')
  expect(screen.getByLabelText('Active filters')).toHaveTextContent('Team: Ops')
})
