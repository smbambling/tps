import { useMemo, useState } from 'react'

import { useProducts } from '@/api/queries'
import type { ChartVersion } from '@/api/types'
import { stripMeta } from '@/components/inventory/editorState'
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'

import { BLANK_VERSION } from './builds'
import { ChartVersionGroup } from './ChartVersionsEditor'
import { DialogSave } from './NewBuildDialog'

/**
 * New chart version… (D-76, M62): the catalog's chart version editor for one chart (an
 * external chart's "Suggested from the chart" included), saved to the chart's catalog record
 * through its own preview → save. `onSaved` gets the version for the service to pick, unsaved.
 */
export function NewChartVersionDialog({
  productId,
  onOpenChange,
  onSaved,
}: {
  productId: string
  onOpenChange: (open: boolean) => void
  onSaved: (version: string) => void
}) {
  const products = useProducts()
  const product = products.data?.find((p) => p.product_id === productId)
  const [version, setVersion] = useState<ChartVersion>({ ...BLANK_VERSION })
  const draft = useMemo(() => (product ? stripMeta(product) : null), [product])
  const payload = useMemo(
    () => (draft ? { ...draft, chart_versions: [...(draft.chart_versions ?? []), version] } : null),
    [draft, version],
  )
  const name = product?.display_name ?? productId
  const flow = useEditFlow({
    targetType: 'software_product',
    targetId: productId,
    baseRevision: product?.meta.revision ?? 0,
    payload,
    savedToast: { title: `${name} ${version.version.trim()} added to the catalog` },
    onSaved: () => {
      onSaved(version.version.trim())
      onOpenChange(false)
    },
  })
  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>New version of {name}</DialogTitle>
          <DialogDescription>
            Saved to {name} in the Catalog with the image builds it deploys, shared by every service running it. The
            service then picks it, still unsaved.
          </DialogDescription>
        </DialogHeader>
        {draft ? (
          <ChartVersionGroup chart={draft} version={version} onChange={setVersion} />
        ) : (
          <p className="text-sm text-text-muted">{products.isLoading ? 'Loading the chart…' : `${productId} is not in the catalog.`}</p>
        )}
        <DialogSave
          flow={flow}
          onCancel={() => onOpenChange(false)}
          onReload={async () => {
            await products.refetch()
            flow.reset()
          }}
        />
      </DialogContent>
    </Dialog>
  )
}
