import type { PackageType, PlatformCategory } from '@/api/types'

// The one list of each, in display order, for pickers and filters (D-65 added `image`,
// shown as Container image). Labels come from the backend (`/labels`).

export const PLATFORM_CATEGORIES: readonly PlatformCategory[] = ['vm', 'physical', 'cluster', 'managed', 'appliance', 'image', 'other']

export const PACKAGE_TYPES: readonly PackageType[] = ['software', 'helm-chart', 'image']
