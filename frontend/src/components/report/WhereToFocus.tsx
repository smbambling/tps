import { useLabels } from '@/api/queries'
import type { FocusGroup, FocusRow, FocusTag, FocusWhy, Page } from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { formatMonth, plural } from '@/lib/format'
import { itemHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { BandIcon, ColumnHeader } from './badges'
import { Pager } from './controls'
import { TOOLTIPS } from './tooltips'

/**
 * Where to focus on Priorities as a compact table (D-51, D-53): Record, Criticality, Why and
 * Oldest. The grouping by first rule, the Why counts and their hovers, the oldest end and
 * its months, the tags, the counts, the first five and the paging all come from domain/;
 * this only lays them out. The versions are named in the Why hovers (the Support roadmap,
 * M32, names them on the page).
 *
 * Fit to width (D-38): below 36rem the Criticality column folds into the Record cell as a
 * short muted word.
 */
export function WhereToFocus({
  groups,
  count,
  page,
  onPage,
  showAll,
  onShowAll,
  expanded,
  onExpand,
}: {
  groups: FocusGroup[]
  /** Records on view across every page. */
  count: number
  page: Page
  onPage: (n: number) => void
  showAll: boolean
  onShowAll: (v: boolean) => void
  /** "Show all N": every record, paged at 10; otherwise the first five. */
  expanded: boolean
  onExpand: (v: boolean) => void
}) {
  const { label } = useLabels()
  const shown = groups.reduce((n, g) => n + g.rows.length, 0)
  return (
    <section aria-labelledby="where-to-focus" className="flex min-w-0 scroll-mt-6 flex-col gap-3 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 id="where-to-focus" className="text-base font-semibold">
          <ColumnHeader tip={TOOLTIPS.whereToFocus}>Where to focus</ColumnHeader>
          <span className="ml-2 text-xs font-normal text-text-muted">
            <span className="font-mono tabular-nums">{count}</span> {count === 1 ? 'record' : 'records'}, most critical first
          </span>
        </h2>
        <label className="ml-auto inline-flex items-center gap-1.5 text-xs">
          <Checkbox aria-label="Show other rules" checked={showAll} onCheckedChange={(c) => onShowAll(c === true)} />
          Show other rules
        </label>
      </div>
      {groups.length === 0 ? (
        <p className="text-sm text-text-muted">
          {showAll ? 'No record matches a rule.' : 'No record has a default suggestion. Show other rules lists the rest.'}
        </p>
      ) : (
        <div className="@container">
          <table className="w-full table-fixed text-[13px]">
            <colgroup>
              <col className="w-[30%] @max-xl:w-[42%]" />
              <col className="w-[14%] @max-xl:hidden" />
              <col />
              <col className="w-[18%] @max-xl:w-[26%]" />
            </colgroup>
            <thead>
              <tr>
                <th scope="col" className={TH}>
                  Record
                </th>
                <th scope="col" className={cn(TH, '@max-xl:hidden')}>
                  Criticality
                </th>
                <th scope="col" className={TH}>
                  <ColumnHeader tip={TOOLTIPS.focusWhy}>Why</ColumnHeader>
                </th>
                <th scope="col" className={TH}>
                  <ColumnHeader tip={TOOLTIPS.focusOldest}>Oldest</ColumnHeader>
                </th>
              </tr>
            </thead>
            {groups.map((g) => (
              <tbody key={g.rule}>
                <tr>
                  <th scope="colgroup" colSpan={4} className="border-t px-3 pt-3 pb-1 text-left text-xs font-semibold @max-xl:px-2">
                    <span>{label('FocusRule', g.rule)}</span>
                    <span className="ml-2 font-normal text-text-muted">
                      <span className="font-mono tabular-nums">{g.record_count}</span>{' '}
                      {g.record_count === 1 ? 'record' : 'records'}
                    </span>
                  </th>
                </tr>
                {g.rows.map((r) => (
                  <Row key={`${r.item_type}:${r.item_id}`} row={r} />
                ))}
              </tbody>
            ))}
          </table>
        </div>
      )}
      {expanded ? (
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <Button size="sm" variant="outline" onClick={() => onExpand(false)}>
            Show the first {FIRST}
          </Button>
          <span className="ml-auto">
            <Pager page={page} onPage={onPage} />
          </span>
        </div>
      ) : (
        count > shown && (
          <div className="flex flex-wrap items-center gap-3 text-xs text-text-muted">
            <span>
              Showing the <span className="font-mono tabular-nums">{shown}</span> most critical of{' '}
              <span className="font-mono tabular-nums">{count}</span> records
            </span>
            <Button size="sm" variant="outline" onClick={() => onExpand(true)}>
              Show all {count}
            </Button>
          </div>
        )
      )}
    </section>
  )
}

/** Records before "Show all" (domain/priorities.py FOCUS_FIRST), for the button's words. */
const FIRST = 5

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-3 text-left text-xs font-medium text-text-muted @max-xl:px-2'
const TD = 'border-t px-3 py-2 align-top @max-xl:px-2'

function Row({ row: r }: { row: FocusRow }) {
  const { label } = useLabels()
  const criticality = label('BusinessCriticality', r.business_criticality)
  return (
    <tr className="hover:bg-surface-muted">
      <th scope="row" className={cn(TD, 'text-left font-normal')}>
        <NameLink className="font-medium" to={itemHref(r.item_type, r.item_id)}>
          {r.display_name}
        </NameLink>
        <span className="block text-xs text-text-muted">
          {r.item_type === 'platform' ? 'Platform' : 'Service'}
          <span className="@xl:hidden">, {criticality}</span>
        </span>
      </th>
      <td className={cn(TD, '@max-xl:hidden')}>{criticality}</td>
      <td className={TD}>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {r.why.map((w) => (
            <Why key={w.code} why={w} />
          ))}
          {r.facts_text && (
            <CellTip text={r.facts_text} className="text-xs text-text-muted">
              {r.facts_text}
            </CellTip>
          )}
          {r.tags.map((t) => (
            <Tag key={t.rule} tag={t} />
          ))}
        </div>
      </td>
      <td className={cn(TD, 'whitespace-nowrap text-xs')}>
        <Oldest row={r} />
      </td>
    </tr>
  )
}

/** "2 past end" with its band shape; the hover and accessible name name the versions. */
function Why({ why: w }: { why: FocusWhy }) {
  return (
    <CellTip inline text={w.versions.join('; ')} className="inline-flex items-center gap-1 text-xs whitespace-nowrap">
      <BandIcon band={w.support_ends_band} />
      <span>{w.text}</span>
    </CellTip>
  )
}

/** Another rule as a small muted tag; its hover holds the rule's facts. */
function Tag({ tag: t }: { tag: FocusTag }) {
  const { label } = useLabels()
  const name = label('FocusRule', t.rule)
  return (
    <CellTip
      inline
      text={t.text ? `${name}: ${t.text}` : name}
      className="inline-block max-w-full truncate rounded-[6px] bg-surface-muted px-1.5 py-0.5 text-xs text-text-muted"
    >
      {name}
    </CellTip>
  )
}

/** "Jun 2024, 29 mo" past the end, "Mar 2027, in 3 mo" before it; the backend's months. */
function Oldest({ row: r }: { row: FocusRow }) {
  if (!r.oldest_end_date || r.oldest_months === null) return <span className="text-text-muted">None</span>
  const month = formatMonth(r.oldest_end_date, { year: true })
  const spoken = `Oldest support end ${formatMonth(r.oldest_end_date, { long: true })}, ${plural(r.oldest_months, 'month')} ${r.oldest_past ? 'ago' : 'from now'}`
  return (
    <span className="font-mono tabular-nums">
      <span className="sr-only">{spoken}</span>
      <span aria-hidden>
        {month}, {r.oldest_past ? '' : 'in '}
        {r.oldest_months} mo
      </span>
    </span>
  )
}
