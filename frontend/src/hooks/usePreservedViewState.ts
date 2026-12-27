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

/**
 * View state some sections hold in common (D-47: the team filter of Platforms, Services
 * and Software): `fields` are stored once under `key`; when one changes, each of `pages`
 * forgets its `reset` fields (e.g. back to page 1), so none opens on a page of another filter.
 */
export interface SharedViewState {
  key: string
  fields: readonly string[]
  pages: readonly string[]
  reset: readonly string[]
}

/** `?a=1&b=2` for links into a section, restoring its last stored state (and any shared state). */
export function preservedSearch(key: string, shared?: SharedViewState): string {
  const params = new URLSearchParams()
  const stored = { ...readStored(key), ...(shared ? pick(readStored(shared.key), shared.fields) : {}) }
  for (const [k, v] of Object.entries(stored)) if (v) params.set(k, v)
  const qs = params.toString()
  return qs ? `?${qs}` : ''
}

function pick(state: ViewState, fields: readonly string[]): ViewState {
  return Object.fromEntries(Object.entries(state).filter(([k]) => fields.includes(k)))
}

/** Writes a section's state, splitting off the shared fields (D-47). */
function writeState(key: string, state: ViewState, shared?: SharedViewState) {
  if (!shared) return writeStored(key, state)
  writeStored(key, Object.fromEntries(Object.entries(state).filter(([k]) => !shared.fields.includes(k))))
  const before = readStored(shared.key)
  const after = { ...before, ...pick(state, shared.fields) }
  if (shared.fields.some((f) => (before[f] ?? '') !== (after[f] ?? ''))) {
    for (const page of shared.pages) {
      if (page === key) continue
      const stored = readStored(page)
      for (const f of shared.reset) delete stored[f]
      writeStored(page, stored)
    }
  }
  writeStored(shared.key, after)
}

export function usePreservedViewState<T extends ViewState>(
  key: string,
  defaults: T,
  shared?: SharedViewState,
): [T, (patch: Partial<T>) => void] {
  const [params, setParams] = useSearchParams()
  const defaultsKey = JSON.stringify(defaults)
  const stable = useMemo(() => JSON.parse(defaultsKey) as T, [defaultsKey])

  const state = useMemo(() => {
    const out = { ...stable, ...readStored(key), ...(shared ? pick(readStored(shared.key), shared.fields) : {}) } as ViewState
    for (const k of Object.keys(stable)) {
      const v = params.get(k)
      if (v !== null) out[k] = v
    }
    return out as T
  }, [key, params, stable, shared])

  // Keep URL and storage in step with the resolved state (e.g. restored from storage).
  useEffect(() => {
    writeState(key, state, shared)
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
  }, [key, state, params, setParams, stable, shared])

  const update = useCallback(
    (patch: Partial<T>) => {
      setParams(
        (prev) => {
          const merged = { ...state, ...patch } as ViewState
          writeState(key, merged, shared)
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
    [key, setParams, state, stable, shared],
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
      frame = requestAnimationFrame(() => sessionStorage.setItem(`tps:scroll:${key}`, String(window.scrollY)))
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
    }
  }, [key])
}
