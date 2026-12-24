import { act, render, screen } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router'

import { usePreservedViewState } from '@/hooks/usePreservedViewState'

const DEFAULTS = { team_id: '', page: '1' }

function Probe() {
  const [state, update] = usePreservedViewState('t', DEFAULTS)
  const loc = useLocation()
  return (
    <div>
      <span data-testid="state">{JSON.stringify(state)}</span>
      <span data-testid="search">{loc.search}</span>
      <button onClick={() => update({ page: '3' })}>page3</button>
    </div>
  )
}

const mount = (url: string) =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <Probe />
    </MemoryRouter>,
  )

beforeEach(() => sessionStorage.clear())

test('defaults when nothing is stored', () => {
  mount('/x')
  expect(JSON.parse(screen.getByTestId('state').textContent!)).toEqual(DEFAULTS)
})

test('sessionStorage beats defaults and is written back to the URL', () => {
  sessionStorage.setItem('tps:view:t', JSON.stringify({ team_id: 'ops', page: '2' }))
  mount('/x')
  expect(JSON.parse(screen.getByTestId('state').textContent!)).toEqual({ team_id: 'ops', page: '2' })
  expect(screen.getByTestId('search').textContent).toContain('team_id=ops')
})

test('URL beats sessionStorage', () => {
  sessionStorage.setItem('tps:view:t', JSON.stringify({ team_id: 'ops', page: '2' }))
  mount('/x?team_id=net')
  expect(JSON.parse(screen.getByTestId('state').textContent!).team_id).toBe('net')
})

test('updates survive a remount', () => {
  const first = mount('/x')
  act(() => screen.getByText('page3').click())
  expect(screen.getByTestId('search').textContent).toBe('?page=3')
  first.unmount()
  mount('/x')
  expect(JSON.parse(screen.getByTestId('state').textContent!).page).toBe('3')
})
