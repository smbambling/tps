import { useMemo, useState } from 'react'

import { useProducts } from '@/api/queries'
import type { BuildRef, ImageBuild } from '@/api/types'
import { ConflictBanner, ErrorNote, ReviewPanel } from '@/components/inventory/editFlow'
import { stripMeta } from '@/components/inventory/editorState'
import type { EditFlow } from '@/components/inventory/useEditFlow'
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'

import { BLANK_BUILD, imageShortName } from './builds'
import { BuildGroup } from './BuildsEditor'

/**
 * D-76 (M62): the catalog's save inside a New build… or New chart version… dialog: its own
 * preview → save with the catalog record's revision (a stale one shows "This record changed.
 * Reload it."), never the editor's record behind it.
 */
export function DialogSave({
  flow,
  onCancel,
  onReload,
}: {
  flow: EditFlow
  onCancel: () => void
  onReload: () => void
}) {
  const unavailable = flow.blocked || flow.busy || flow.conflict
  return (
    <div className="space-y-2 border-t pt-3">
      {flow.conflict && <ConflictBanner onReload={onReload} />}
      <ErrorNote error={flow.error} />
      {flow.preview && (
        <div className="max-h-[30vh] overflow-y-auto">
          <ReviewPanel preview={flow.preview} onClose={flow.reset} />
        </div>
      )}
      <div className="flex items-center justify-end gap-2">
        <Button size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <Button
          size="sm"
          aria-disabled={unavailable || undefined}
          className="aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
          onClick={() => {
            if (!unavailable) void flow.save()
          }}
        >
          {flow.busy ? 'Saving…' : flow.confirming ? 'Confirm save' : 'Save to the catalog'}
        </Button>
      </div>
    </div>
  )
}

/**
 * New build… (D-76, M62): the catalog's build editor for one image (its tag's suggestions
 * included), saved to the image's catalog record. `onSaved` gets the new build for the editor
 * behind it to pick, unsaved there.
 */
export function NewBuildDialog({
  productId,
  tag = '',
  onOpenChange,
  onSaved,
}: {
  productId: string
  tag?: string
  onOpenChange: (open: boolean) => void
  onSaved: (build: BuildRef) => void
}) {
  const products = useProducts()
  const product = products.data?.find((p) => p.product_id === productId)
  const [build, setBuild] = useState<ImageBuild>({ ...BLANK_BUILD, tag })
  const payload = useMemo(
    () => (product ? { ...stripMeta(product), builds: [...(product.builds ?? []), build] } : null),
    [product, build],
  )
  const name = product?.display_name ?? productId
  const flow = useEditFlow({
    targetType: 'software_product',
    targetId: productId,
    baseRevision: product?.meta.revision ?? 0,
    payload,
    savedToast: { title: `Build ${build.tag.trim()} added to ${name}` },
    onSaved: () => {
      onSaved({ product_id: productId, tag: build.tag.trim(), ...(build.digest ? { digest: build.digest.trim().toLowerCase() } : {}) })
      onOpenChange(false)
    },
  })
  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>New build of {name}</DialogTitle>
          <DialogDescription>
            Saved to {name} in the Catalog, where every service shares it. What you are editing then picks it, still
            unsaved.
          </DialogDescription>
        </DialogHeader>
        {product ? (
          <BuildGroup
            productId={productId}
            repository={product.image_repository ?? null}
            imageName={imageShortName(product)}
            custom={product.image_source === 'custom'}
            build={build}
            others={product.builds ?? []}
            onChange={(next) => next && setBuild(next)}
            removable={false}
          />
        ) : (
          <p className="text-sm text-text-muted">{products.isLoading ? 'Loading the image…' : `${productId} is not in the catalog.`}</p>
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
