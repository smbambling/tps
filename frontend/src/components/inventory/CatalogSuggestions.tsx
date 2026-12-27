import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { toast } from 'sonner'

import { ApiError } from '@/api/client'
import { invalidateAfterWrite, previewChange, saveChange } from '@/api/queries'
import type { CatalogSuggestion, ChangePreview, ChangeRequest, HelmDiscovery } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

import { Impacts } from './editFlow'

interface Pick {
  checked: boolean
  display_name: string
  anitya: boolean // D-34: use the offered Anitya project instead (starts unticked)
}

const initialPicks = (s: CatalogSuggestion[]): Record<string, Pick> =>
  Object.fromEntries(s.map((x) => [x.suggestion_id, { checked: x.selected, display_name: x.draft.display_name, anitya: false }]))

const DECLARED_TEXT = (d: boolean | null) => (d === null ? 'Not listed' : d ? 'Declared' : 'Not declared')

/**
 * D-32: components that match no catalog product, with the backend's suggested product for
 * each. Nothing is created until "Add N to catalog", which previews every product and
 * saves them through the normal preview → save (D-4). Discover then re-matches.
 */
export function CatalogSuggestions({ found, onAdded }: { found: HelmDiscovery; onAdded: () => Promise<void> }) {
  const qc = useQueryClient()
  const [picks, setPicks] = useState<Record<string, Pick>>(() => initialPicks(found.suggestions))
  const [review, setReview] = useState<{ req: ChangeRequest; preview: ChangePreview }[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const chosen = found.suggestions.filter((s) => picks[s.suggestion_id]?.checked)
  const requests = (): ChangeRequest[] =>
    chosen.map((s) => ({
      target_type: 'software_product',
      target_id: s.draft.product_id,
      operation: 'upsert',
      base_revision: 0,
      shared_profile_choices: [],
      payload: {
        ...s.draft,
        display_name: picks[s.suggestion_id].display_name.trim() || s.draft.display_name,
        ...(picks[s.suggestion_id].anitya && s.anitya_source ? { release_source: s.anitya_source } : {}),
      },
    }))
  const blocked = review?.some((r) => r.preview.impacts.some((i) => i.severity === 'blocking')) ?? false

  const run = async (fn: () => Promise<void>) => {
    setError(null)
    setBusy(true)
    try {
      await fn()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const saveAll = async (reqs: ChangeRequest[]) => {
    for (const req of reqs) await saveChange(req)
    await invalidateAfterWrite(qc)
    toast.success(`Added ${reqs.length} product${reqs.length === 1 ? '' : 's'} to the catalog`)
    setReview(null)
    await onAdded()
  }

  const add = () =>
    run(async () => {
      const reqs = requests()
      const previews = await Promise.all(reqs.map((req) => previewChange(req)))
      const needsReview = previews.some((p) => p.impacts.some((i) => i.severity !== 'info'))
      if (needsReview) setReview(reqs.map((req, n) => ({ req, preview: previews[n] })))
      else await saveAll(reqs)
    })

  const set = (id: string, patch: Partial<Pick>) => {
    setReview(null)
    setPicks((p) => ({ ...p, [id]: { ...p[id], ...patch } }))
  }

  if (found.suggestions.length === 0) return null
  return (
    <section aria-label="Not in catalog" className="space-y-2">
      <h4 className="text-xs font-medium">
        Not in catalog <span className="font-mono text-text-muted">{found.suggestions.length}</span>
      </h4>
      <p className="text-xs text-text-muted">
        These components match no catalog product. Check each suggestion before adding it; adopting them into the chart
        stays a separate step.
      </p>
      <Table aria-label="Suggested catalog products" className="table-fixed">
        <TableHeader>
          <TableRow>
            <TableHead className="w-8" />
            <TableHead>Found</TableHead>
            <TableHead className="w-[22%]">Name</TableHead>
            <TableHead className="w-[18%]">Source</TableHead>
            <TableHead className="w-28">Artifact Hub</TableHead>
            <TableHead className="w-[22%]">Check</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {found.suggestions.map((s) => {
            const p = picks[s.suggestion_id]
            const source = (p?.anitya && s.anitya_source) || s.draft.release_source || s.draft.lifecycle_source
            return (
              <TableRow key={s.suggestion_id}>
                <TableCell>
                  <input
                    type="checkbox"
                    aria-label={`Add ${p?.display_name ?? s.draft.display_name} to the catalog`}
                    checked={!!p?.checked}
                    onChange={(e) => set(s.suggestion_id, { checked: e.target.checked })}
                  />
                </TableCell>
                <TableCell className="font-mono text-xs">
                  <CellTip text={s.found}>{s.found}</CellTip>
                </TableCell>
                <TableCell>
                  <Input
                    aria-label={`Name for ${s.found}`}
                    className="h-7 w-full min-w-0 text-xs"
                    value={p?.display_name ?? ''}
                    onChange={(e) => set(s.suggestion_id, { display_name: e.target.value })}
                  />
                </TableCell>
                <TableCell className="text-xs">
                  <span className="flex min-w-0 items-center gap-2">
                    <CellTip text={s.source_note}>
                      {source ? <span className="font-mono">{source}</span> : <span className="text-text-muted">None</span>}
                    </CellTip>
                    {s.anitya_source && (
                      <label className="inline-flex shrink-0 items-center gap-1 text-text-muted">
                        <input
                          type="checkbox"
                          aria-label={`Use ${s.anitya_source} for ${p?.display_name ?? s.draft.display_name}`}
                          checked={!!p?.anitya}
                          onChange={(e) => set(s.suggestion_id, { anitya: e.target.checked })}
                        />
                        {s.anitya_note ? (
                          <CellTip inline text={`release-monitoring.org: ${s.anitya_note}`}>
                            release-monitoring.org
                          </CellTip>
                        ) : (
                          'release-monitoring.org'
                        )}
                      </label>
                    )}
                  </span>
                </TableCell>
                <TableCell className="text-xs text-text-muted">{DECLARED_TEXT(s.declared)}</TableCell>
                <TableCell className="text-xs">
                  {s.similar_note ? (
                    <CellTip text={s.similar_note} className="text-warning">
                      {s.similar_note}
                    </CellTip>
                  ) : s.selection_note ? (
                    <CellTip text={s.selection_note} className="text-text-muted">
                      {s.selection_note}
                    </CellTip>
                  ) : null}
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>

      {review && (
        <div aria-label={blocked ? "Can't add yet" : 'Check before adding'} className="space-y-2 rounded-lg border p-3">
          <p className="text-sm font-medium">{blocked ? "Can't add yet" : 'Check before adding'}</p>
          <ul className="space-y-2">
            {review
              .filter((r) => r.preview.impacts.length > 0)
              .map((r) => (
                <li key={r.req.target_id} className="space-y-1">
                  <p className="font-mono text-xs">{r.req.target_id}</p>
                  <Impacts impacts={r.preview.impacts} />
                </li>
              ))}
          </ul>
          {blocked && <p className="text-xs text-text-muted">Untick or rename the blocked products, then try again.</p>}
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-error">
          {error}
        </p>
      )}
      <div className="flex justify-end gap-2">
        {review && !blocked ? (
          <Button size="sm" disabled={busy} onClick={() => run(() => saveAll(review.map((r) => r.req)))}>
            Confirm and add {review.length}
          </Button>
        ) : (
          <Button size="sm" variant="outline" disabled={busy || chosen.length === 0 || blocked} onClick={add}>
            Add {chosen.length} to catalog
          </Button>
        )}
      </div>
    </section>
  )
}

/** D-33: the images Artifact Hub declares for this chart version, beside Discover's findings. */
export function DeclaredImages({ found }: { found: HelmDiscovery }) {
  const ah = found.artifacthub
  if (!ah) {
    return found.artifacthub_note ? <p className="text-xs text-text-muted">{found.artifacthub_note}</p> : null
  }
  return (
    <section aria-label="Declared on Artifact Hub" className="space-y-1">
      <h4 className="text-xs font-medium">
        Declared on Artifact Hub for {ah.version}{' '}
        <a href={ah.page_url} target="_blank" rel="noreferrer" className="font-normal text-primary hover:underline">
          {ah.key}
        </a>
      </h4>
      {ah.deprecated && <p className="text-xs text-warning">Artifact Hub marks this chart deprecated.</p>}
      {ah.images.length === 0 ? (
        <p className="text-xs text-text-muted">No images declared.</p>
      ) : (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 font-mono text-xs text-text-muted">
          {ah.images.map((i) => (
            <li key={i}>{i}</li>
          ))}
        </ul>
      )}
      <p className="text-xs text-text-muted">Declared images never set an installed version.</p>
    </section>
  )
}
