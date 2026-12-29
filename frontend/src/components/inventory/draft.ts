import { useCallback, useEffect, useRef, useState } from 'react'

import { suggestId } from '@/api/queries'

import type { ReviewMarks } from './marks'

export function useReviewMarks(
  initial: string[] = [],
): ReviewMarks & { reset: (p: string[]) => void; any: (prefixes: string[]) => boolean } {
  const [paths, setPaths] = useState(() => new Set(initial))
  return {
    has: (p) => paths.has(p),
    any: (prefixes) => [...paths].some((p) => prefixes.some((x) => p.startsWith(x))),
    clear: (p) =>
      setPaths((prev) => {
        if (!prev.has(p)) return prev
        const next = new Set(prev)
        next.delete(p)
        return next
      }),
    reset: (p) => setPaths(new Set(p)),
  }
}

/**
 * Suggests an ID from the name via `/ids/suggest` (the backend owns ID rules) until the
 * user types their own. Only while `enabled` (before the first save; IDs lock after).
 */
export function useSuggestedId(opts: {
  enabled: boolean
  kind: string
  name: string
  category?: string
  /** A catalog product's type: a container image's ID ends in `-image` (D-65 note). */
  packageType?: string
  onSuggest: (id: string) => void
}) {
  const { enabled, kind, name, category, packageType, onSuggest } = opts
  const [touched, setTouched] = useState(false)
  const cb = useRef(onSuggest)
  useEffect(() => {
    cb.current = onSuggest
  })
  useEffect(() => {
    if (!enabled || touched || !name.trim()) return
    let live = true
    const t = setTimeout(() => {
      suggestId(kind, name, category, packageType)
        .then((r) => live && cb.current(r.id))
        .catch(() => {})
    }, 250)
    return () => {
      live = false
      clearTimeout(t)
    }
  }, [enabled, touched, kind, name, category, packageType])
  const markTouched = useCallback(() => setTouched(true), [])
  return { markTouched, touched }
}
