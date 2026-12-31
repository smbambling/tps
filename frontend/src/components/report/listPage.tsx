import { ChevronsDownUpIcon, ChevronsUpDownIcon } from 'lucide-react'
import { useCallback, useEffect, useState, type ReactNode } from 'react'

import { useLabels } from '@/api/queries'
import type { CustomerFacing, EvaluatedInstallation, PackageType, PlatformCategory, SnapshotMeta, SoftwareFilter, SummaryCard } from '@/api/types'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, SkeletonCards } from '@/components/page/States'
import { ColumnHeader, VersionCell } from '@/components/report/badges'
import { SummaryCards } from '@/components/report/SummaryCards'
import { TOOLTIPS } from '@/components/report/tooltips'
import {
  ActiveFilters,
  AddFilter,
  FilterChip,
  SortableHead,
  TableSettings,
  type ActiveFilter,
  type ColumnDef,
} from '@/components/table/toolkit'
import type { useTableSettings } from '@/components/table/tableState'
import { Button } from '@/components/ui/button'
import { TableHead } from '@/components/ui/table'
import {
  CATEGORIES,
  CUSTOMER_FACING,
  CRITICALITIES,
  KIND_LABELS,
  KINDS,
  LIST_CLEARED,
  STATUSES,
  UPDATE_LINE_LABELS,
  UPDATE_LINES,
  type ListSort,
  type ListState,
} from '@/components/report/listState'

// The Platforms, Services and Software pages (D-47): the pieces their tables share.

/** The page's frame: its title and, below, its cards, toolbar and table. */
export function ListPageFrame({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="space-y-4">
      <PageHeader title={title} />
      {children}
    </div>
  )
}

/** Search box that waits for a pause in typing before it commits (the backend searches
 *  every page). Follows outside changes such as Clear all. */
export function DebouncedSearch({
  value,
  onCommit,
  label,
  placeholder,
}: {
  value: string
  onCommit: (q: string) => void
  label: string
  placeholder: string
}) {
  const [text, setText] = useState(value)
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    setSeen(value)
    setText(value)
  }
  useEffect(() => {
    if (text === value) return
    const timer = setTimeout(() => onCommit(text), 300)
    return () => clearTimeout(timer)
  }, [text, value, onCommit])
  return <SearchInput label={label} placeholder={placeholder} value={text} onChange={setText} className="w-72" />
}

function ListSearch({ t, label, placeholder }: { t: ListState; label: string; placeholder: string }) {
  const { update } = t
  const commit = useCallback((q: string) => update({ q, page: '1' }), [update])
  return <DebouncedSearch value={t.state.q} onCommit={commit} label={label} placeholder={placeholder} />
}

/** Expand all / Collapse all for the rows on this page; each row's own chevron
 *  still opens just that row. */
function ExpandAll({ t, keys }: { t: ListState; keys: string[] }) {
  const allOpen = keys.length > 0 && keys.every((k) => t.open.has(k))
  const onClick = () => {
    const next = new Set(t.open)
    for (const k of keys) {
      if (allOpen) next.delete(k)
      else next.add(k)
    }
    t.update({ open: [...next].join(',') })
  }
  return (
    <Button size="sm" variant="outline" disabled={keys.length === 0} onClick={onClick}>
      {allOpen ? <ChevronsDownUpIcon /> : <ChevronsUpDownIcon />}
      {allOpen ? 'Collapse all' : 'Expand all'}
    </Button>
  )
}

/** Cards, then search, "+ Filter" (Team, Status, Criticality, Category, Kind, Updates, Upgrades due), active filters with Clear all,
 *  Expand all and table settings. */
export function ListToolbar({
  t,
  meta,
  summary,
  of,
  columns,
  settings,
  search,
  expandKeys,
  software,
  kindCounts,
  categoryCounts,
  customerFacingCounts,
}: {
  t: ListState
  meta: SnapshotMeta | undefined
  summary: SummaryCard[] | undefined
  /** The view's Software filter as the backend named it (Platforms and Services, D-53). */
  software?: SoftwareFilter | null
  of: string
  columns: ColumnDef[]
  settings: ReturnType<typeof useTableSettings>
  search: { label: string; placeholder: string }
  expandKeys: string[]
  /** Software (D-81): each Kind chip's count from the backend; undefined until it answers. */
  kindCounts?: Partial<Record<PackageType, number>>
  /** Platforms: each used category's count from the backend; undefined until it answers. */
  categoryCounts?: Partial<Record<PlatformCategory, number>>
  /** Services: each Customer-facing value's count from the backend; undefined until it answers. */
  customerFacingCounts?: Partial<Record<CustomerFacing, number>>
}) {
  const { label } = useLabels()
  const teams = meta?.teams ?? []
  const filters: ActiveFilter[] = []
  if (t.state.q.trim())
    filters.push({ key: 'q', label: `Search: ${t.state.q.trim()}`, onRemove: () => t.update({ q: '', page: '1' }) })
  if (t.state.team_id)
    filters.push({
      key: 'team',
      label: `Team: ${teams.find((x) => x.team_id === t.state.team_id)?.display_name ?? t.state.team_id}`,
      onRemove: () => t.update({ team_id: '', page: '1' }),
    })
  if (t.status)
    filters.push({
      key: 'status',
      label: `Status: ${label('SummaryStatus', t.status)}`,
      onRemove: () => t.update({ status: '', page: '1' }),
    })
  if (t.criticality)
    filters.push({
      key: 'criticality',
      label: `Criticality: ${label('BusinessCriticality', t.criticality)}`,
      onRemove: () => t.update({ criticality: '', page: '1' }),
    })
  if (t.software) {
    // The backend names the product (D-53); until it answers, the ID stands in.
    const name = software?.product_id === t.software ? software.product_display_name : t.software
    const version = t.params.version
    filters.push({
      key: 'software',
      label: `Software: ${name}${version ? ` ${version}` : ''}`,
      onRemove: () => t.update({ software: '', version: '', page: '1' }),
    })
  }
  if (t.category)
    filters.push({
      key: 'category',
      label: `Category: ${label('PlatformCategory', t.category)}`,
      onRemove: () => t.update({ category: '', page: '1' }),
    })
  if (t.kind)
    filters.push({
      key: 'kind',
      label: `Kind: ${KIND_LABELS[t.kind]}`,
      onRemove: () => t.update({ kind: '', page: '1' }),
    })
  if (t.customerFacing)
    filters.push({
      key: 'customer_facing',
      label: `Customer-facing: ${label('CustomerFacing', t.customerFacing)}`,
      onRemove: () => t.update({ customer_facing: '', page: '1' }),
    })
  if (t.updates)
    filters.push({
      key: 'updates',
      label: `Updates: ${UPDATE_LINE_LABELS[t.updates]}`,
      onRemove: () => t.update({ updates: '', page: '1' }),
    })
  if (t.upgrades)
    filters.push({ key: 'upgrades', label: 'Upgrades due', onRemove: () => t.update({ upgrades: '', page: '1' }) })
  return (
    <>
      {summary ? (
        <SummaryCards
          cards={summary}
          of={of}
          active={t.status ?? null}
          onSelect={(s) => t.update({ status: s ?? '', page: '1' })}
          activeLine={t.updates ?? null}
          onSelectLine={(line) => t.update({ updates: line ?? '', page: '1' })}
        />
      ) : (
        <SkeletonCards />
      )}
      <Toolbar>
        <ListSearch t={t} {...search} />
        {t.page === 'software' && (
          <>
            {/* D-81: Kind as quick chips, one at a time, as on the Catalog. */}
            {KINDS.map((k) => (
              <FilterChip
                key={k}
                active={t.kind === k}
                count={kindCounts ? (kindCounts[k] ?? 0) : undefined}
                onClick={() => t.update({ kind: t.kind === k ? '' : k, page: '1' })}
              >
                {KIND_LABELS[k]}
              </FilterChip>
            ))}
            <span aria-hidden className="h-5 w-px bg-border-strong" />
          </>
        )}
        {t.page === 'platforms' && categoryCounts && (
          <>
            {/* Category as quick chips, only the categories in use (and the picked one). */}
            {CATEGORIES.filter((c) => categoryCounts[c] || t.category === c).map((c) => (
              <FilterChip
                key={c}
                active={t.category === c}
                count={categoryCounts[c] ?? 0}
                onClick={() => t.update({ category: t.category === c ? '' : c, page: '1' })}
              >
                {label('PlatformCategory', c)}
              </FilterChip>
            ))}
            <span aria-hidden className="h-5 w-px bg-border-strong" />
          </>
        )}
        {t.page === 'services' && customerFacingCounts && (
          <>
            {/* Customer-facing as quick chips under one label, the values in use (and the picked one). */}
            <span role="group" aria-label="Customer-facing" className="flex items-center gap-2">
              <span aria-hidden className="text-xs text-text-muted">
                Customer-facing
              </span>
              {CUSTOMER_FACING.filter((c) => customerFacingCounts[c] || t.customerFacing === c).map((c) => (
                <FilterChip
                  key={c}
                  active={t.customerFacing === c}
                  count={customerFacingCounts[c] ?? 0}
                  onClick={() => t.update({ customer_facing: t.customerFacing === c ? '' : c, page: '1' })}
                >
                  {label('CustomerFacing', c)}
                </FilterChip>
              ))}
            </span>
            <span aria-hidden className="h-5 w-px bg-border-strong" />
          </>
        )}
        <AddFilter
          groups={[
            {
              key: 'team',
              label: 'Team',
              value: t.state.team_id,
              onChange: (v) => t.update({ team_id: v, page: '1' }),
              options: [{ value: '', label: 'All teams' }, ...teams.map((x) => ({ value: x.team_id, label: x.display_name }))],
            },
            {
              key: 'status',
              label: 'Status',
              value: t.state.status,
              onChange: (v) => t.update({ status: v, page: '1' }),
              options: [{ value: '', label: 'Any status' }, ...STATUSES.map((s) => ({ value: s, label: label('SummaryStatus', s) }))],
            },
            ...(t.page === 'software'
              ? []
              : [
                  {
                    key: 'criticality',
                    label: 'Criticality',
                    value: t.state.criticality,
                    onChange: (v: string) => t.update({ criticality: v, page: '1' }),
                    options: [
                      { value: '', label: 'Any criticality' },
                      ...CRITICALITIES.map((c) => ({ value: c, label: label('BusinessCriticality', c) })),
                    ],
                  },
                ]),
            {
              key: 'updates',
              label: 'Updates',
              value: t.state.updates,
              onChange: (v: string) => t.update({ updates: v, page: '1' }),
              options: [
                { value: '', label: 'Any' },
                ...UPDATE_LINES.map((l) => ({ value: l, label: UPDATE_LINE_LABELS[l] })),
              ],
            },
            {
              key: 'upgrades',
              label: 'Upgrades due',
              value: t.state.upgrades === '1' ? '1' : '',
              onChange: (v: string) => t.update({ upgrades: v, page: '1' }),
              options: [
                { value: '', label: 'Any' },
                { value: '1', label: t.page === 'software' ? 'Versions that need upgrade work' : 'Records with upgrade work' },
              ],
            },
          ]}
        />
        <ActiveFilters filters={filters} onClearAll={() => t.update(LIST_CLEARED)} />
        <span className="ml-auto flex items-center gap-2">
          <ExpandAll t={t} keys={expandKeys} />
          <TableSettings columns={columns} settings={settings} />
        </span>
      </Toolbar>
    </>
  )
}

/** Nothing yet vs no matches (DESIGN.md §7). */
export function ListEmpty({ t, nothing }: { t: ListState; nothing: ReactNode }) {
  if (t.state.q.trim() || t.state.team_id || t.status || t.criticality || t.software || t.upgrades || t.updates || t.kind || t.category || t.customerFacing) return <EmptyNoMatches onClear={() => t.update(LIST_CLEARED)} />
  return <>{nothing}</>
}


export function NameHead({ label, s, className }: { label: string; s: ListSort; className?: string }) {
  return s.enabled ? (
    <SortableHead column="name" sort={s.sort} onSort={s.onSort} className={className}>
      {label}
    </SortableHead>
  ) : (
    <TableHead className={className}>{label}</TableHead>
  )
}

export function TeamHead({ s }: { s: ListSort }) {
  const content = <ColumnHeader tip={TOOLTIPS.team}>Team</ColumnHeader>
  return s.enabled ? (
    <SortableHead column="team" sort={s.sort} onSort={s.onSort}>
      {content}
    </SortableHead>
  ) : (
    <TableHead>{content}</TableHead>
  )
}

export function StatusHeads({ show, software = false }: { show: (c: string) => boolean; software?: boolean }) {
  return (
    <>
      {show('version') && (
        <TableHead>
          <ColumnHeader tip={TOOLTIPS.version}>Version</ColumnHeader>
        </TableHead>
      )}
      {show('lifecycle') && (
        <TableHead>
          <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
        </TableHead>
      )}
      <TableHead>
        <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
      </TableHead>
      {software && show('software') && (
        <TableHead>
          <ColumnHeader tip={TOOLTIPS.software}>Software</ColumnHeader>
        </TableHead>
      )}
      <TableHead className="w-10">
        <span className="sr-only">Actions</span>
      </TableHead>
    </>
  )
}

/** Integrated suites show their software inline instead of expanding into duplicate rows. */
export function InlineVersions({ installations }: { installations: EvaluatedInstallation[] }) {
  const items = installations.filter((i) => i.kind === 'software')
  // D-39: a suite with a single product shows its version alone; the row already names it.
  const named = items.length > 1
  return (
    <span className="inline-flex flex-wrap gap-x-3">
      {items.map((i) => (
        <span key={i.installation_id} className="inline-flex items-center gap-1 text-xs">
          {named && <span className="text-text-muted">{i.product_display_name}</span>}
          <VersionCell inst={i} />
        </span>
      ))}
    </span>
  )
}

