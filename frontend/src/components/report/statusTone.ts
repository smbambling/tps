import type { CatalogRefresh, LifecycleStatus, SupportEndsBand } from '@/api/types'

/** Presentation only: maps a backend status to one of the four tones (D-30). */
export type StatusTone = 'error' | 'warning' | 'success' | 'neutral'

export const BAND_TONE: Record<SupportEndsBand, StatusTone> = {
  red: 'error',
  amber: 'warning',
  green: 'success',
  gray: 'neutral',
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
}

