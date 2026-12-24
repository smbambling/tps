import { Fragment, useEffect, useState } from 'react'

import { useCompletedWork, useLabels } from '@/api/queries'
import type { CompletedWorkRow, CompletedWorkSort, WorkFilter } from '@/api/types'
import { ColumnHeader } from '@/components/report/badges'
import { ExpandButton, TeamFilter } from '@/components/report/controls'
import { TOOLTIPS } from '@/components/report/tooltips'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useExpandedRows, usePreservedScroll, usePreservedViewState } from '@/hooks/usePreservedViewState'

const SORTS: { value: CompletedWorkSort; label: string }[] = [
  { value: 'most_tickets', label: 'Most tickets' },
  { value: 'fewest_tickets', label: 'Fewest tickets' },
  { value: 'name', label: 'Name A–Z' },
]

const DEFAULTS = { q: '', sort: 'most_tickets', work_type: 'all', team_id: '', open: '' }

export function CompletedWorkPage() {
  const [state, update] = usePreservedViewState('work', DEFAULTS)
  const [open, toggle] = useExpandedRows(state, update)
  const { label, options } = useLabels()
  const [search, setSearch] = useState(state.q)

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
  })
  usePreservedScroll('work', q.isSuccess)
  const data = q.data

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-base font-semibold">Completed work</h2>
        <Input
          type="search"
          aria-label="Search records or people"
          placeholder="Search records or people…"
          className="h-7 w-64"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <NativeSelect size="sm" aria-label="Sort" value={state.sort} onChange={(e) => update({ sort: e.target.value })}>
          {SORTS.map((s) => (
            <NativeSelectOption key={s.value} value={s.value}>
              {s.label}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <NativeSelect
          size="sm"
          aria-label="Work type"
          value={state.work_type}
          onChange={(e) => update({ work_type: e.target.value })}
        >
          {options('WorkFilter').map((o) => (
            <NativeSelectOption key={o.value} value={o.value}>
              {o.label}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <TeamFilter teams={data?.meta.teams ?? []} value={state.team_id} onChange={(t) => update({ team_id: t })} />
      </div>
      {!data ? (
        q.error ? (
          <p role="alert" className="text-sm text-destructive">{q.error.message}</p>
        ) : (
          <p className="text-sm text-muted-foreground">Loading…</p>
        )
      ) : data.rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">No completed work matches.</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-6" />
              <TableHead>Record</TableHead>
              <TableHead>
                <ColumnHeader tip={TOOLTIPS.tickets}>Tickets</ColumnHeader>
              </TableHead>
              <TableHead>
                <ColumnHeader tip={TOOLTIPS.workMix}>Work mix</ColumnHeader>
              </TableHead>
              <TableHead>
                <ColumnHeader tip={TOOLTIPS.participants}>Participants</ColumnHeader>
              </TableHead>
              <TableHead>
                <ColumnHeader tip={TOOLTIPS.drivers}>Drivers</ColumnHeader>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.rows.map((r) => (
              <Fragment key={`${r.record_type}:${r.record_id}`}>
                <WorkRow
                  row={r}
                  label={label}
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
                  r.instances.map((i) => <WorkRow key={i.record_id} row={i} label={label} nested />)}
              </Fragment>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  )
}

function WorkRow({
  row,
  label,
  expand,
  nested,
}: {
  row: CompletedWorkRow
  label: (e: string, v: string) => string
  expand?: React.ReactNode
  nested?: boolean
}) {
  const drivers = Object.entries(row.driver_counts)
  return (
    <TableRow className={nested ? 'bg-muted/30' : undefined}>
      <TableCell>{expand}</TableCell>
      <TableCell className={nested ? 'pl-5' : 'font-medium'}>
        {row.display_name}
        <span className="ml-2 text-xs font-normal text-muted-foreground">{row.record_type}</span>
      </TableCell>
      <TableCell className="text-xs">
        {row.ticket_count}
        {row.shared_ticket_count > 0 && (
          <span className="ml-1 text-muted-foreground">({row.shared_ticket_count} shared)</span>
        )}
      </TableCell>
      <TableCell className="text-xs">
        {row.work_mix
          .filter((w) => w.count > 0)
          .map((w) => `${w.percent}% ${w.work_type === 'unspecified' ? 'unspecified' : label('JiraWorkType', w.work_type).toLowerCase()}`)
          .join(', ')}
      </TableCell>
      <TableCell className="text-xs" title={row.participants.join(', ')}>
        {row.participant_count}
        {row.participants.length > 0 && (
          <span className="ml-1 text-muted-foreground">· {row.participants.join(', ')}</span>
        )}
      </TableCell>
      <TableCell className="text-xs">{drivers.map(([d, n]) => `${d} ${n}`).join(', ')}</TableCell>
    </TableRow>
  )
}
