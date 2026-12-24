import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, useState } from 'react'
import { toast } from 'sonner'

import { ApiError, BlockedError, ConflictError } from '@/api/client'
import { invalidateAfterWrite, previewChange, saveChange } from '@/api/queries'
import type { ChangePreview, ChangeRequest, SaveResult, SharedProfileChoice, TargetType } from '@/api/types'

/**
 * Preview → save (D-4). Save is only possible for the exact request last previewed,
 * and never when the preview has blocking impacts. A 409 sets `conflict` and nothing
 * is retried or overwritten.
 */
export function useEditFlow(opts: {
  targetType: TargetType
  targetId: string
  baseRevision: number
  payload: object | null
  choices?: SharedProfileChoice[]
  onSaved?: (result: SaveResult) => void | Promise<void>
}) {
  const qc = useQueryClient()
  const { targetType, targetId, baseRevision, payload, choices, onSaved } = opts
  const [preview, setPreview] = useState<{ key: string; value: ChangePreview } | null>(null)
  const [conflict, setConflict] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)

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
  const key = JSON.stringify(request)
  const current = preview?.key === key ? preview.value : null
  const blocked = current?.impacts.some((i) => i.severity === 'blocking') ?? false

  const handle = useCallback((e: unknown, k: string) => {
    if (e instanceof ConflictError) setConflict(true)
    else if (e instanceof BlockedError) setPreview({ key: k, value: e.preview })
    else if (e instanceof ApiError) setError(e)
    else setError(new ApiError(0, String(e)))
  }, [])

  const review = useCallback(async () => {
    setError(null)
    setBusy(true)
    try {
      setPreview({ key, value: await previewChange(request) })
    } catch (e) {
      handle(e, key)
    } finally {
      setBusy(false)
    }
  }, [handle, key, request])

  const save = useCallback(async () => {
    if (!current || blocked) return
    setError(null)
    setBusy(true)
    try {
      const result = await saveChange(request)
      setPreview(null)
      await invalidateAfterWrite(qc)
      toast.success('Saved')
      await onSaved?.(result)
    } catch (e) {
      handle(e, key)
    } finally {
      setBusy(false)
    }
  }, [blocked, current, handle, key, onSaved, qc, request])

  const reset = useCallback(() => {
    setPreview(null)
    setConflict(false)
    setError(null)
  }, [])

  return { preview: current, blocked, conflict, error, busy, review, save, reset }
}

export type EditFlow = ReturnType<typeof useEditFlow>
