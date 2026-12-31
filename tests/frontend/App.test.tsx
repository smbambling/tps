import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { currentLocation, mockApi, renderApp } from './helpers'

beforeEach(() => sessionStorage.clear())

test('the sidebar shows one area at a time and switching returns to its last page', async () => {
  mockApi({ 'GET /report/home': () => ({ status: 500, body: { detail: 'x' } }) })
  renderApp('/')
  const report = screen.getByRole('navigation', { name: 'Reports' })
  expect(report).toHaveTextContent(/^Summary.*Priorities.*Vulnerabilities.*Assessments.*Completed work.*Platforms.*Services.*Software$/)
  // D-45: no Service matrix page.
  expect(within(report).queryByText('Service matrix')).not.toBeInTheDocument()
  expect(within(report).queryByText('Catalog')).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Settings' })).toBeInTheDocument()
  expect(await screen.findByRole('button', { name: 'Evidence status' })).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Manage' }))
  expect(currentLocation).toBe('/inventory')
  expect(screen.getByRole('navigation', { name: 'Manage' })).toHaveTextContent(/Inventory.*Catalog.*Jira import/)
  await userEvent.click(screen.getByRole('button', { name: 'Reports' }))
  expect(currentLocation).toBe('/')
})

test('unknown paths show Record not found with a way back', async () => {
  mockApi({})
  renderApp('/nope')
  expect(await screen.findByRole('heading', { name: 'Record not found' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Back to Summary' })).toHaveAttribute('href', '/')
})
