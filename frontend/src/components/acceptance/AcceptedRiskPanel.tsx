import { Link } from 'react-router'

import type { AcceptedRiskPanel as Panel, AcceptedRiskRow } from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { ColumnHeader } from '@/components/report/badges'
import { StatusIcon } from '@/components/report/Status'
import { TOOLTIPS } from '@/components/report/tooltips'
import { preservedSearch } from '@/hooks/usePreservedViewState'
import { formatMonth, plural } from '@/lib/format'
import { ACCEPTANCES, acceptanceHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

const ENDED = 'ended'
const LATER = 'later'

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-2 text-left text-xs font-medium text-text-muted'
const TD = 'border-t px-2 py-2 align-top'
/** The other layout's cells stay in the row, empty over a zero-width column (M45), as the Support roadmap's. */
const WIDE = '@max-3xl:border-0 @max-3xl:p-0! @max-3xl:*:hidden'
const NARROW = '@3xl:border-0 @3xl:p-0! @3xl:*:hidden'

/** `Jun 30` in a quarter; `Mar 2029` later; `Nov 2026` once ended (the full date is in the hover). */
function when(r: AcceptedRiskRow): string {
  const d = r.accepted_until
  return r.column_key === ENDED || r.column_key === LATER ? formatMonth(d, { year: true }) : `${formatMonth(d)} ${Number(d.slice(8, 10))}`
}

const counts = (r: AcceptedRiskRow) => `${plural(r.present_count, 'finding')} on ${plural(r.record_count, 'record')}`

/**
 * Priorities' Accepted risk panel (D-96), between the Support roadmap and Where to focus: the
 * roadmap's grid (D-94's four quarters, then later) with Ended first, one row per acceptance that
 * is not Closed, placed by its end date; each row opens its editor. Columns, placement, order and
 * counts are the backend's (`accepted_risk`). Below 48rem the columns fold into one cell.
 */
export function AcceptedRiskPanel({ data, team_id }: { data: Panel; team_id: string }) {
  return (
    <section aria-labelledby="accepted-risk" className="flex min-w-0 scroll-mt-6 flex-col gap-3 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 id="accepted-risk" className="text-base font-semibold">
          <ColumnHeader tip={TOOLTIPS.acceptedRisk}>Accepted risk</ColumnHeader>
        </h2>
        {data.rows.length > 0 && (
          <span className="text-xs text-text-muted">
            <span className="font-mono tabular-nums">{data.active_count}</span> active,{' '}
            <span className="font-mono tabular-nums">{data.ended_count}</span> ended
          </span>
        )}
        <Link
          className="ml-auto text-xs text-primary hover:underline"
          to={`${ACCEPTANCES}${team_id ? `?${new URLSearchParams({ team_id, q: '', state: '' })}` : preservedSearch('acceptances')}`}
        >
          Risk acceptances
        </Link>
      </div>
      {data.rows.length === 0 ? (
        <p className="text-sm text-text-muted">
          No risk accepted{team_id ? ' for this team' : ''}. Accept risk from a row's menu in Where to focus, or a record
          page's Needs attention.
        </p>
      ) : (
        <div className="@container">
          <table className="w-full table-fixed text-[13px]">
            <colgroup>
              <col className="w-[28%] @max-3xl:w-[45%]" />
              {data.columns.map((c) => (
                <col key={c.key} className="@max-3xl:w-0" />
              ))}
              <col className="w-0 @max-3xl:w-auto" />
            </colgroup>
            <thead>
              <tr>
                <th scope="col" className={TH}>
                  Acceptance
                </th>
                {data.columns.map((c) => (
                  <th key={c.key} scope="col" className={cn(TH, c.key !== ENDED && 'font-mono', WIDE)}>
                    <span>{c.label}</span>
                  </th>
                ))}
                <th scope="col" className={cn(TH, NARROW)}>
                  <span>Accepted until</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r) => (
                <tr key={r.acceptance_id} className="hover:bg-surface-muted">
                  <th scope="row" className={cn(TD, 'text-left font-normal')}>
                    <NameLink className="font-medium" to={acceptanceHref(r.acceptance_id)}>
                      {r.name}
                    </NameLink>
                    <span className="block truncate text-xs text-text-muted">{counts(r)}</span>
                  </th>
                  {data.columns.map((c) => (
                    <td key={c.key} className={cn(TD, WIDE)}>
                      {c.key === r.column_key ? <EndChip row={r} /> : null}
                    </td>
                  ))}
                  <td className={cn(TD, NARROW)}>
                    <span className="inline-flex items-center gap-1 text-xs">
                      {r.state === 'ended' && <StatusIcon tone="warning" />}
                      <span className={cn(r.state === 'ended' && 'font-medium text-warning')}>
                        {data.columns.find((c) => c.key === r.column_key)?.label}
                      </span>
                      <span className="font-mono text-text-muted tabular-nums">{r.accepted_until}</span>
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

/** The end date's chip in its column: the triangle and the warning tone once ended. */
function EndChip({ row: r }: { row: AcceptedRiskRow }) {
  const ended = r.state === 'ended'
  return (
    <CellTip
      inline
      text={`${r.name}: ${r.text}, ${counts(r)}`}
      className={cn(
        'inline-flex max-w-full items-center gap-1 rounded-[6px] border px-1.5 py-0.5 text-xs whitespace-nowrap',
        ended ? 'border-warning bg-warning-subtle font-medium text-warning' : 'bg-surface text-text',
      )}
    >
      {ended && <StatusIcon tone="warning" />}
      <span className="font-mono tabular-nums">{when(r)}</span>
    </CellTip>
  )
}
