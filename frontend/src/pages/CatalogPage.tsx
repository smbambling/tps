import { DatabaseIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router'

import { useCatalogSummary, useLabels } from '@/api/queries'
import type { CatalogEntry } from '@/api/types'
import { CATALOG_VIEW, filterCatalog, REFRESH_FILTERS, sortCatalog } from '@/components/catalog/catalogRows'
import { RemoveProductsDialog } from '@/components/catalog/RemoveProductsDialog'
import { useRefreshProducts } from '@/components/catalog/useRefreshProducts'
import { CellTip } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { DeprecatedChartTag } from '@/components/report/badges'
import { StatusBadge } from '@/components/report/Status'
import { REFRESH_TONE } from '@/components/report/statusTone'
import {
  ActiveFilters,
  BulkBar,
  FilterChip,
  RowMenu,
  SortableHead,
  TableSettings,
  Truncate,
  type ActiveFilter,
  type ColumnDef,
} from '@/components/table/toolkit'
import { useTableSettings } from '@/components/table/tableState'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { Checkbox } from '@/components/ui/checkbox'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { catalogEditHref, findSourcesHref, productHref } from '@/lib/routes'
import { PACKAGE_TYPES } from '@/lib/kinds'

// Presentation only: the backend decides the outcome (domain/catalog.py).
const REFRESH_TEXT = {
  ok: 'OK',
  failed: 'Failed',
  advisory: 'Suggestion',
  not_refreshed: 'Not refreshed yet',
  no_sources: 'No sources',
  from_contents: 'From its contents',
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
  // Bulk removal: the selection keeps only products still listed, and the bar counts the
  // ones the filters show (DESIGN §4 bulk selection).
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [removing, setRemoving] = useState(false)
  const selected = rows.filter((e) => picked.has(e.product_id))
  const refresh = useRefreshProducts()

  const typeCounts = filterCatalog(all, view, 'type')
  const refreshCounts = filterCatalog(all, view, 'refresh')
  const filters: ActiveFilter[] = []
  if (view.q) filters.push({ key: 'q', label: `Search: ${view.q}`, onRemove: () => setView({ q: '' }) })
  if (view.type)
    filters.push({ key: 'type', label: view.type === 'os' ? 'Operating system' : `Type: ${label('PackageType', view.type)}`, onRemove: () => setView({ type: '' }) })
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
        {PACKAGE_TYPES.map((t) => (
          <FilterChip
            key={t}
            active={view.type === t}
            count={summary.data ? typeCounts.filter((e) => e.package_type === t).length : undefined}
            onClick={() => setView({ type: view.type === t ? '' : t })}
          >
            {label('PackageType', t)}
          </FilterChip>
        ))}
        {/* D-67: a software flag, filtered with the types (one at a time). */}
        <FilterChip
          active={view.type === 'os'}
          count={summary.data ? typeCounts.filter((e) => e.operating_system).length : undefined}
          onClick={() => setView({ type: view.type === 'os' ? '' : 'os' })}
        >
          Operating system
        </FilterChip>
        <span aria-hidden className="h-5 w-px bg-border-strong" />
        {REFRESH_FILTERS.map((f) => (
          <FilterChip
            key={f.value}
            active={view.refresh === f.value}
            count={summary.data ? refreshCounts.filter((e) => f.match.includes(e.refresh)).length : undefined}
            onClick={() => setView({ refresh: view.refresh === f.value ? '' : f.value })}
          >
            {f.label}
          </FilterChip>
        ))}
        <span className="ml-auto flex items-center gap-2">
          {/* No counts until the list has loaded: a failed load is not "0 of 0". */}
          {summary.data && (
            <span className="font-mono text-xs text-text-muted">
              {rows.length} of {all.length}
            </span>
          )}
          <TableSettings columns={COLUMNS} settings={settings} />
        </span>
      </Toolbar>
      <ActiveFilters filters={filters} onClearAll={clear} />
      <BulkBar
        selected={selected.length}
        matching={rows.length}
        onSelectAll={() => setPicked(new Set(rows.map((e) => e.product_id)))}
        onClear={() => setPicked(new Set())}
      >
        {/* M71: only the selected products' sources; the rest keep their evidence. */}
        <Button size="sm" variant="outline" disabled={refresh.pending} onClick={() => refresh.run(selected)}>
          <DatabaseIcon className={cn(refresh.pending && 'animate-pulse')} />
          {refresh.pending ? 'Refreshing' : 'Refresh evidence'}
        </Button>
        <Button size="sm" variant="outline" className="text-error" onClick={() => setRemoving(true)}>
          <Trash2Icon /> Remove…
        </Button>
      </BulkBar>
      <RemoveProductsDialog
        open={removing}
        onOpenChange={setRemoving}
        entries={selected}
        onRemoved={(ids) => setPicked((p) => new Set([...p].filter((id) => !ids.includes(id))))}
      />

      {!summary.data ? (
        summary.error ? (
          <LoadFailed what="the catalog" error={summary.error} onRetry={() => void summary.refetch()} />
        ) : (
          <SkeletonTable columns={7} />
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
        <CatalogTable
          rows={rows}
          sort={view.sort}
          onSort={(sort) => setView({ sort })}
          settings={settings}
          picked={picked}
          onPick={setPicked}
          onRefresh={refresh.pending ? undefined : (e) => refresh.run([e])}
        />
      )}
    </div>
  )
}

function CatalogTable({
  rows,
  sort,
  onSort,
  settings,
  picked,
  onPick,
  onRefresh,
}: {
  rows: CatalogEntry[]
  sort: string
  onSort: (s: string) => void
  settings: ReturnType<typeof useTableSettings>
  picked: Set<string>
  onPick: (s: Set<string>) => void
  /** M71: refresh this product's evidence; absent while a refresh runs. */
  onRefresh?: (e: CatalogEntry) => void
}) {
  const { label } = useLabels()
  const navigate = useNavigate()
  const { show } = settings
  // Fixed columns; the two source columns share the rest and truncate, down to a minimum
  // that lets the table hide Type, then Used, before it scrolls (DESIGN §4 fit to width).
  const shown = rows.filter((e) => picked.has(e.product_id)).length
  const toggle = (id: string, on: boolean) => {
    const next = new Set(picked)
    if (on) next.add(id)
    else next.delete(id)
    onPick(next)
  }
  const minWidth =
    FIXED.select +
    FIXED.name +
    FIXED.actions +
    (show('type') ? FIXED.type : 0) +
    (show('used') ? FIXED.used : 0) +
    (show('refresh') ? FIXED.refresh : 0) +
    SOURCE_MIN * ((show('lifecycle') ? 1 : 0) + (show('release') ? 1 : 0))
  return (
    <Table
      aria-label="Products"
      density={settings.density}
      className="table-fixed"
      style={{ minWidth }}
      {...settings.fit(['type', 'used'])}
    >
      <TableHeader>
        <TableRow>
          <TableHead style={{ width: FIXED.select }}>
            <Checkbox
              aria-label="Select all shown products"
              checked={shown > 0 && shown === rows.length}
              indeterminate={shown > 0 && shown < rows.length}
              onCheckedChange={(c) => onPick(c === true ? new Set(rows.map((e) => e.product_id)) : new Set())}
            />
          </TableHead>
          <SortableHead column="name" sort={sort} onSort={onSort} style={{ width: FIXED.name }}>
            Name
          </SortableHead>
          {show('type') && <TableHead style={{ width: FIXED.type }}>Type</TableHead>}
          {show('lifecycle') && <TableHead>Support dates from</TableHead>}
          {show('release') && <TableHead>New versions from</TableHead>}
          {show('used') && (
            <SortableHead column="used" sort={sort} onSort={onSort} className="text-right" style={{ width: FIXED.used }}>
              Used
            </SortableHead>
          )}
          {show('refresh') && <TableHead style={{ width: FIXED.refresh }}>Last refresh</TableHead>}
          <TableHead style={{ width: FIXED.actions }}>
            <span className="sr-only">Actions</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((e) => (
          <TableRow key={e.product_id} data-state={picked.has(e.product_id) ? 'selected' : undefined}>
            <TableCell>
              <Checkbox
                aria-label={`Select ${e.display_name}`}
                checked={picked.has(e.product_id)}
                onCheckedChange={(c) => toggle(e.product_id, c === true)}
              />
            </TableCell>
            <TableCell className="font-medium">
              <span className="flex min-w-0 items-center">
                <Link to={catalogEditHref(e.product_id)} className="truncate hover:underline">
                  {e.display_name}
                </Link>
                {e.chart_deprecated && <DeprecatedChartTag pageUrl={e.chart_page_url} />}
              </span>
            </TableCell>
            {show('type') && <TableCell className="text-text-muted">{label('PackageType', e.package_type)}</TableCell>}
            {show('lifecycle') && (
              <TableCell>
                {e.lifecycle_source ? (
                  <Truncate className="max-w-full">{e.lifecycle_source}</Truncate>
                ) : (
                  <Muted>{e.refresh === 'from_contents' ? 'Its contents' : 'Not tracked'}</Muted>
                )}
              </TableCell>
            )}
            {show('release') && (
              <TableCell>
                {e.release_source ? (
                  <Truncate className="max-w-full">{e.release_source}</Truncate>
                ) : e.refresh === 'no_sources' ? (
                  <Link to={findSourcesHref(e.product_id)} className="text-primary hover:underline">
                    Find sources
                  </Link>
                ) : (
                  <Muted>{e.refresh === 'from_contents' ? 'Its contents' : 'Not tracked'}</Muted>
                )}
              </TableCell>
            )}
            {show('used') && <TableCell className="text-right font-mono text-xs">{e.usage_count}</TableCell>}
            {show('refresh') && (
              <TableCell>
<RefreshBadge entry={e} />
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
                  ...(onRefresh ? [{ label: 'Refresh evidence', onSelect: () => onRefresh(e) }] : []),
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

/** Last refresh; a failure's message is a focusable tooltip, never a bare title. */
function RefreshBadge({ entry: e }: { entry: CatalogEntry }) {
  const word = REFRESH_TEXT[e.refresh]
  const badge = (
    <StatusBadge
      tone={REFRESH_TONE[e.refresh]}
      word={word}
      label={`Last refresh: ${word}${e.refresh_message ? ` (${e.refresh_message})` : ''}`}
    />
  )
  if (!e.refresh_message) return badge
  return (
    <CellTip inline text={e.refresh_message}>
      {badge}
    </CellTip>
  )
}

const FIXED = { select: 40, name: 184, type: 104, used: 64, refresh: 152, actions: 48 }
const SOURCE_MIN = 136

const Muted = ({ children }: { children: React.ReactNode }) => <span className="text-text-muted">{children}</span>
