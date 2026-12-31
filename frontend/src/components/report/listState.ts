import type { CustomerFacing, PackageType, PlatformCategory, SummaryStatus, UpdateLine } from '@/api/types'
import type { ColumnDef } from '@/components/table/toolkit'
import { useExpandedRows, usePreservedViewState, type SharedViewState } from '@/hooks/usePreservedViewState'
import type { ListPage } from '@/lib/routes'
import { PLATFORM_CATEGORIES } from '@/lib/kinds'

// The Platforms, Services and Software pages (D-47): their view state and columns.

export const LIST_PAGES: readonly ListPage[] = ['platforms', 'services', 'software']

/** D-47: one team filter for the three list pages; changing it sends each back to page 1. */
export const LIST_TEAM: SharedViewState = { key: 'lists', fields: ['team_id'], pages: LIST_PAGES, reset: ['page'] }

export const LIST_DEFAULTS = {
  q: '',
  team_id: '',
  status: '',
  criticality: '',
  software: '',
  version: '',
  upgrades: '',
  category: '',
  updates: '',
  kind: '',
  customer_facing: '',
  page: '1',
  open: '',
  sort: '',
}
export const LIST_CLEARED = {
  q: '',
  team_id: '',
  status: '',
  criticality: '',
  software: '',
  version: '',
  upgrades: '',
  category: '',
  updates: '',
  kind: '',
  customer_facing: '',
  page: '1',
}
/** The status filter's values: the cards' four, then Supported and No end yet (no cards; D-53, D-79). */
export const STATUSES: SummaryStatus[] = ['red', 'amber', 'update', 'gray', 'green', 'open']
/** Business criticality, for the Platforms and Services filter (D-53). */
export const CRITICALITIES = ['critical', 'high', 'moderate', 'low', 'not_assessed']
/** D-80: the Updates filter, on all three list pages (`status=update` stays all updates). */
export const UPDATE_LINES: UpdateLine[] = ['same_line', 'newer_line']
export const UPDATE_LINE_LABELS: Record<UpdateLine, string> = {
  same_line: 'Same release line',
  newer_line: 'Newer release line',
}
/** D-80: the Software page's Kind filter. */
export const KINDS: PackageType[] = ['software', 'helm-chart', 'image']
export const KIND_LABELS: Record<PackageType, string> = {
  software: 'Software',
  'helm-chart': 'Helm charts',
  image: 'Container images',
}
/** Services' Customer-facing chips, Yes first (as Summary's exposure reads). */
export const CUSTOMER_FACING: CustomerFacing[] = ['yes', 'no', 'not_assessed']
/** Platform categories, for the Platforms filter (D-65: hosts and images read apart). */
export const CATEGORIES = PLATFORM_CATEGORIES

/** A list page's view state: its own status, search, page, sort and open rows, and the shared team. */
export function useListState(page: ListPage) {
  const [state, update] = usePreservedViewState(page, LIST_DEFAULTS, LIST_TEAM)
  const [open, toggle] = useExpandedRows(state, update)
  const status = STATUSES.includes(state.status as SummaryStatus) ? (state.status as SummaryStatus) : undefined
  // Software has no criticality (D-53).
  const criticality = page !== 'software' && CRITICALITIES.includes(state.criticality) ? state.criticality : undefined
  // Software (D-53, from the Support roadmap): a product, optionally its version line.
  const software = page !== 'software' && state.software ? state.software : undefined
  // Upgrades due (D-53, D-54): per version on Software, per record on Platforms and Services.
  const upgrades = state.upgrades === '1'
  // D-65: Platforms only.
  const category =
    page === 'platforms' && CATEGORIES.includes(state.category as PlatformCategory)
      ? (state.category as PlatformCategory)
      : undefined
  const updates = UPDATE_LINES.includes(state.updates as UpdateLine) ? (state.updates as UpdateLine) : undefined
  // D-80: Software only.
  const kind = page === 'software' && KINDS.includes(state.kind as PackageType) ? (state.kind as PackageType) : undefined
  // Services only.
  const customerFacing =
    page === 'services' && CUSTOMER_FACING.includes(state.customer_facing as CustomerFacing)
      ? (state.customer_facing as CustomerFacing)
      : undefined
  const params = {
    team_id: state.team_id || undefined,
    page: Number(state.page) || 1,
    status,
    q: state.q.trim() || undefined,
    criticality,
    software,
    version: software && state.version ? state.version : undefined,
    upgrades: upgrades ? ('true' as const) : undefined,
    category,
    updates,
    kind,
    customer_facing: customerFacing,
  }
  return {
    state,
    update,
    open,
    toggle,
    params,
    status,
    criticality,
    software,
    upgrades,
    category,
    updates,
    kind,
    customerFacing,
    page,
  }
}

export type ListState = ReturnType<typeof useListState>

/** Column sorting only when every row is on one page, so it never sorts a partial list. */
export function useSort(t: ListState, total: number, pageSize: number) {
  const enabled = total <= pageSize
  return { sort: enabled ? t.state.sort : '', enabled, onSort: (s: string) => t.update({ sort: s }) }
}

export type ListSort = ReturnType<typeof useSort>

export const OWNER_COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Name', hideable: false },
  { key: 'team', label: 'Team' },
  { key: 'version', label: 'Version' },
  { key: 'lifecycle', label: 'Lifecycle' },
  { key: 'support', label: 'Support ends', hideable: false },
]

/** Columns after the name, for child rows (empty cells under Team and Software). */
export function childColumns(show: (c: string) => boolean, software = false): string[] {
  return [
    ...(show('team') ? ['team'] : []),
    ...(show('version') ? ['version'] : []),
    ...(show('lifecycle') ? ['lifecycle'] : []),
    'support',
    ...(software && show('software') ? ['software'] : []),
    'actions',
  ]
}
