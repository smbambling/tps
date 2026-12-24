import { screen } from '@testing-library/react'

import { mockApi, renderApp } from './helpers'

test('renders the app shell', async () => {
  mockApi({ 'GET /report/overview/platforms': () => ({ status: 500, body: { detail: 'x' } }) })
  renderApp('/')
  expect(screen.getByRole('heading', { name: 'TPS' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /rebuild report/i })).toBeInTheDocument()
})
