import { useCallback, useEffect, useRef, useState } from 'react'

import { api } from '@/api/client'
import type { PageParams } from '@/api/queries'

/** The most records one acceptance's create steps read (`GET /acceptances/findings`). */
export const MAX_RECORDS = 200

/**
 * Bulk selection on the Platforms and Services lists (D-96, M85b): the selection survives paging
 * and is cleared when a filter or the search changes. "Select all N matching" reads every page of
 * the same filtered list from the backend (200 at a time); nothing is filtered here.
 */
export function useRecordSelection<Row>(opts: {
  params: PageParams
  path: string
  idOf: (row: Row) => string
}) {
  const { params, path, idOf } = opts
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [loading, setLoading] = useState(false)
  const filters = JSON.stringify({ ...params, page: undefined })
  const last = useRef(filters)
  useEffect(() => {
    if (last.current === filters) return
    last.current = filters
    setPicked(new Set())
  }, [filters])
  const idRef = useRef(idOf)
  useEffect(() => {
    idRef.current = idOf
  })

  const toggle = useCallback((id: string, on: boolean) => {
    setPicked((prev) => {
      const next = new Set(prev)
      if (on) next.add(id)
      else next.delete(id)
      return next
    })
  }, [])
  const setMany = useCallback((ids: string[], on: boolean) => {
    setPicked((prev) => {
      const next = new Set(prev)
      for (const id of ids) {
        if (on) next.add(id)
        else next.delete(id)
      }
      return next
    })
  }, [])
  const selectAll = useCallback(async () => {
    setLoading(true)
    try {
      const ids: string[] = []
      for (let page = 1; ; page++) {
        const view = await api<{ rows: Row[]; page: { total: number; page_size: number } }>(path, {
          query: { ...params, page, page_size: MAX_RECORDS },
        })
        ids.push(...view.rows.map((r) => idRef.current(r)))
        if (view.rows.length === 0 || ids.length >= view.page.total) break
      }
      setPicked(new Set(ids))
    } finally {
      setLoading(false)
    }
  }, [params, path])
  const clear = useCallback(() => setPicked(new Set()), [])
  return { picked, toggle, setMany, selectAll, clear, loading }
}
