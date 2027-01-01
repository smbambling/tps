import { ArrowDownIcon, ArrowUpIcon, ChevronsUpDownIcon, EllipsisIcon, PlusIcon, Settings2Icon, XIcon } from 'lucide-react'
import type { CSSProperties, ReactNode } from 'react'

import { LinkButton } from '@/components/page/LinkButton'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { TableHead, type TableDensity } from '@/components/ui/table'

import { nextSort, type SortState, type useTableSettings } from './tableState'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { CellTip } from '@/components/page/CellTip'
import { cn } from '@/lib/utils'

/*
 * Table toolkit (DESIGN.md §4): filter chips with active filters and Clear all, column
 * visibility and density, sortable headers, bulk selection, row actions, truncation.
 * Presentation only: sorting here is plain column sorting (frontend/CLAUDE.md).
 */

// --- Filters ---

/** A toggle chip (6 px radius) with an optional count. */
export function FilterChip({
  active,
  onClick,
  count,
  children,
}: {
  active: boolean
  onClick: () => void
  count?: number
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        'inline-flex h-7 items-center gap-1.5 rounded-sm border px-2 text-[13px] transition-colors',
        active
          ? 'border-primary bg-primary-subtle text-primary'
          : 'border-border-strong bg-surface text-text hover:bg-surface-muted',
      )}
    >
      {children}
      {count !== undefined && <span className="font-mono text-xs text-text-muted">{count}</span>}
    </button>
  )
}

export interface FilterOption {
  value: string
  label: string
}

/** "+ Filter": pick a value for a filter that has no chips of its own (e.g. Team). */
export function AddFilter({
  groups,
}: {
  groups: { key: string; label: string; options: FilterOption[]; value: string; onChange: (v: string) => void }[]
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger render={<Button size="sm" variant="outline" />}>
        <PlusIcon /> Filter
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-56">
        {groups.map((g, i) => (
          <DropdownMenuGroup key={g.key}>
            {i > 0 && <DropdownMenuSeparator />}
            <DropdownMenuLabel>{g.label}</DropdownMenuLabel>
            <DropdownMenuRadioGroup value={g.value} onValueChange={(v) => g.onChange(String(v))}>
              {g.options.map((o) => (
                <DropdownMenuRadioItem key={o.value} value={o.value}>
                  {o.label}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuGroup>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

export interface ActiveFilter {
  key: string
  label: string
  onRemove: () => void
}

/** Active filters as removable chips, then Clear all. Renders nothing when none apply. */
export function ActiveFilters({
  filters,
  onClearAll,
  label = 'Active filters',
}: {
  filters: ActiveFilter[]
  onClearAll: () => void
  /** Accessible name; a page with a second, section-scoped set names it (Priorities, D-61). */
  label?: string
}) {
  if (filters.length === 0) return null
  return (
    <div className="flex flex-wrap items-center gap-2" aria-label={label}>
      {filters.map((f) => (
        <span
          key={f.key}
          className="inline-flex h-7 items-center gap-1 rounded-sm border border-primary bg-primary-subtle pr-1 pl-2 text-[13px] text-primary"
        >
          {f.label}
          <button
            type="button"
            className="inline-flex size-5 items-center justify-center rounded-sm hover:bg-surface"
            aria-label={`Remove filter ${f.label}`}
            onClick={f.onRemove}
          >
            <XIcon className="size-3.5" />
          </button>
        </span>
      ))}
      <Button size="sm" variant="ghost" onClick={onClearAll}>
        Clear all
      </Button>
    </div>
  )
}

// --- Sorting ---

export function SortableHead({
  column,
  sort,
  onSort,
  children,
  className,
  style,
}: {
  column: string
  sort: SortState
  onSort: (next: SortState) => void
  children: ReactNode
  className?: string
  style?: CSSProperties
}) {
  const dir = sort === column ? 'ascending' : sort === `-${column}` ? 'descending' : 'none'
  const Icon = dir === 'ascending' ? ArrowUpIcon : dir === 'descending' ? ArrowDownIcon : ChevronsUpDownIcon
  return (
    <TableHead aria-sort={dir} className={className} style={style}>
      <button
        type="button"
        className="inline-flex items-center gap-1 hover:text-text"
        onClick={() => onSort(nextSort(sort, column))}
      >
        {children}
        <Icon aria-hidden className={cn('size-3', dir === 'none' && 'opacity-50')} />
      </button>
    </TableHead>
  )
}

// --- Column visibility and density ---

export interface ColumnDef {
  key: string
  label: string
  /** Name-like columns stay visible. */
  hideable?: boolean
  /** D-87: the section a column belongs to; the menu lists each group under its name. */
  group?: string
}

/** Columns by group, in first-seen order (ungrouped ones form one unnamed group). */
function columnGroups(columns: ColumnDef[]): [string | undefined, ColumnDef[]][] {
  const out: [string | undefined, ColumnDef[]][] = []
  for (const c of columns) {
    const last = out.at(-1)
    if (last && last[0] === c.group) last[1].push(c)
    else out.push([c.group, [c]])
  }
  return out
}

export function TableSettings({
  columns,
  settings,
}: {
  columns: ColumnDef[]
  settings: ReturnType<typeof useTableSettings>
}) {
  const fitted = columns.filter((c) => settings.autoHidden.has(c.key)).map((c) => c.label)
  const settingsLabel = fitted.length ? `Table settings (${fitted.join(', ')} hidden to fit)` : 'Table settings'
  return (
    <DropdownMenu>
      <Tooltip>
        <TooltipTrigger
          render={
            <DropdownMenuTrigger render={<Button size="icon-sm" variant="outline" aria-label={settingsLabel} />} />
          }
        >
          <Settings2Icon />

        </TooltipTrigger>
        <TooltipContent>{settingsLabel}</TooltipContent>
      </Tooltip>
      <DropdownMenuContent align="end" className="w-52">
        {columnGroups(columns.filter((c) => c.hideable !== false)).map(([group, cols], i) => (
          <DropdownMenuGroup key={group ?? ''}>
            {i > 0 && <DropdownMenuSeparator />}
            <DropdownMenuLabel>{group ?? 'Columns'}</DropdownMenuLabel>
            {cols.map((c) => (
              <DropdownMenuCheckboxItem key={c.key} checked={settings.show(c.key)} onCheckedChange={() => settings.toggle(c.key)}>
                {c.label}
                {settings.autoHidden.has(c.key) && (
                  <span className="ml-auto text-xs text-text-muted">Hidden to fit</span>
                )}
              </DropdownMenuCheckboxItem>
            ))}
          </DropdownMenuGroup>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuLabel>Density</DropdownMenuLabel>
          <DropdownMenuRadioGroup value={settings.density} onValueChange={(v) => settings.setDensity(v as TableDensity)}>
            <DropdownMenuRadioItem value="compact">Compact</DropdownMenuRadioItem>
            <DropdownMenuRadioItem value="comfortable">Comfortable</DropdownMenuRadioItem>
          </DropdownMenuRadioGroup>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

// --- Bulk selection ---

/**
 * Selection bar: "N selected", "Select all M matching", Clear, then the actions that
 * apply to the selection. Hidden while nothing is selected.
 */
export function BulkBar({
  selected,
  matching,
  onSelectAll,
  onClear,
  children,
}: {
  selected: number
  matching: number
  onSelectAll: () => void
  onClear: () => void
  children?: ReactNode
}) {
  if (selected === 0) return null
  return (
    <div role="status" className="flex min-h-9 flex-wrap items-center gap-x-3 gap-y-1 rounded-lg bg-primary-subtle px-3 py-1 text-[13px]">
      <span className="font-medium">
        <span className="font-mono">{selected}</span> selected
      </span>
      {selected < matching && (
        <Button size="sm" variant="link" className="h-auto px-0" onClick={onSelectAll}>
          Select all {matching} matching
        </Button>
      )}
      <Button size="sm" variant="link" className="h-auto px-0" onClick={onClear}>
        Clear selection
      </Button>
      <span className="ml-auto flex items-center gap-2">{children}</span>
    </div>
  )
}

// --- Row actions ---

export function IconAction({
  label,
  onClick,
  to,
  children,
}: {
  label: string
  onClick?: () => void
  to?: string
  children: ReactNode
}) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          to ? (
            <LinkButton to={to} size="icon-sm" variant="ghost" aria-label={label} />
          ) : (
            <Button size="icon-sm" variant="ghost" aria-label={label} onClick={onClick} />
          )
        }
      >
        {children}
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

export interface RowMenuItem {
  label: string
  onSelect: () => void
  destructive?: boolean
}

/** A row's ⋯ menu. */
export function RowMenu({ label, items }: { label: string; items: RowMenuItem[] }) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger render={<Button size="icon-sm" variant="ghost" aria-label={`Actions for ${label}`} />}>
        <EllipsisIcon />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-auto min-w-44 max-w-80">
        {items.map((i) => (
          <DropdownMenuItem key={i.label} onClick={i.onSelect} className={cn(i.destructive && 'text-error')}>
            {i.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/** One line, truncated, the full text in a tooltip. */
/** One-line text cut to fit; the full text is a focusable tooltip (DESIGN §4, never a bare `title`). */
export function Truncate({ children, className }: { children: string; className?: string }) {
  return (
    <CellTip text={children} className={cn('max-w-[28ch]', className)}>
      {children}
    </CellTip>
  )
}
