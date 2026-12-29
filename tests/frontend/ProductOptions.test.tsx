import { render, screen, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import { ProductOptions } from '@/components/inventory/ProductOptions'
import { NativeSelect } from '@/components/ui/native-select'

const OPTIONS = [
  { value: 'docker', label: 'Docker' },
  { value: 'rhel', label: 'RHEL', os: true },
]

test('an OS picker offers operating systems first, the rest still offered (D-67)', () => {
  render(
    <NativeSelect aria-label="OS" defaultValue="rhel">
      <ProductOptions options={OPTIONS} osFirst />
    </NativeSelect>,
  )
  const groups = screen.getAllByRole('group')
  expect(groups.map((g) => g.getAttribute('label'))).toEqual(['Operating systems', 'Other software'])
  expect(within(groups[0]).getByRole('option')).toHaveTextContent('RHEL')
  expect(within(groups[1]).getByRole('option')).toHaveTextContent('Docker')
})

test('other pickers keep one flat list', () => {
  render(
    <NativeSelect aria-label="Product" defaultValue="docker">
      <ProductOptions options={OPTIONS} />
    </NativeSelect>,
  )
  expect(screen.queryAllByRole('group')).toHaveLength(0)
  expect(screen.getAllByRole('option')).toHaveLength(2)
})
