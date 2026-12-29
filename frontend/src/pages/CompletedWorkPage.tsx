import { Fragment, useEffect, useState } from 'react'
import { Link } from 'react-router'

import { useCompletedWork, useLabels } from '@/api/queries'
import type { CompletedWorkRow, CompletedWorkSort, FocusKind, WorkFilter } from '@/api/types'
import { LinkButton } from '@/components/page/LinkButton'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { ColumnHeader } from '@/components/report/badges'
import { ExpandButton } from '@/components/report/controls'
import { CompletedWorkPanel } from '@/components/report/home'
import { KindSwitch } from '@/components/report/KindSwitch'
import { TOOLTIPS } from '@/components/report/tooltips'
import { WorkMixBar } from '@/components/report/WorkMixBar'
import { useTableSettings } from '@/components/table/tableState'
import {
  ActiveFilters,
  AddFilter,
  FilterChip,
  TableSettings,
  Truncate,
  type ActiveFilter,
  type ColumnDef,
} from '@/components/table/toolkit'
import { Button } from '@/components/ui/button'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useExpandedRows, usePreservedScroll, usePreservedViewState } from '@/hooks/usePreservedViewState'
import { FOCUS_KINDS, KIND_CHOICES } from '@/lib/kinds'
import { platformHref, serviceHref } from '@/lib/routes'

const SORTS: { value: CompletedWorkSort; label: string }[] = [
  { value: 'most_tickets', label: 'Most tickets' },
  { value: 'fewest_tickets', label: 'Fewest tickets' },
  { value: 'name', label: 'Name A–Z' },
]

const WORK_CHIPS: WorkFilter[] = ['feature', 'maintenance', 'unplanned', 'maintenance_unplanned']

const COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Record', hideable: false },
  { key: 'tickets', label: 'Tickets', hideable: false },
  { key: 'mix', label: 'Work mix' },
  { key: 'participants', label: 'Participants' },
  { key: 'drivers', label: 'Drivers' },
]

const DRIVERS_SHOWN = 2

const DEFAULTS = { q: '', sort: 'most_tickets', work_type: 'all', team_id: '', kind: '', open: '', empty: '' }

export function CompletedWorkPage() {
  const [state, update] = usePreservedViewState('work', DEFAULTS)
  const [open, toggle] = useExpandedRows(state, update)
  const { label } = useLabels()
  const settings = useTableSettings('work')
  const { show } = settings
  const [search, setSearch] = useState(state.q)
  const kind: FocusKind = FOCUS_KINDS.includes(state.kind as FocusKind) ? (state.kind as FocusKind) : 'all'

  useEffect(() => {
    if (search === state.q) return
    const t = setTimeout(() => update({ q: search }), 250)
    return () => clearTimeout(t)
  }, [search, state.q, update])

  const q = useCompletedWork({
    q: state.q || undefined,
    sort: state.sort as CompletedWorkSort,
    work_type: state.work_type as WorkFilter,
    team_id: state.team_id || undefined,
    kind: kind === 'all' ? undefined : kind,
  })
  usePreservedScroll('work', q.isSuccess)
  const data = q.data
  const teams = data?.meta.teams ?? []
  const showEmpty = state.empty === '1'
  const all = data?.rows ?? []
  const emptyCount = all.filter((r) => r.ticket_count === 0).length
  const rows = showEmpty ? all : all.filter((r) => r.ticket_count > 0)

  const clear = () => {
    setSearch('')
    update({ q: '', work_type: 'all', team_id: '', kind: '' })
  }
  const filters: ActiveFilter[] = []
  if (state.q) filters.push({ key: 'q', label: `Search: ${state.q}`, onRemove: () => {
        setSearch('')
        update({ q: '' })
      },
    })
  if (state.work_type !== 'all')
    filters.push({
      key: 'work',
      label: `Work type: ${label('WorkFilter', state.work_type)}`,
      onRemove: () => update({ work_type: 'all' }),
    })
  if (kind !== 'all')
    filters.push({
      key: 'kind',
      label: `Kind: ${KIND_CHOICES.find((k) => k.value === kind)?.label}`,
      onRemove: () => update({ kind: '' }),
    })
  if (state.team_id)
    filters.push({
      key: 'team',
      label: `Team: ${teams.find((t) => t.team_id === state.team_id)?.display_name ?? state.team_id}`,
      onRemove: () => update({ team_id: '' }),
    })

  return (
    <div className="space-y-4">
      <PageHeader title="Completed work" />
      <Toolbar>
        <SearchInput
          label="Search records or people"
          placeholder="Search by record or person"
          value={search}
          onChange={setSearch}
        />
        {WORK_CHIPS.map((w) => (
          <FilterChip
            key={w}
            active={state.work_type === w}
            onClick={() => update({ work_type: state.work_type === w ? 'all' : w })}
          >
            {label('WorkFilter', w)}
          </FilterChip>
        ))}
        <KindSwitch kind={kind} onKind={(k) => update({ kind: k === 'all' ? '' : k })} tip={TOOLTIPS.workKind} />
        <AddFilter
          groups={[
            {
              key: 'team',
              label: 'Team',
              value: state.team_id,
              onChange: (v) => update({ team_id: v }),
              options: [{ value: '', label: 'All teams' }, ...teams.map((t) => ({ value: t.team_id, label: t.display_name }))],
            },
          ]}
        />
        <span className="ml-auto flex items-center gap-2">
          {data && emptyCount > 0 && (
            <FilterChip active={showEmpty} count={emptyCount} onClick={() => update({ empty: showEmpty ? '' : '1' })}>
              Show records with no tickets
            </FilterChip>
          )}
          <NativeSelect size="sm" aria-label="Sort" value={state.sort} onChange={(e) => update({ sort: e.target.value })}>
            {SORTS.map((s) => (
              <NativeSelectOption key={s.value} value={s.value}>
                {s.label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <TableSettings columns={COLUMNS} settings={settings} />
        </span>
      </Toolbar>
      <ActiveFilters filters={filters} onClearAll={clear} />
      {/* D-53: the team's chart; the search and work type narrow the table only. Nothing imported
          yet: the page's empty state alone says so. */}
      {data && (rows.length > 0 || filters.length > 0) && <CompletedWorkPanel data={data.by_month} />}
      {!data ? (
        q.error ? (
          <LoadFailed what="completed work" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable columns={5} />
        )
      ) : rows.length === 0 ? (
        filters.length > 0 ? (
          <EmptyNoMatches onClear={clear} />
        ) : (
          <EmptyNothing
            title="No completed work yet"
            action={
              <>
                <LinkButton size="sm" to="/jira">
                  Import from Jira
                </LinkButton>
                {emptyCount > 0 && (
                  <Button size="sm" variant="outline" onClick={() => update({ empty: '1' })}>
                    Show records with no tickets
                  </Button>
                )}
              </>
            }
          >
            No tickets are linked to a service or platform. Import a Jira CSV export to add them.
          </EmptyNothing>
        )
      ) : (
        <Table aria-label="Completed work" density={settings.density} {...settings.fit(['drivers', 'participants'])}>
          <TableHeader>
            <TableRow>
              <TableHead className="w-6" />
              <TableHead>Record</TableHead>
              <TableHead className="text-right">
                <ColumnHeader tip={TOOLTIPS.tickets}>Tickets</ColumnHeader>
              </TableHead>
              {show('mix') && (
                <TableHead>
                  <ColumnHeader tip={TOOLTIPS.workMix}>Work mix</ColumnHeader>
                </TableHead>
              )}
              {show('participants') && (
                <TableHead>
                  <ColumnHeader tip={TOOLTIPS.participants}>Participants</ColumnHeader>
                </TableHead>
              )}
              {show('drivers') && (
                <TableHead>
                  <ColumnHeader tip={TOOLTIPS.drivers}>Drivers</ColumnHeader>
                </TableHead>
              )}
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <Fragment key={`${r.record_type}:${r.record_id}`}>
                <WorkRow
                  row={r}
                  show={show}
                  expand={
                    r.instances.length > 0 ? (
                      <ExpandButton
                        open={open.has(r.record_id)}
                        onToggle={() => toggle(r.record_id)}
                        label={r.display_name}
                      />
                    ) : null
                  }
                />
                {open.has(r.record_id) &&
                  r.instances.map((i) => <WorkRow key={i.record_id} row={i} show={show} nested />)}
              </Fragment>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  )
}

const TYPE_TEXT = { service: 'Service', instance: 'Instance', platform: 'Platform', image: 'Container image' } as const

function WorkRow({
  row,
  show,
  expand,
  nested,
}: {
  row: CompletedWorkRow
  show: (col: string) => boolean
  expand?: React.ReactNode
  nested?: boolean
}) {
  const href =
    row.record_type === 'service'
      ? serviceHref(row.record_id)
      : row.record_type === 'platform' || row.record_type === 'image'
        ? platformHref(row.record_id)
        : null
  return (
    <TableRow className={nested ? 'bg-surface-muted' : undefined}>
      <TableCell>{expand}</TableCell>
      <TableCell className={nested ? 'pl-5' : 'font-medium'}>
        {href ? (
          <Link to={href} className="hover:underline">
            {row.display_name}
          </Link>
        ) : (
          row.display_name
        )}
        <span className="ml-2 text-xs font-normal text-text-muted">{TYPE_TEXT[row.record_type]}</span>
      </TableCell>
      <TableCell className="text-right font-mono text-xs tabular-nums">
        {row.ticket_count}
        {row.shared_ticket_count > 0 && (
          <span className="ml-1 font-sans text-text-muted">({row.shared_ticket_count} shared)</span>
        )}
      </TableCell>
      {show('mix') && (
        <TableCell>
          <WorkMixBar mix={row.work_mix} />
        </TableCell>
      )}
      {show('participants') && (
        <TableCell className="text-xs">
          <span className="inline-flex items-center gap-2">
            <span className="font-mono tabular-nums">{row.participant_count}</span>
            {row.participants.length > 0 && (
              <Truncate className="max-w-[24ch] text-text-muted">{row.participants.join(', ')}</Truncate>
            )}
          </span>
        </TableCell>
      )}
      {show('drivers') && (
        <TableCell className="text-xs">
          <Drivers counts={row.driver_counts} />
        </TableCell>
      )}
    </TableRow>
  )
}

/** The top drivers by count, then "+N more" with every driver in a tooltip. */
function Drivers({ counts }: { counts: Record<string, number> }) {
  const all = Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
  if (all.length === 0) return <span className="text-text-muted">None</span>
  const text = (list: [string, number][]) => list.map(([d, n]) => `${d} ${n}`).join(', ')
  const rest = all.length - DRIVERS_SHOWN
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap tabular-nums">
      {text(all.slice(0, DRIVERS_SHOWN))}
      {rest > 0 && (
        <Tooltip>
          <TooltipTrigger
            render={<button type="button" />}
            className="text-primary hover:underline"
            aria-label={`All drivers: ${text(all)}`}
          >
            +{rest} more
          </TooltipTrigger>
          <TooltipContent className="max-w-xs">{text(all)}</TooltipContent>
        </Tooltip>
      )}
    </span>
  )
}
