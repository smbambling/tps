import type { Finding } from '@/api/types'

// One date format across the app (D-29): ISO dates, 24-hour local times.

const pad = (n: number) => String(n).padStart(2, '0')
const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/

/** `2026-12-24`. Date-only values are shown as stored (no time-zone shift). */
export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  if (DATE_ONLY.test(value)) return value
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** `2026-12-24 21:09` in local time. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  return `${formatDate(value)} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** A version without a leading `v`/`V` (`v4.5.6` → `4.5.6`), for display only (D-37). */
export function displayVersion(value: string): string {
  return value.replace(/^[vV](?=\d)/, '')
}

/**
 * A release name without a leading `v` and Java-style build metadata (`17.0.21.1+2` → `17.0.21.1`), for
 * display only. K3s/RKE2 revisions (`+k3s1`, `+rke2r1`) are real releases and stay.
 */
export function shortVersion(value: string): string {
  return displayVersion(value).replace(/\+(?!(?:k3s|rke2r)\d+$)[0-9A-Za-z.-]+$/, '')
}

/** Where a finding applies: instance names (Services), or an installation count (Software). */
export function findingWhere(f: Finding): string | null {
  const names = f.instance_names.length ? f.instance_names : f.instance_ids
  if (names.length > 0) return `on ${names.join(', ')}`
  if (f.installation_count > 1) return `in ${f.installation_count} installations`
  return null
}
