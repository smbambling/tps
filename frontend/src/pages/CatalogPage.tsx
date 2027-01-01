import { DatabaseIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { Fragment, useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router'

import { useCatalogSummary, useLabels } from '@/api/queries'
import type { CatalogEntry, ImageSource, PackageType } from '@/api/types'
import { CATALOG_VIEW, filterCatalog, REFRESH_FILTERS, sortCatalog } from '@/components/catalog/catalogRows'
import { RemoveProductsDialog } from '@/components/catalog/RemoveProductsDialog'
import { useRefreshProducts } from '@/components/catalog/useRefreshProducts'
import { CellTip } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { ColumnHeader, DeprecatedChartTag } from '@/components/report/badges'
import { KIND_LABELS } from '@/components/report/listState'
import { TOOLTIPS, type Tip } from '@/components/report/tooltips'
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
import { formatDate, formatDateTime } from '@/lib/format'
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

// D-87: each section's own middle columns, between the shared Name and Used / Last refresh.
type MiddleKey = 'lifecycle' | 'release' | 'chart_source' | 'chart' | 'versions' | 'image_source' | 'repository' | 'builds'
interface Middle {
  key: MiddleKey
  label: string
  /** Grid columns it takes (the middle is four: Comes from, two shared, a count). */
  span: number
  /** Takes the space a hidden neighbour leaves. */
  flex?: boolean
  tip?: Tip
  numeric?: boolean
}
const MIDDLE: Record<PackageType, Middle[]> = {
  software: [
    { key: 'lifecycle', label: 'Support dates from', span: 2, flex: true },
    { key: 'release', label: 'New versions from', span: 2 },
  ],
  'helm-chart': [
    { key: 'chart_source', label: 'Comes from', span: 1, tip: TOOLTIPS.catalogComesFrom },
    { key: 'chart', label: 'Chart', span: 2, flex: true },
    { key: 'versions', label: 'Versions', span: 1, tip: TOOLTIPS.catalogVersions, numeric: true },
  ],
  image: [
    { key: 'image_source', label: 'Comes from', span: 1, tip: TOOLTIPS.catalogComesFrom },
    { key: 'repository', label: 'Repository', span: 2, flex: true },
    { key: 'builds', label: 'Builds', span: 1, tip: TOOLTIPS.catalogBuilds, numeric: true },
  ],
}
const MIDDLE_GRID = 4

const COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Name', hideable: false },
  ...PACKAGE_TYPES.flatMap((t) => MIDDLE[t].map((m) => ({ key: m.key, label: m.label, group: KIND_LABELS[t] }))),
  { key: 'used', label: 'Used', group: 'Every section' },
  { key: 'refresh', label: 'Last refresh', group: 'Every section' },
]

/** The section's shown middle columns with their spans; a flex one takes what hidden ones
 *  leave, so every section's Used and Last refresh line up (layout only). */
function middleOf(kind: PackageType, show: (k: string) => boolean): Middle[] {
  const cols = MIDDLE[kind].filter((m) => show(m.key)).map((m) => ({ ...m }))
  if (!cols.length) return []
  const left = MIDDLE_GRID - cols.reduce((n, m) => n + m.span, 0)
  const grow = cols.find((m) => m.flex) ?? cols[cols.length - 1]
  grow.span += left
  return cols
}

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
    <div className="space-y-4">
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
  const { show } = settings
  // D-87: one table, a section per kind (rows arrive in section order, sorted within each),
  // each with its heading and its own column header row. A shared column grid keeps the
  // checkbox, Name, Used, Last refresh and the menu aligned across sections; the middle
  // shrinks to its minimum, then Used hides, before the table scrolls (DESIGN §4).
  const sections = PACKAGE_TYPES.map((kind) => ({ kind, rows: rows.filter((e) => e.package_type === kind) })).filter(
    (s) => s.rows.length > 0,
  )
  const colSpan = 3 + MIDDLE_GRID + (show('used') ? 1 : 0) + (show('refresh') ? 1 : 0)
  const minWidth =
    FIXED.select +
    FIXED.name +
    FIXED.actions +
    (show('used') ? FIXED.used : 0) +
    (show('refresh') ? FIXED.refresh : 0) +
    FIXED.from +
    FIXED.count +
    2 * FLEX_MIN
  return (
    <Table aria-label="Products" density={settings.density} className="table-fixed" style={{ minWidth }} {...settings.fit(['used'])}>
      <colgroup>
        <col style={{ width: FIXED.select }} />
        <col style={{ width: FIXED.name }} />
        {/* Fit step 2 tightens Comes from and the count so Repository and Chart keep room. */}
        <col className="w-[116px] group-data-[fit-tight]/table:w-[88px]" />
        <col />
        <col />
        <col className="w-[92px] group-data-[fit-tight]/table:w-[72px]" />
        {show('used') && <col style={{ width: FIXED.used }} />}
        {show('refresh') && <col style={{ width: FIXED.refresh }} />}
        <col style={{ width: FIXED.actions }} />
      </colgroup>
      {sections.map((sec, i) => {
        const head = (
          <>
            <tr data-slot="table-section">
              <th
                scope="colgroup"
                colSpan={colSpan}
                className={cn(
                  'h-12 border-b border-border-strong px-3 pb-2 text-left align-bottom text-base font-semibold whitespace-nowrap',
                  i === 0 ? 'pt-3' : 'pt-6',
                )}
              >
                <span className="inline-flex items-baseline gap-2">
                  {KIND_LABELS[sec.kind]}
                  <span className="font-mono text-[13px] font-normal tabular-nums text-text-muted">
                    {sec.rows.length}
                  </span>
                </span>
              </th>
            </tr>
            <SectionColumns
              kind={sec.kind}
              rows={sec.rows}
              first={i === 0}
              sort={sort}
              onSort={onSort}
              show={show}
              picked={picked}
              onPick={onPick}
            />
          </>
        )
        return (
          <Fragment key={sec.kind}>
            {/* The first section's heading and header row are the table's thead (fit to width counts its cells). */}
            {i === 0 && <TableHeader>{head}</TableHeader>}
            <TableBody aria-label={KIND_LABELS[sec.kind]}>
              {i > 0 && head}
              {sec.rows.map((e) => (
                <CatalogRow key={e.product_id} e={e} kind={sec.kind} show={show} picked={picked} onPick={onPick} onRefresh={onRefresh} />
              ))}
            </TableBody>
          </Fragment>
        )
      })}
    </Table>
  )
}

function SectionColumns({
  kind,
  rows,
  first,
  sort,
  onSort,
  show,
  picked,
  onPick,
}: {
  kind: PackageType
  rows: CatalogEntry[]
  first: boolean
  sort: string
  onSort: (s: string) => void
  show: (k: string) => boolean
  picked: Set<string>
  onPick: (s: Set<string>) => void
}) {
  const shown = rows.filter((e) => picked.has(e.product_id)).length
  const ids = rows.map((e) => e.product_id)
  const middle = middleOf(kind, show)
  // Only the first header row sticks; later sections' scroll with their rows.
  const head = cn(!first && 'static rounded-none')
  return (
    <TableRow className="hover:bg-transparent">
      <TableHead className={head}>
        <Checkbox
          aria-label={`Select all shown ${KIND_LABELS[kind]}`}
          checked={shown > 0 && shown === rows.length}
          indeterminate={shown > 0 && shown < rows.length}
          onCheckedChange={(c) => {
            const next = new Set(picked)
            for (const id of ids) {
              if (c === true) next.add(id)
              else next.delete(id)
            }
            onPick(next)
          }}
        />
      </TableHead>
      <SortableHead column="name" sort={sort} onSort={onSort} className={head}>
        Name
      </SortableHead>
      {middle.length ? (
        middle.map((m) => (
          <TableHead key={m.key} colSpan={m.span} className={cn(head, m.numeric && 'text-right')}>
            {m.tip ? <ColumnHeader tip={m.tip}>{m.label}</ColumnHeader> : m.label}
          </TableHead>
        ))
      ) : (
        <TableHead colSpan={MIDDLE_GRID} className={head}>
          <span className="sr-only">No columns shown</span>
        </TableHead>
      )}
      {show('used') && (
        <SortableHead column="used" sort={sort} onSort={onSort} className={cn(head, 'text-right')}>
          Used
        </SortableHead>
      )}
      {show('refresh') && <TableHead className={head}>Last refresh</TableHead>}
      <TableHead className={head}>
        <span className="sr-only">Actions</span>
      </TableHead>
    </TableRow>
  )
}

function CatalogRow({
  e,
  kind,
  show,
  picked,
  onPick,
  onRefresh,
}: {
  e: CatalogEntry
  kind: PackageType
  show: (k: string) => boolean
  picked: Set<string>
  onPick: (s: Set<string>) => void
  onRefresh?: (e: CatalogEntry) => void
}) {
  const navigate = useNavigate()
  const middle = middleOf(kind, show)
  const toggle = (on: boolean) => {
    const next = new Set(picked)
    if (on) next.add(e.product_id)
    else next.delete(e.product_id)
    onPick(next)
  }
  return (
    <TableRow data-state={picked.has(e.product_id) ? 'selected' : undefined}>
      <TableCell>
        <Checkbox aria-label={`Select ${e.display_name}`} checked={picked.has(e.product_id)} onCheckedChange={(c) => toggle(c === true)} />
      </TableCell>
      <TableCell className="font-medium">
        <span className="flex min-w-0 items-center">
          <Link to={catalogEditHref(e.product_id)} className="truncate hover:underline">
            {e.display_name}
          </Link>
          {e.chart_deprecated && <DeprecatedChartTag pageUrl={e.chart_page_url} />}
        </span>
      </TableCell>
      {middle.length ? (
        middle.map((m) => (
          <TableCell key={m.key} colSpan={m.span} className={cn(m.numeric && 'text-right font-mono text-xs tabular-nums')}>
            <MiddleCell e={e} column={m.key} />
          </TableCell>
        ))
      ) : (
        <TableCell colSpan={MIDDLE_GRID} />
      )}
      {show('used') && <TableCell className="text-right font-mono text-xs tabular-nums">{e.usage_count}</TableCell>}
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
            kind === 'image'
              ? { label: 'Builds', onSelect: () => navigate(catalogEditHref(e.product_id, 'builds')) }
              : { label: 'Sources', onSelect: () => navigate(catalogEditHref(e.product_id, 'sources')) },
            ...(kind === 'helm-chart'
              ? [{ label: 'Versions', onSelect: () => navigate(catalogEditHref(e.product_id, 'versions')) }]
              : []),
            ...(e.refresh === 'no_sources'
              ? [{ label: 'Find sources', onSelect: () => navigate(findSourcesHref(e.product_id)) }]
              : []),
            ...(onRefresh ? [{ label: 'Refresh evidence', onSelect: () => onRefresh(e) }] : []),
            { label: 'View in report', onSelect: () => navigate(productHref(e.product_id)) },
          ]}
        />
      </TableCell>
    </TableRow>
  )
}

const SOURCE_TEXT: Record<ImageSource, string> = { external: 'External', custom: 'Custom' }

/** One middle cell, from the backend's values (D-87). */
function MiddleCell({ e, column }: { e: CatalogEntry; column: MiddleKey }) {
  switch (column) {
    case 'lifecycle':
      return e.lifecycle_source ? <Truncate className="max-w-full">{e.lifecycle_source}</Truncate> : <Muted>Not tracked</Muted>
    case 'release':
      return e.release_source ? (
        <Truncate className="max-w-full">{e.release_source}</Truncate>
      ) : e.refresh === 'no_sources' ? (
        <Link to={findSourcesHref(e.product_id)} className="text-primary hover:underline">
          Find sources
        </Link>
      ) : (
        <Muted>Not tracked</Muted>
      )
    case 'chart_source':
      return e.chart_source ? <>{SOURCE_TEXT[e.chart_source]}</> : <Muted>Not recorded</Muted>
    case 'image_source':
      return e.image_source ? <>{SOURCE_TEXT[e.image_source]}</> : <Muted>Not recorded</Muted>
    case 'chart':
      return e.chart_reference ? <Truncate className="max-w-full">{e.chart_reference}</Truncate> : <Muted>Not recorded</Muted>
    case 'repository':
      return e.image_repository ? (
        <Truncate className="max-w-full font-mono text-xs">{e.image_repository}</Truncate>
      ) : (
        <Muted>Not recorded</Muted>
      )
    case 'versions':
      return <>{e.version_count ?? 0}</>
    case 'builds':
      return <>{e.build_count ?? 0}</>
  }
}

/** Last refresh; a failure's message is a focusable tooltip, never a bare title. */
function RefreshBadge({ entry: e }: { entry: CatalogEntry }) {
  if (e.kept_from) {
    // D-92 §2: the failed source kept its older evidence; a fact, in the warning tone. "Kept
    // 2026-12-10" (M81 review): "Kept from …" overflowed the 152 px Last refresh column.
    const word = `Kept ${formatDate(e.kept_from)}`
    const text = `${e.refresh_message ? `${e.refresh_message}. ` : ''}The last refresh failed, so the evidence read ${formatDateTime(e.kept_from)} is kept.`
    return (
      <CellTip inline text={text}>
        <StatusBadge tone="warning" word={word} label={`Last refresh: ${word}. ${text}`} />
      </CellTip>
    )
  }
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

// `from` and `count` as their <col> classes set them before fit step 2.
const FIXED = { select: 40, name: 184, from: 116, count: 92, used: 64, refresh: 152, actions: 48 }
// The two shared middle columns' minimum: Software's source columns then keep 158 and 134 px,
// and the table fits 1024 px with Used hidden (DESIGN §4).
const FLEX_MIN = 42

const Muted = ({ children }: { children: React.ReactNode }) => <span className="text-text-muted">{children}</span>
