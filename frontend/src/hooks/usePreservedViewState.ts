import { useCallback, useEffect, useMemo, useRef } from 'react'
import { useSearchParams } from 'react-router'

/**
 * View state (section filters, sort, page, expanded rows) kept in URL params and
 * sessionStorage so it survives saves, rebuilds and navigation (frontend/CLAUDE.md).
 * Precedence: URL → sessionStorage → defaults. Values are strings; callers parse them.
 */
export type ViewState = Record<string, string>

const storageKey = (key: string) => `tps:view:${key}`

export function readStored(key: string): ViewState {
  try {
    const raw = sessionStorage.getItem(storageKey(key))
    return raw ? (JSON.parse(raw) as ViewState) : {}
  } catch {
    return {}
  }
}

function writeStored(key: string, state: ViewState) {
  sessionStorage.setItem(storageKey(key), JSON.stringify(state))
}

/** `?a=1&b=2` for links into a section, restoring its last stored state. */
export function preservedSearch(key: string): string {
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(readStored(key))) if (v) params.set(k, v)
  const qs = params.toString()
  return qs ? `?${qs}` : ''
}

export function usePreservedViewState<T extends ViewState>(
  key: string,
  defaults: T,
): [T, (patch: Partial<T>) => void] {
  const [params, setParams] = useSearchParams()
  const defaultsKey = JSON.stringify(defaults)
  const stable = useMemo(() => JSON.parse(defaultsKey) as T, [defaultsKey])

  const state = useMemo(() => {
    const out = { ...stable, ...readStored(key) } as ViewState
    for (const k of Object.keys(stable)) {
      const v = params.get(k)
      if (v !== null) out[k] = v
    }
    return out as T
  }, [key, params, stable])

  // Keep URL and storage in step with the resolved state (e.g. restored from storage).
  useEffect(() => {
    writeStored(key, state)
    const next = new URLSearchParams(params)
    let changed = false
    for (const [k, v] of Object.entries(state)) {
      const want = v && v !== stable[k] ? v : null
      if (next.get(k) !== want) {
        changed = true
        if (want === null) next.delete(k)
        else next.set(k, want)
      }
    }
    if (changed) setParams(next, { replace: true })
  }, [key, state, params, setParams, stable])

  const update = useCallback(
    (patch: Partial<T>) => {
      setParams(
        (prev) => {
          const merged = { ...state, ...patch } as ViewState
          writeStored(key, merged)
          const next = new URLSearchParams(prev)
          for (const [k, v] of Object.entries(merged)) {
            if (v && v !== stable[k]) next.set(k, v)
            else next.delete(k)
          }
          return next
        },
        { replace: true },
      )
    },
    [key, setParams, state, stable],
  )

  return [state, update]
}

/** Expanded rows as a set, stored in the same view state under `open`. */
export function useExpandedRows(
  state: { open?: string },
  update: (patch: { open: string }) => void,
): [Set<string>, (id: string) => void] {
  const open = useMemo(() => new Set(state.open ? state.open.split(',') : []), [state.open])
  const toggle = useCallback(
    (id: string) => {
      const next = new Set(open)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      update({ open: [...next].join(',') })
    },
    [open, update],
  )
  return [open, toggle]
}

/** Saves window scroll per section and restores it once `ready` (data loaded). */
export function usePreservedScroll(key: string, ready: boolean) {
  const restored = useRef(false)
  useEffect(() => {
    if (!ready || restored.current) return
    restored.current = true
    const y = Number(sessionStorage.getItem(`tps:scroll:${key}`) ?? 0)
    if (y > 0) window.scrollTo(0, y)
  }, [key, ready])
  useEffect(() => {
    let frame = 0
    const onScroll = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() =>
        sessionStorage.setItem(`tps:scroll:${key}`, String(window.scrollY)),
      )
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
    }
  }, [key])
}
