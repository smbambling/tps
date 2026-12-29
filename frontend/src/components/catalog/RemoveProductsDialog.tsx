import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { toast } from 'sonner'

import { ApiError, BlockedError, ConflictError, STALE_MESSAGE } from '@/api/client'
import { invalidateAfterWrite, previewRemoveBatch, saveRemoveBatch } from '@/api/queries'
import type { CatalogEntry, ChangeRequest } from '@/api/types'
import { ErrorNote } from '@/components/inventory/editFlow'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

/**
 * Catalog bulk removal: previews every selected product together (D-4), then removes the
 * ones nothing blocks in one save. Products still installed stay, named with the records
 * that use them; the backend decides which those are.
 */
export function RemoveProductsDialog({
  open,
  onOpenChange,
  entries,
  onRemoved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  entries: CatalogEntry[]
  onRemoved: (ids: string[]) => void
}) {
  const qc = useQueryClient()
  const [saveError, setSaveError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const request = (list: CatalogEntry[]): ChangeRequest[] =>
    list.map((e) => ({
      target_type: 'software_product',
      target_id: e.product_id,
      operation: 'remove',
      base_revision: e.revision,
      payload: {},
      shared_profile_choices: [],
    }))
  const check = useQuery({
    queryKey: ['remove-batch-preview', entries.map((e) => [e.product_id, e.revision])],
    queryFn: () => previewRemoveBatch({ changes: request(entries) }),
    enabled: open && entries.length > 0,
    gcTime: 0,
    staleTime: 0,
  })
  const err = saveError ?? check.error
  const conflict = err instanceof ConflictError
  const error =
    err && !conflict ? (err instanceof ApiError ? err : new ApiError(0, String(err))) : null
  const previews = check.data?.previews
  const blockedBy = new Map(
    (previews ?? []).flatMap((p) => {
      const b = p.impacts.filter((i) => i.severity === 'blocking')
      return b.length ? [[p.target_id, b] as const] : []
    }),
  )
  const removable = previews ? entries.filter((e) => !blockedBy.has(e.product_id)) : []
  const kept = entries.filter((e) => blockedBy.has(e.product_id))

  const remove = async () => {
    setBusy(true)
    setSaveError(null)
    try {
      await saveRemoveBatch({ changes: request(removable) })
      onOpenChange(false)
      await invalidateAfterWrite(qc)
      toast.success(`Removed ${plural(removable.length, 'product')}`)
      onRemoved(removable.map((e) => e.product_id))
    } catch (e) {
      setSaveError(e)
    } finally {
      setBusy(false)
    }
  }
  const reload = async () => {
    setSaveError(null)
    onOpenChange(false)
    await invalidateAfterWrite(qc)
  }

  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent className="sm:max-w-lg">
        <AlertDialogHeader>
          <AlertDialogTitle>Remove {plural(entries.length, 'product')}?</AlertDialogTitle>
          <AlertDialogDescription>
            This cannot be undone. Products still installed on a platform or service stay in the catalog.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {conflict && (
          <p role="alert" className="flex items-center gap-2 text-sm text-warning">
            {STALE_MESSAGE}
            <Button size="sm" variant="link" className="h-auto px-0" onClick={reload}>
              Reload
            </Button>
          </p>
        )}
        {!(err instanceof BlockedError) && <ErrorNote error={conflict ? null : error} />}
        {err instanceof BlockedError && (
          <p role="alert" className="text-sm text-error">
            {err.preview.target_id} is now in use, so nothing was removed. Reload and try again.
          </p>
        )}
        {!previews ? (
          !error && !conflict && <p className="text-xs text-text-muted">Checking…</p>
        ) : (
          <div className="max-h-72 space-y-3 overflow-y-auto text-sm">
            {removable.length > 0 && (
              <section aria-label="To remove" className="space-y-1">
                <h3 className="text-xs font-semibold">To remove ({removable.length})</h3>
                <ul className="space-y-0.5">
                  {removable.map((e) => (
                    <li key={e.product_id} className="flex min-w-0 items-baseline gap-2">
                      <span className="truncate">{e.display_name}</span>
                      <span className="shrink-0 font-mono text-xs text-text-muted">{e.product_id}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {kept.length > 0 && (
              <section aria-label="Kept" className="space-y-1">
                <h3 className="text-xs font-semibold text-warning">Kept, still installed ({kept.length})</h3>
                <ul className="space-y-1">
                  {kept.map((e) => {
                    const users = blockedBy.get(e.product_id)!.flatMap((i) => i.affected_ids)
                    return (
                      <li key={e.product_id} className="min-w-0">
                        <span className="font-medium">{e.display_name}</span>{' '}
                        <span className="text-xs text-text-muted">
                          used by <span className="font-mono">{users.slice(0, 3).join(', ')}</span>
                          {users.length > 3 && ` and ${users.length - 3} more`}
                        </span>
                      </li>
                    )
                  })}
                </ul>
              </section>
            )}
          </div>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <Button variant="destructive" disabled={busy || conflict || removable.length === 0} onClick={remove}>
            {removable.length > 0 ? `Remove ${plural(removable.length, 'product')}` : 'Remove'}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
