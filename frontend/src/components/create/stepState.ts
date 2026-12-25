import { useCallback, useEffect, useState } from 'react'

import type { Step } from './steps'

export const REVIEW_STEP: Step = { value: 'review', label: 'Review' }

/**
 * A create draft kept for the browser session (DESIGN.md §6): it resumes when the flow
 * is reopened and is cleared on save or Discard.
 */
export function useSessionDraft<T>(key: string | null, blank: T): [T, (next: T | ((d: T) => T)) => void, () => void] {
  const storageKey = key ? `tps:draft:${key}` : null
  const [draft, setDraftState] = useState<T>(() => {
    if (!storageKey) return blank
    try {
      const raw = sessionStorage.getItem(storageKey)
      return raw ? (JSON.parse(raw) as T) : blank
    } catch {
      return blank
    }
  })
  useEffect(() => {
    if (!storageKey) return
    if (JSON.stringify(draft) === JSON.stringify(blank)) sessionStorage.removeItem(storageKey)
    else sessionStorage.setItem(storageKey, JSON.stringify(draft))
  }, [storageKey, draft, blank])
  const clear = useCallback(() => {
    if (storageKey) sessionStorage.removeItem(storageKey)
  }, [storageKey])
  return [draft, setDraftState, clear]
}

/** Records whose name or ID equals the typed name or ID (case-insensitive). */
export function findDuplicates<T>(
  records: T[] | undefined,
  name: string,
  id: string,
  pick: (r: T) => { id: string; name: string },
): T[] {
  const n = name.trim().toLowerCase()
  const i = id.trim().toLowerCase()
  if (!n && !i) return []
  return (records ?? []).filter((r) => {
    const p = pick(r)
    return (n && p.name.toLowerCase() === n) || (i && p.id.toLowerCase() === i)
  })
}
