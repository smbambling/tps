import type { FocusKind, PackageType, PlatformCategory, RecordKind } from '@/api/types'
import { plural } from '@/lib/format'

// The one list of each, in display order, for pickers and filters. Labels come from the
// backend (`/labels`).

export const PLATFORM_CATEGORIES: readonly PlatformCategory[] = ['vm', 'physical', 'cluster', 'managed', 'appliance', 'local_host', 'other']

export const PACKAGE_TYPES: readonly PackageType[] = ['software', 'helm-chart', 'image']

/** A record's kind in reports, as a row's kind line names it. */
export const RECORD_KIND_TEXT: Record<RecordKind, string> = {
  platform: 'Platform',
  service: 'Service',
}

/** The Kind control's choices (D-54), on Where to focus and Completed work. */
export const KIND_CHOICES: readonly { value: FocusKind; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'platform', label: 'Platforms' },
  { value: 'service', label: 'Services' },
]

export const FOCUS_KINDS: readonly FocusKind[] = KIND_CHOICES.map((k) => k.value)

/** A count's split by kind for accessible names and hovers: "3 platforms, 2 services". The
 * counts are the backend's. */
export function kindSplit(c: { platform_count: number; service_count: number }): string {
  return [plural(c.platform_count, 'platform'), plural(c.service_count, 'service')].join(', ')
}
