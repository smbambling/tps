import type { FocusKind, PackageType, PlatformCategory, RecordKind } from '@/api/types'
import { plural } from '@/lib/format'

// The one list of each, in display order, for pickers and filters (D-65 added `image`,
// shown as Container image). Labels come from the backend (`/labels`).

export const PLATFORM_CATEGORIES: readonly PlatformCategory[] = ['vm', 'physical', 'cluster', 'managed', 'appliance', 'image', 'local_host', 'other']

export const PACKAGE_TYPES: readonly PackageType[] = ['software', 'helm-chart', 'image']

/** D-66: a record's kind in reports, as a row's kind line names it. */
export const RECORD_KIND_TEXT: Record<RecordKind, string> = {
  platform: 'Platform',
  image: 'Container image',
  service: 'Service',
}

/** The Kind control's choices (D-54, D-66), on Where to focus and Completed work. */
export const KIND_CHOICES: readonly { value: FocusKind; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'platform', label: 'Platforms' },
  { value: 'image', label: 'Container images' },
  { value: 'service', label: 'Services' },
]

export const FOCUS_KINDS: readonly FocusKind[] = KIND_CHOICES.map((k) => k.value)

/**
 * A count's split by kind for accessible names and hovers (D-66): "3 platforms, 2 container
 * images, 2 services"; container images only when there are any. The counts are the backend's.
 */
export function kindSplit(c: { platform_count: number; image_count: number; service_count: number }): string {
  return [
    plural(c.platform_count, 'platform'),
    ...(c.image_count > 0 ? [plural(c.image_count, 'container image')] : []),
    plural(c.service_count, 'service'),
  ].join(', ')
}
