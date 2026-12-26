import { useCallback, useMemo, useState } from 'react'

import type { TableDensity } from '@/components/ui/table'

// Table state helpers (DESIGN.md §4). Sorting is plain column sorting (frontend/CLAUDE.md).

/** Sort state as a string: `name` ascending, `-name` descending, `` none. */
export type SortState = string

export function nextSort(current: SortState, column: string): SortState {
  if (current === column) return `-${column}`
  if (current === `-${column}`) return ''
  return column
}

/** Plain column sort (names, counts); with no sort the backend's order is kept. */
export function sortRows<T>(rows: T[], sort: SortState, value: (row: T, column: string) => string | number): T[] {
  if (!sort) return rows
  const desc = sort.startsWith('-')
  const column = desc ? sort.slice(1) : sort
  return [...rows].sort((a, b) => {
    const x = value(a, column)
    const y = value(b, column)
    const c =
      typeof x === 'number' && typeof y === 'number'
        ? x - y
        : String(x).localeCompare(String(y), undefined, { sensitivity: 'base', numeric: true })
    return desc ? -c : c
  })
}

interface StoredSettings {
  hidden: string[]
  density: TableDensity
}

/** Hidden columns and density per table, kept for the browser session. */
export function useTableSettings(key: string) {
  const storageKey = `tps:table:${key}`
  const [settings, setSettings] = useState<StoredSettings>(() => {
    try {
      const raw = sessionStorage.getItem(storageKey)
      if (raw) return JSON.parse(raw) as StoredSettings
    } catch {
      /* fall through */
    }
    return { hidden: [], density: 'compact' }
  })
  const save = useCallback(
    (next: StoredSettings) => {
      setSettings(next)
      sessionStorage.setItem(storageKey, JSON.stringify(next))
    },
    [storageKey],
  )
  const hidden = useMemo(() => new Set(settings.hidden), [settings.hidden])
  // Fit to width (DESIGN.md §4): columns the table hid to fit, and ones the user asked
  // to keep anyway (never auto-hidden again this visit; the table scrolls instead).
  const [fitHidden, setFitHidden] = useState<string[]>([])
  const [pinned, setPinned] = useState<string[]>([])
  const autoHidden = useMemo(() => new Set(fitHidden), [fitHidden])
  return {
    hidden,
    autoHidden,
    density: settings.density,
    show: (col: string) => !hidden.has(col) && !autoHidden.has(col),
    toggle: (col: string) => {
      if (autoHidden.has(col)) {
        setPinned((p) => [...p, col])
        setFitHidden((f) => f.filter((c) => c !== col))
        return
      }
      save({ ...settings, hidden: hidden.has(col) ? settings.hidden.filter((c) => c !== col) : [...settings.hidden, col] })
    },
    setDensity: (density: TableDensity) => save({ ...settings, density }),
    /** Props for `<Table>`: the optional columns it may hide to fit, in order. */
    fit: (order: string[]) => ({
      autoHide: order.filter((c) => !hidden.has(c) && !pinned.includes(c)),
      onAutoHide: (keys: string[]) => setFitHidden((f) => (f.join('|') === keys.join('|') ? f : keys)),
    }),
  }
}

