import { useCatalogSummary } from '@/api/queries'
import type { CatalogEntry, CatalogRefresh, PackageType } from '@/api/types'
import { sortRows } from '@/components/table/tableState'
import { readStored } from '@/hooks/usePreservedViewState'
import { PACKAGE_TYPES } from '@/lib/kinds'

export const CATALOG_VIEW = { q: '', type: '', refresh: '', sort: '' }
export type CatalogView = typeof CATALOG_VIEW

/** Refresh-outcome filters; Not refreshed and No sources read the same to a user. */
export const REFRESH_FILTERS: { value: string; label: string; match: CatalogRefresh[] }[] = [
  { value: 'failed', label: 'Failed', match: ['failed'] },
  { value: 'advisory', label: 'Suggestion', match: ['advisory'] },
  { value: 'untracked', label: 'No sources', match: ['no_sources'] },
]

export function filterCatalog(rows: CatalogEntry[], view: CatalogView, except?: keyof CatalogView): CatalogEntry[] {
  const q = view.q.trim().toLowerCase()
  const refresh = REFRESH_FILTERS.find((f) => f.value === view.refresh)
  return rows.filter(
    (e) =>
      (except === 'type' || !view.type || (view.type === 'os' ? !!e.operating_system : e.package_type === view.type)) &&
      (except === 'refresh' || !refresh || refresh.match.includes(e.refresh)) &&
      (!q ||
        [
          e.display_name,
          e.product_id,
          e.lifecycle_source ?? '',
          e.release_source ?? '',
          e.image_repository ?? '',
          e.chart_reference ?? '',
        ].some((v) =>
          v.toLowerCase().includes(q),
        )),
  )
}

/** D-87: rows by section (Software, Helm charts, Container images), sorted within each. */
export function sortCatalog(rows: CatalogEntry[], sort: string): CatalogEntry[] {
  const sorted = sortRows(rows, sort, (e, c) => (c === 'used' ? e.usage_count : e.display_name))
  const rank = (e: CatalogEntry) => {
    const i = PACKAGE_TYPES.indexOf(e.package_type as PackageType)
    return i < 0 ? PACKAGE_TYPES.length : i
  }
  return sorted.map((e, i) => ({ e, i })).sort((a, b) => rank(a.e) - rank(b.e) || a.i - b.i).map((x) => x.e)
}

/** The catalog list in its current view order; the editor's Previous / Next follows it. */
export function useCatalogOrder(): string[] {
  const summary = useCatalogSummary()
  const view = { ...CATALOG_VIEW, ...readStored('catalog') } as CatalogView
  return sortCatalog(filterCatalog(summary.data ?? [], view), view.sort).map((e) => e.product_id)
}
