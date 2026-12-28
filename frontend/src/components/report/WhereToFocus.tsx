import { useLabels } from '@/api/queries'
import type { FocusChip, FocusGroup, FocusRow, FocusTag, Page } from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { Checkbox } from '@/components/ui/checkbox'
import { formatMonth, plural } from '@/lib/format'
import { itemHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { BandIcon, ColumnHeader } from './badges'
import { Pager } from './controls'
import { TOOLTIPS } from './tooltips'

/**
 * Overview's Where to focus as a compact table (D-51). The grouping by first rule, the
 * chips and their order, the oldest end and its months, the tags, the counts and the
 * paging all come from domain/; this only lays them out.
 *
 * Fit to width (D-38), a set order by container width: below 48rem the Other rules column
 * folds into the Software cell (the tags stay visible), below 36rem the Criticality column
 * folds into the Record cell as a short muted word.
 */
export function WhereToFocus({
  groups,
  count,
  page,
  onPage,
  showAll,
  onShowAll,
}: {
  groups: FocusGroup[]
  /** Records on view across every page. */
  count: number
  page: Page
  onPage: (n: number) => void
  showAll: boolean
  onShowAll: (v: boolean) => void
}) {
  const { label } = useLabels()
  return (
    <section aria-labelledby="where-to-focus" className="flex min-w-0 flex-col gap-3 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 id="where-to-focus" className="text-base font-semibold">
          <ColumnHeader tip={TOOLTIPS.whereToFocus}>Where to focus</ColumnHeader>
          <span className="ml-2 text-xs font-normal text-text-muted">
            <span className="font-mono tabular-nums">{count}</span> {count === 1 ? 'record' : 'records'}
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
              <col className="w-[24%] @max-xl:w-[34%]" />
              <col className="w-[11%] @max-xl:hidden" />
              <col />
              <col className="w-[14%] @max-xl:w-[22%]" />
              <col className="w-[22%] @max-3xl:hidden" />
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
                  Software
                </th>
                <th scope="col" className={TH}>
                  <ColumnHeader tip={TOOLTIPS.focusOldest}>Oldest</ColumnHeader>
                </th>
                <th scope="col" className={cn(TH, '@max-3xl:hidden')}>
                  Other rules
                </th>
              </tr>
            </thead>
            {groups.map((g) => (
              <tbody key={g.rule}>
                <tr>
                  <th scope="colgroup" colSpan={5} className="border-t px-3 pt-3 pb-1 text-left text-xs font-semibold @max-xl:px-2">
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
      <Pager page={page} onPage={onPage} />
    </section>
  )
}

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-3 text-left text-xs font-medium text-text-muted @max-xl:px-2'
const TD = 'border-t px-3 py-2 align-top @max-xl:px-2'

function Row({ row: r }: { row: FocusRow }) {
  const { label } = useLabels()
  const criticality = label('BusinessCriticality', r.business_criticality)
  const tags = r.tags.map((t) => <Tag key={t.rule} tag={t} />)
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
        <div className="flex flex-wrap items-center gap-1">
          {r.chips.map((c) => (
            <Chip key={c.installation_id} chip={c} />
          ))}
          {r.facts_text && (
            <CellTip text={r.facts_text} className="text-xs text-text-muted">
              {r.facts_text}
            </CellTip>
          )}
          {tags.length > 0 && <span className="contents @3xl:hidden">{tags}</span>}
        </div>
      </td>
      <td className={cn(TD, 'whitespace-nowrap text-xs')}>
        <Oldest row={r} />
      </td>
      <td className={cn(TD, '@max-3xl:hidden')}>
        <div className="flex flex-wrap gap-1">{tags}</div>
      </td>
    </tr>
  )
}

/** "CentOS 7.9" with its band shape; the hover and accessible name are the full sentence. */
function Chip({ chip: c }: { chip: FocusChip }) {
  return (
    <CellTip inline text={c.text} className="inline-flex items-center gap-1 rounded-[6px] border px-1.5 py-0.5 text-xs whitespace-nowrap">
      <BandIcon band={c.support_ends_band} />
      <span className="font-mono tabular-nums">{c.label}</span>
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
