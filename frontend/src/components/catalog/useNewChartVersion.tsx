import { useCallback, useState } from 'react'

import { NewChartVersionDialog } from './NewChartVersionDialog'

/** D-76 (M62): opens New chart version… for one chart product. */
export function useNewChartVersion() {
  const [req, setReq] = useState<{ productId: string; onPick: (version: string) => void; n: number } | null>(null)
  const open = useCallback(
    (productId: string, onPick: (version: string) => void) =>
      setReq((r) => ({ productId, onPick, n: (r?.n ?? 0) + 1 })),
    [],
  )
  const dialog = req ? (
    <NewChartVersionDialog
      key={req.n}
      productId={req.productId}
      onOpenChange={(o) => !o && setReq(null)}
      onSaved={req.onPick}
    />
  ) : null
  return { open, dialog }
}
