import type { CatalogRefresh, LifecycleStatus, SupportEndsBand, WorkMixEntry } from '@/api/types'

/** Presentation only: maps a backend status to one of the tones (D-30; `open` is D-79's grey solid circle). */
export type StatusTone = 'error' | 'warning' | 'success' | 'neutral' | 'open'

export const BAND_TONE: Record<SupportEndsBand, StatusTone> = {
  red: 'error',
  amber: 'warning',
  green: 'success',
  gray: 'neutral',
  open: 'open', // D-79: grey tone, solid circle
}

export const LIFECYCLE_TONE: Record<LifecycleStatus, StatusTone> = {
  eol: 'error',
  extended: 'warning',
  maintenance: 'warning',
  supported: 'success',
  unknown: 'neutral',
}

export const REFRESH_TONE: Record<CatalogRefresh, StatusTone> = {
  failed: 'error',
  advisory: 'warning',
  ok: 'success',
  not_refreshed: 'neutral',
  no_sources: 'neutral',
  from_contents: 'neutral',
}


// Work-type fills: shades of the primary colour plus a neutral for unspecified. Never status
// colours (DESIGN.md §2); the counts written next to the bars carry the meaning.
export const WORK_FILL: Record<WorkMixEntry['work_type'], string> = {
  feature: 'bg-primary',
  maintenance: 'bg-primary/55',
  unplanned: 'bg-primary/25',
  unspecified: 'bg-border-strong',
}
