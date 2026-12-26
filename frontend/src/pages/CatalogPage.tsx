import { PlusIcon } from 'lucide-react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router'

import { useCatalogSummary, useLabels } from '@/api/queries'
import type { CatalogEntry } from '@/api/types'
import { CATALOG_VIEW, filterCatalog, REFRESH_FILTERS, sortCatalog } from '@/components/catalog/catalogRows'
import { LinkButton } from '@/components/page/LinkButton'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { DeprecatedChartTag } from '@/components/report/badges'
import { StatusBadge } from '@/components/report/Status'
import { REFRESH_TONE } from '@/components/report/statusTone'
import {
  ActiveFilters,
  FilterChip,
  RowMenu,
  SortableHead,
  TableSettings,
  Truncate,
  type ActiveFilter,
  type ColumnDef,
} from '@/components/table/toolkit'
import { useTableSettings } from '@/components/table/tableState'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { catalogEditHref, findSourcesHref, productHref } from '@/lib/routes'

// Presentation only: the backend decides the outcome (domain/catalog.py).
const REFRESH_TEXT = {
  ok: 'OK',
  failed: 'Failed',
  advisory: 'Suggestion',
  not_refreshed: 'Not refreshed yet',
  no_sources: 'No sources',
} as const

const COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Name', hideable: false },
  { key: 'type', label: 'Type' },
  { key: 'lifecycle', label: 'Support dates from' },
  { key: 'release', label: 'New versions from' },
  { key: 'used', label: 'Used' },
  { key: 'refresh', label: 'Last refresh' },
]

export function CatalogPage() {
  const [params] = useSearchParams()
  // Links from before D-30 opened the side panel with ?product=.
  const legacy = params.get('product')
  if (legacy) return <Navigate to={legacy === 'new' ? '/catalog/new' : catalogEditHref(legacy)} replace />
  return <CatalogList />
}

function CatalogList() {
  const summary = useCatalogSummary()
  const { label } = useLabels()
  const [view, setView] = usePreservedViewState('catalog', CATALOG_VIEW)
  const settings = useTableSettings('catalog')
  const all = summary.data ?? []
  const rows = sortCatalog(filterCatalog(all, view), view.sort)
  const clear = () => setView({ q: '', type: '', refresh: '' })

  const typeCounts = filterCatalog(all, view, 'type')
  const refreshCounts = filterCatalog(all, view, 'refresh')
  const filters: ActiveFilter[] = []
  if (view.q) filters.push({ key: 'q', label: `Search: ${view.q}`, onRemove: () => setView({ q: '' }) })
  if (view.type)
    filters.push({ key: 'type', label: `Type: ${label('PackageType', view.type)}`, onRemove: () => setView({ type: '' }) })
  if (view.refresh)
    filters.push({
      key: 'refresh',
      label: `Last refresh: ${REFRESH_FILTERS.find((f) => f.value === view.refresh)?.label ?? view.refresh}`,
      onRemove: () => setView({ refresh: '' }),
    })

  return (
    <div className="max-w-6xl space-y-4">
      <PageHeader
        title="Catalog"
        actions={
          <LinkButton size="sm" to="/catalog/new">
            <PlusIcon /> New product
          </LinkButton>
        }
      />
      <Toolbar>
        <SearchInput
          label="Search catalog"
          placeholder="Search by name, ID or source"
          value={view.q}
          onChange={(v) => setView({ q: v })}
          className="w-72"
        />
        {(['software', 'helm-chart'] as const).map((t) => (
          <FilterChip
            key={t}
            active={view.type === t}
            count={typeCounts.filter((e) => e.package_type === t).length}
            onClick={() => setView({ type: view.type === t ? '' : t })}
          >
            {label('PackageType', t)}
          </FilterChip>
        ))}
        <span aria-hidden className="h-5 w-px bg-border-strong" />
        {REFRESH_FILTERS.map((f) => (
          <FilterChip
            key={f.value}
            active={view.refresh === f.value}
            count={refreshCounts.filter((e) => f.match.includes(e.refresh)).length}
            onClick={() => setView({ refresh: view.refresh === f.value ? '' : f.value })}
          >
            {f.label}
          </FilterChip>
        ))}
        <span className="ml-auto flex items-center gap-2">
          <span className="font-mono text-xs text-text-muted">
            {rows.length} of {all.length}
          </span>
          <TableSettings columns={COLUMNS} settings={settings} />
        </span>
      </Toolbar>
      <ActiveFilters filters={filters} onClearAll={clear} />

      {!summary.data ? (
        summary.error ? (
          <LoadFailed what="the catalog" error={summary.error} onRetry={() => void summary.refetch()} />
        ) : (
          <SkeletonTable columns={6} />
        )
      ) : all.length === 0 ? (
        <EmptyNothing
          title="No products yet"
          action={
            <LinkButton size="sm" to="/catalog/new">
              <PlusIcon /> New product
            </LinkButton>
          }
        >
          Add the operating systems, software and Helm charts your platforms and services run.
        </EmptyNothing>
      ) : rows.length === 0 ? (
        <EmptyNoMatches onClear={clear} />
      ) : (
        <CatalogTable rows={rows} sort={view.sort} onSort={(sort) => setView({ sort })} settings={settings} />
      )}
    </div>
  )
}

function CatalogTable({
  rows,
  sort,
  onSort,
  settings,
}: {
  rows: CatalogEntry[]
  sort: string
  onSort: (s: string) => void
  settings: ReturnType<typeof useTableSettings>
}) {
  const { label } = useLabels()
  const navigate = useNavigate()
  const { show } = settings
  return (
    <Table aria-label="Products" density={settings.density}>
      <TableHeader>
        <TableRow>
          <SortableHead column="name" sort={sort} onSort={onSort}>
            Name
          </SortableHead>
          {show('type') && <TableHead>Type</TableHead>}
          {show('lifecycle') && <TableHead>Support dates from</TableHead>}
          {show('release') && <TableHead>New versions from</TableHead>}
          {show('used') && (
            <SortableHead column="used" sort={sort} onSort={onSort} className="text-right">
              Used
            </SortableHead>
          )}
          {show('refresh') && <TableHead>Last refresh</TableHead>}
          <TableHead className="w-10">
            <span className="sr-only">Actions</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((e) => (
          <TableRow key={e.product_id}>
            <TableCell className="font-medium">
              <Link to={catalogEditHref(e.product_id)} className="hover:underline">
                {e.display_name}
              </Link>
              {e.chart_deprecated && <DeprecatedChartTag pageUrl={e.chart_page_url} />}
            </TableCell>
            {show('type') && <TableCell className="text-text-muted">{label('PackageType', e.package_type)}</TableCell>}
            {show('lifecycle') && (
              <TableCell>{e.lifecycle_source ? <Truncate>{e.lifecycle_source}</Truncate> : <Muted>Not tracked</Muted>}</TableCell>
            )}
            {show('release') && (
              <TableCell>
                {e.release_source ? (
                  <Truncate>{e.release_source}</Truncate>
                ) : e.refresh === 'no_sources' ? (
                  <Link to={findSourcesHref(e.product_id)} className="text-primary hover:underline">
                    Find sources
                  </Link>
                ) : (
                  <Muted>Not tracked</Muted>
                )}
              </TableCell>
            )}
            {show('used') && <TableCell className="text-right font-mono text-xs">{e.usage_count}</TableCell>}
            {show('refresh') && (
              <TableCell>
                <StatusBadge
                  tone={REFRESH_TONE[e.refresh]}
                  word={REFRESH_TEXT[e.refresh]}
                  title={e.refresh_message ?? undefined}
                  label={`Last refresh: ${REFRESH_TEXT[e.refresh]}${e.refresh_message ? ` (${e.refresh_message})` : ''}`}
                />
              </TableCell>
            )}
            <TableCell>
              <RowMenu
                label={e.display_name}
                items={[
                  { label: 'Edit', onSelect: () => navigate(catalogEditHref(e.product_id)) },
                  { label: 'Sources', onSelect: () => navigate(catalogEditHref(e.product_id, 'sources')) },
                  ...(e.refresh === 'no_sources'
                    ? [{ label: 'Find sources', onSelect: () => navigate(findSourcesHref(e.product_id)) }]
                    : []),
                  { label: 'View in report', onSelect: () => navigate(productHref(e.product_id)) },
                ]}
              />
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

const Muted = ({ children }: { children: React.ReactNode }) => <span className="text-text-muted">{children}</span>
