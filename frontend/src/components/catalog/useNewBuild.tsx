import { useCallback, useState } from 'react'

import type { BuildRef } from '@/api/types'

import { NewBuildDialog } from './NewBuildDialog'

/** D-76 (M62): opens New build… for one image; the dialog element goes where the editor renders. */
export function useNewBuild() {
  const [req, setReq] = useState<{ productId: string; tag?: string; onPick: (b: BuildRef) => void; n: number } | null>(
    null,
  )
  const open = useCallback(
    (productId: string, onPick: (b: BuildRef) => void, tag?: string) =>
      setReq((r) => ({ productId, tag, onPick, n: (r?.n ?? 0) + 1 })),
    [],
  )
  const dialog = req ? (
    <NewBuildDialog
      key={req.n}
      productId={req.productId}
      tag={req.tag}
      onOpenChange={(o) => !o && setReq(null)}
      onSaved={req.onPick}
    />
  ) : null
  return { open, dialog }
}
