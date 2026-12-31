import { toast } from 'sonner'

import { useRefreshEvidence } from '@/api/queries'
import type { CatalogEntry, RefreshRun } from '@/api/types'
import { plural } from '@/lib/format'

/** M71: the toast after refreshing selected products, from the run the backend returned. */
export function refreshedText(run: RefreshRun, ids: string[]): { text: string; failed: boolean } {
  // Results read in this run; the others were kept from earlier runs for other products.
  const fresh = run.results.filter((r) => !r.refreshed_at)
  const failed = fresh.filter((r) => !r.ok).length
  const read = new Set(fresh.flatMap((r) => r.product_ids))
  const nothing = ids.filter((id) => !read.has(id)).length
  const parts = [`Evidence refreshed for ${plural(ids.length, 'product')}`]
  if (failed > 0) parts.push(`${plural(failed, 'source')} failed`)
  if (nothing > 0) parts.push(`${nothing} had no source to read`)
  return { text: parts.join('; '), failed: failed > 0 }
}

/** M71: refresh the evidence of some catalog products; every other product keeps its own. */
export function useRefreshProducts() {
  const refresh = useRefreshEvidence()
  const run = (entries: CatalogEntry[]) => {
    const ids = entries.map((e) => e.product_id)
    refresh.mutate(ids, {
      onSuccess: (r) => {
        const { text, failed } = refreshedText(r, ids)
        if (failed) toast.warning(text, { description: 'Last refresh shows each failure.' })
        else toast.success(text)
      },
      onError: (e) => toast.error(`Refresh failed: ${e.message}`),
    })
  }
  return { run, pending: refresh.isPending }
}
