import type { SoftwareProductDraft, SourceCandidate } from '@/api/types'

/** Splits a stored `provider[:key]` reference for editing; the backend validates it. */
export function splitSource(ref: string | null): [string, string] {
  if (!ref) return ['', '']
  const i = ref.indexOf(':')
  return i < 0 ? [ref, ''] : [ref.slice(0, i), ref.slice(i + 1)]
}

/** What choosing a candidate changes in the draft: its sources and the fields it fills. */
export function applyCandidate(draft: SoftwareProductDraft, c: SourceCandidate): Partial<SoftwareProductDraft> {
  return {
    ...(c.lifecycle_source ? { lifecycle_source: c.lifecycle_source } : {}),
    release_source: c.release_source ?? draft.release_source,
    ...c.fills,
  }
}
