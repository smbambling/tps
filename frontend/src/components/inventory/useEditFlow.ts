import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, useRef, useState } from 'react'
import { toast } from 'sonner'

import { ApiError, BlockedError, ConflictError } from '@/api/client'
import { invalidateAfterWrite, previewChange, saveChange } from '@/api/queries'
import type { ChangePreview, ChangeRequest, ChangeTarget, SaveResult, SharedProfileChoice } from '@/api/types'

export interface SavedToast {
  title: string
  action?: { label: string; onClick: () => void }
}

/** A preview needs the user's confirmation when it has warnings or blocking issues (D-4). */
export const needsReview = (p: ChangePreview) => p.impacts.some((i) => i.severity !== 'info')

/**
 * Save flow (revised D-4). Save always previews first: with no warnings it saves
 * straight away; with warnings it shows the review and the next Save confirms the
 * exact request that was previewed; blocking issues can't be saved. "Show changes"
 * previews on demand. A 409 sets `conflict`; nothing is retried or overwritten.
 */
export function useSaveFlow<R>(opts: {
  requestKey: string
  preview: () => Promise<ChangePreview>
  commit: () => Promise<R>
  onSaved?: (result: R) => void | Promise<void>
  /** The confirmation after saving, with the obvious next action (D-30). Default "Saved". */
  savedToast?: SavedToast
}) {
  const { requestKey: key, preview: runPreview, commit, onSaved, savedToast } = opts
  const [preview, setPreview] = useState<{ key: string; value: ChangePreview } | null>(null)
  const [conflict, setConflict] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  // Set once a save succeeds, until the editor moves on (onSaved navigates or reloads).
  // Previewing the same request again would now report its own record as "ID in use".
  const savedKey = useRef<string | null>(null)

  const current = preview?.key === key ? preview.value : null
  const blocked = current?.impacts.some((i) => i.severity === 'blocking') ?? false

  const handle = useCallback(
    (e: unknown) => {
      if (e instanceof ConflictError) setConflict(true)
      else if (e instanceof BlockedError) setPreview({ key, value: e.preview })
      else if (e instanceof ApiError) setError(e)
      else setError(new ApiError(0, String(e)))
    },
    [key],
  )

  const run = useCallback(
    async (fn: () => Promise<void>) => {
      setError(null)
      setBusy(true)
      try {
        await fn()
      } catch (e) {
        handle(e)
      } finally {
        setBusy(false)
      }
    },
    [handle],
  )

  /** "Show changes": preview without saving. */
  const review = useCallback(
    () =>
      savedKey.current === key
        ? Promise.resolve()
        : run(async () => setPreview({ key, value: await runPreview() })),
    [key, run, runPreview],
  )

  const save = useCallback(
    () =>
      run(async () => {
        // A review already on screen for this exact request is the confirmation.
        const p = current ?? (await runPreview())
        if (p.impacts.some((i) => i.severity === 'blocking') || (!current && needsReview(p))) {
          setPreview({ key, value: p })
          return
        }
        if (p.diffs.length === 0) {
          setPreview(null)
          toast('No changes to save')
          return
        }
        const result = await commit()
        savedKey.current = key
        setPreview(null)
        const notes = p.impacts.filter((i) => i.severity === 'info').map((i) => i.message)
        toast.success(savedToast?.title ?? 'Saved', {
          description: notes.length ? notes.join(' ') : undefined,
          action: savedToast?.action,
        })
        await onSaved?.(result)
      }),
    [commit, current, key, onSaved, run, runPreview, savedToast],
  )

  const reset = useCallback(() => {
    setPreview(null)
    setConflict(false)
    setError(null)
  }, [])

  return {
    preview: current,
    /** The review on screen has warnings: Save now means "confirm". */
    confirming: current != null && needsReview(current) && !blocked,
    blocked,
    conflict,
    error,
    busy,
    review,
    save,
    reset,
  }
}

/** Inventory records (platforms, services, teams, catalog products) via /changes. */
export function useEditFlow(opts: {
  targetType: ChangeTarget
  targetId: string
  baseRevision: number
  payload: object | null
  choices?: SharedProfileChoice[]
  onSaved?: (result: SaveResult) => void | Promise<void>
  savedToast?: SavedToast
}) {
  const qc = useQueryClient()
  const { targetType, targetId, baseRevision, payload, choices, onSaved, savedToast } = opts
  const request = useMemo<ChangeRequest>(
    () => ({
      target_type: targetType,
      target_id: targetId,
      operation: 'upsert',
      base_revision: baseRevision,
      payload: payload ?? {},
      shared_profile_choices: choices ?? [],
    }),
    [targetType, targetId, baseRevision, payload, choices],
  )
  const preview = useCallback(() => previewChange(request), [request])
  const commit = useCallback(async () => {
    const result = await saveChange(request)
    await invalidateAfterWrite(qc)
    return result
  }, [qc, request])
  return useSaveFlow({ requestKey: JSON.stringify(request), preview, commit, onSaved, savedToast })
}

export type EditFlow = ReturnType<typeof useSaveFlow>
