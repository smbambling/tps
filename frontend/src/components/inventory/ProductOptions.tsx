import { NativeSelectOptGroup, NativeSelectOption } from '@/components/ui/native-select'

export interface ProductOption {
  value: string
  label: string
  /** D-67: the catalog marks it Operating system. */
  os?: boolean
}

/**
 * Product options for a picker. With `osFirst` (an Operating system field or a Distro
 * column, D-67) the products marked Operating system come first in their own group; the
 * rest stay offered, since the preview only warns on a mismatch.
 */
export function ProductOptions({ options, osFirst = false }: { options: ProductOption[]; osFirst?: boolean }) {
  const os = options.filter((o) => o.os)
  if (!osFirst || os.length === 0)
    return (
      <>
        {options.map((o) => (
          <NativeSelectOption key={o.value} value={o.value}>
            {o.label}
          </NativeSelectOption>
        ))}
      </>
    )
  return (
    <>
      <NativeSelectOptGroup label="Operating systems">
        {os.map((o) => (
          <NativeSelectOption key={o.value} value={o.value}>
            {o.label}
          </NativeSelectOption>
        ))}
      </NativeSelectOptGroup>
      <NativeSelectOptGroup label="Other software">
        {options
          .filter((o) => !o.os)
          .map((o) => (
            <NativeSelectOption key={o.value} value={o.value}>
              {o.label}
            </NativeSelectOption>
          ))}
      </NativeSelectOptGroup>
    </>
  )
}
