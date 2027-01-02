import { Fragment } from 'react'
import { Link, useNavigate } from 'react-router'

import { useLabels } from '@/api/queries'
import type { FocusGroup, FocusKind, FocusLikely, FocusMember, FocusRow, FocusWhy, Page } from '@/api/types'
import { AcceptanceChip } from '@/components/acceptance/acceptance'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { RowMenu } from '@/components/table/toolkit'
import { Button } from '@/components/ui/button'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { formatMonth, plural } from '@/lib/format'
import { RECORD_KIND_TEXT } from '@/lib/kinds'
import { itemHref, listHref, newAcceptanceHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { Abbr } from './Abbr'
import { BandIcon, ColumnHeader, DiamondIcon } from './badges'
import { ExpandButton, Pager } from './controls'
import { CveCell } from './home'
import { KindSwitch } from './KindSwitch'
import { TOOLTIPS } from './tooltips'

/**
 * Where to focus on Priorities as a compact table (D-51, D-53, D-56, D-60, D-63, D-91 §4): Record,
 * Criticality, Support, CVEs, Documentation, Observability and Oldest, so a row reads across; upgrade work below High is its
 * last group ("Other upgrade work"); every rule is on view (D-58). The grouping by first rule,
 * the Support counts and their hovers, the Documentation level (every row) and the
 * Observability value (only when a rule cites it), the oldest end and its months, the counts, the first five and the paging all
 * come from domain/; this only lays them out.
 *
 * Fit to width (D-38): below 64rem CVEs' "in range" and "exploited" go to screen-reader text
 * (the triangle and counts stay); below 48rem the Criticality column folds into the Record cell
 * as a short muted word, and Documentation and Observability fold into one Assessment cell;
 * below 36rem CVEs hides before the table would scroll. The CVE counts are the backend's
 * (`cves`), never computed here, and never change the order.
 *
 * Folded rows (D-57): platforms alike share one row, titled by the versions they share
 * (`fold_label`, not one platform's name) over "3 platforms" naming them in its hover; the
 * chevron opens one child row per member, kept in the view state (`open`). The first five
 * and the pages count rows, the headings records; the footer says both.
 */
export function WhereToFocus({
  groups,
  count,
  rowCount,
  open,
  onToggle,
  page,
  onPage,
  expanded,
  onExpand,
  pageSizes = [],
  onPageSize,
  kind,
  onKind,
  filtered = false,
  onClear,
  upgrades,
  team_id,
}: {
  groups: FocusGroup[]
  /** Records on view across every page. */
  count: number
  /** Rows on view across every page: folded platforms count once (D-57). */
  rowCount: number
  /** Folded rows opened, by their first member's ID (view state). */
  open: Set<string>
  onToggle: (id: string) => void
  page: Page
  onPage: (n: number) => void
  /** "Show all N": every record, paged at `page.page_size`; otherwise the first five. */
  expanded: boolean
  onExpand: (v: boolean) => void
  /** D-99: the backend's Rows per page choices, shown once expanded. */
  pageSizes?: number[]
  onPageSize?: (n: number) => void
  /** Kind (D-54): the backend narrows the records; the order is kept. */
  kind: FocusKind
  onKind: (k: FocusKind) => void
  /** The toolbar's search or rule chip narrows the records (D-61). */
  filtered?: boolean
  onClear?: () => void
  /** Records with upgrade work, whatever their rule (D-56): links to the list pages' Upgrades due filter. */
  upgrades: Upgrades
  team_id: string
}) {
  const { label } = useLabels()
  const rows = groups.flatMap((g) => g.rows)
  const shown = rows.length
  const shownRecords = rows.reduce((n, r) => n + Math.max(1, r.members.length), 0)
  return (
    <section aria-labelledby="where-to-focus" className="flex min-w-0 scroll-mt-6 flex-col gap-3 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 id="where-to-focus" className="text-base font-semibold">
          <ColumnHeader tip={TOOLTIPS.whereToFocus}>Where to focus</ColumnHeader>
          <span className="ml-2 text-xs font-normal text-text-muted">
            <span className="font-mono tabular-nums">{count}</span> {count === 1 ? 'record' : 'records'}, most critical first
          </span>
        </h2>
        <KindSwitch kind={kind} onKind={onKind} tip={TOOLTIPS.focusKind} />
      </div>
      {groups.length === 0 ? (
        filtered ? (
          <div className="flex flex-wrap items-center gap-3 text-sm text-text-muted">
            <span>No record matches these filters.</span>
            {onClear && (
              <Button size="sm" variant="outline" onClick={onClear}>
                Clear filters
              </Button>
            )}
          </div>
        ) : (
          <p className="text-sm text-text-muted">No {NOUN[kind]} matches a rule.</p>
        )
      ) : (
        <div className="@container">
          <table className="w-full table-fixed text-[13px]">
            <colgroup>
              <col className="w-[20%] @max-3xl:w-[28%] @max-xl:w-[34%]" />
              <col className="w-[9%] @max-3xl:w-0" />
              <col />
              <col className="w-[13%] @max-3xl:w-[14%] @max-xl:w-0" />
              <col className="w-[14%] @max-3xl:w-0" />
              <col className="w-[13%] @max-3xl:w-0" />
              <col className="w-0 @max-3xl:w-[20%] @max-xl:w-[22%]" />
              <col className="w-[12%] @max-3xl:w-[17%] @max-xl:w-[22%]" />
              <col className="w-10" />
            </colgroup>
            <thead>
              <tr>
                <th scope="col" className={TH}>
                  Record
                </th>
                <th scope="col" className={cn(TH, WIDE_ONLY)}>
                  <span>Criticality</span>
                </th>
                <th scope="col" className={TH}>
                  <ColumnHeader tip={TOOLTIPS.focusSupport}>Support</ColumnHeader>
                </th>
                <th scope="col" className={cn(TH, CVES)}>
                  <ColumnHeader tip={TOOLTIPS.focusCves} name="CVEs">
                    <Abbr id="cve" />s
                  </ColumnHeader>
                </th>
                <th scope="col" className={cn(TH, WIDE_ONLY)}>
                  <ColumnHeader tip={TOOLTIPS.focusDocumentation}>Documentation</ColumnHeader>
                </th>
                <th scope="col" className={cn(TH, WIDE_ONLY)}>
                  <ColumnHeader tip={TOOLTIPS.focusObservability}>Observability</ColumnHeader>
                </th>
                <th scope="col" className={cn(TH, NARROW_ONLY)}>
                  <ColumnHeader tip={TOOLTIPS.focusAssessment}>Assessment</ColumnHeader>
                </th>
                <th scope="col" className={TH}>
                  <ColumnHeader tip={TOOLTIPS.focusOldest}>Oldest</ColumnHeader>
                </th>
                <th scope="col" className={cn(TH, 'px-1')}>
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            {groups.map((g) => (
              <tbody key={g.rule}>
                <tr>
                  <th scope="colgroup" colSpan={COLUMNS} className="border-t px-3 pt-3 pb-1 text-left text-xs font-semibold @max-3xl:px-2">
                    <span>{label('FocusRule', g.rule)}</span>
                    <span className="ml-2 font-normal text-text-muted">
                      <span className="font-mono tabular-nums">{g.record_count}</span>{' '}
                      {g.record_count === 1 ? 'record' : 'records'}
                    </span>
                  </th>
                </tr>
                {g.rows.map((r) => (
                  <Fragment key={`${r.item_type}:${r.item_id}`}>
                    <Row row={r} open={open.has(r.item_id)} onToggle={() => onToggle(r.item_id)} />
                    {r.members.length > 0 && open.has(r.item_id) && r.members.map((m) => <MemberRow key={m.item_id} member={m} />)}
                  </Fragment>
                ))}
              </tbody>
            ))}
          </table>
          {/* DESIGN §4: say what the fit step took (M82 review). */}
          <p className="mt-1 hidden text-xs text-text-muted @max-xl:block">CVEs hidden to fit</p>
        </div>
      )}
      {expanded ? (
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <Button size="sm" variant="outline" onClick={() => onExpand(false)}>
            Show the first {FIRST}
          </Button>
          <span className="ml-auto flex flex-wrap items-center gap-3">
            {pageSizes.length > 1 && onPageSize && (
              <label className="flex items-center gap-2 text-text-muted">
                Rows per page
                <NativeSelect
                  size="sm"
                  value={String(page.page_size)}
                  onChange={(e) => onPageSize(Number(e.target.value))}
                  className="w-16"
                >
                  {pageSizes.map((n) => (
                    <NativeSelectOption key={n} value={n}>
                      {n}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </label>
            )}
            <Pager page={page} onPage={onPage} />
          </span>
        </div>
      ) : (
        rowCount > shown && (
          <div className="flex flex-wrap items-center gap-3 text-xs text-text-muted">
            {rowCount === count ? (
              <span>
                Showing the <span className="font-mono tabular-nums">{shown}</span> most critical of{' '}
                <span className="font-mono tabular-nums">{count}</span> records
              </span>
            ) : (
              <span>
                Showing <span className="font-mono tabular-nums">{shown}</span> of{' '}
                <span className="font-mono tabular-nums">{rowCount}</span> rows (
                <span className="font-mono tabular-nums">{shownRecords}</span> of{' '}
                <span className="font-mono tabular-nums">{count}</span> records)
              </span>
            )}
            <Button size="sm" variant="outline" onClick={() => onExpand(true)}>
              Show all {count}
            </Button>
          </div>
        )
      )}
      <UpgradeLinks upgrades={upgrades} team_id={team_id} />
    </section>
  )
}

/**
 * "Every record with upgrade work: 9 platforms, 2 services", each a link to its list filtered to
 * Upgrades due (D-56).
 */
function UpgradeLinks({ upgrades, team_id }: { upgrades: Upgrades; team_id: string }) {
  const parts = (
    [
      ['platforms', upgrades.platforms, 'platform'],
      ['services', upgrades.services, 'service'],
    ] as const
  ).filter(([, n]) => n > 0)
  if (parts.length === 0) return null
  return (
    <p className="text-xs text-text-muted">
      Every record with upgrade work:{' '}
      {parts.map(([page, n, noun], i) => (
        <span key={noun}>
          {i > 0 && ', '}
          <Link to={listHref(page, { team_id, upgrades: true })} className="text-primary hover:underline">
            <span className="font-mono tabular-nums">{n}</span> {n === 1 ? noun : `${noun}s`}
          </Link>
        </span>
      ))}
    </p>
  )
}

type Upgrades = { platforms: number; services: number }

const NOUN: Record<FocusKind, string> = { all: 'record', platform: 'platform', service: 'service' }

/** Every cell of a row, the narrow Assessment one included (only Documentation and Observability or it shows). */
const COLUMNS = 9

/** Rows before "Show all" (domain/priorities.py FOCUS_FIRST), for the button's words. */
const FIRST = 5

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-3 text-left text-xs font-medium text-text-muted @max-3xl:px-2'
const TD = 'border-t px-3 py-2 align-top @max-3xl:px-2'
/**
 * Cells of the other layout stay in the row with their content hidden and no padding, over a
 * zero-width column: a `display: none` cell shifts the cells after it into the wrong columns (M45).
 */
const WIDE_ONLY = '@max-3xl:border-0 @max-3xl:p-0! @max-3xl:*:hidden'
const NARROW_ONLY = '@3xl:border-0 @3xl:p-0! @3xl:*:hidden'
/** CVEs (D-91 §4) hides last, below 36rem, the same way. */
const CVES = '@max-xl:border-0 @max-xl:p-0! @max-xl:*:hidden'

function Row({ row: r, open, onToggle }: { row: FocusRow; open: boolean; onToggle: () => void }) {
  const { label } = useLabels()
  const criticality = label('BusinessCriticality', r.business_criticality)
  const folded = r.members.length > 0
  const title = r.fold_label ?? r.display_name
  const members = plural(r.members.length, 'platform')
  return (
    <tr className="hover:bg-surface-muted">
      <th scope="row" className={cn(TD, 'text-left font-normal')}>
        {folded ? (
          <>
            <span className="flex min-w-0 items-center gap-1.5">
              <CellTip text={title} className="font-medium">
                {title}
              </CellTip>
              <ExpandButton open={open} onToggle={onToggle} label={`${title} on ${members}`} />
            </span>
            <span className="block text-xs text-text-muted">
              <CellTip inline text={r.members.map((m) => m.display_name).join(', ')}>
                <span className="font-mono tabular-nums">{r.members.length}</span> platforms
              </CellTip>
              <span className="@3xl:hidden">, {criticality}</span>
            </span>
          </>
        ) : (
          <>
            <NameLink className="font-medium" to={itemHref(r.item_type, r.item_id)}>
              {r.display_name}
            </NameLink>
            <span className="block text-xs text-text-muted">
              {RECORD_KIND_TEXT[r.item_type]}
              <span className="@3xl:hidden">, {criticality}</span>
            </span>
          </>
        )}
      </th>
      <td className={cn(TD, WIDE_ONLY)}>
        <span>{criticality}</span>
      </td>
      <td className={TD}>
        {r.why.length === 0 && !r.likely_unsupported && !r.acceptances?.length ? (
          <None />
        ) : (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {r.why.map((w) => (
              <Why key={w.code} why={w} />
            ))}
            {r.likely_unsupported && <Likely likely={r.likely_unsupported} />}
            {/* D-96: a covered finding keeps its row; the chip only says it is accepted. */}
            {r.acceptances?.map((a) => <AcceptanceChip key={a.acceptance_id} acceptance={a} />)}
          </div>
        )}
      </td>
      <td className={cn(TD, 'text-xs', CVES)}>
        <CveCell counts={r.cves} whose={folded ? `each of these ${members}` : r.display_name} wrap exploitedWord="@max-5xl:sr-only" />
      </td>
      <td className={cn(TD, 'text-xs', WIDE_ONLY)}>
        <Level value={r.documentation} thin={r.documentation_thin} />
      </td>
      <td className={cn(TD, 'text-xs', WIDE_ONLY)}>
        <Cited value={r.observability} />
      </td>
      <td className={cn(TD, 'text-xs', NARROW_ONLY)}>
        <Level value={r.assessment_short} thin={!!r.observability || r.documentation_thin} />
      </td>
      <td className={cn(TD, 'text-xs')}>
        <Oldest row={r} />
      </td>
      <td className={cn(TD, 'px-1 py-1.5')}>
        <AcceptMenu row={r} title={title} />
      </td>
    </tr>
  )
}

/**
 * D-96: Accept risk… opens the create steps on the row's records; a folded row offers all its
 * platforms, then each one. Only rows with Support findings or Likely unsupported versions.
 */
function AcceptMenu({ row: r, title }: { row: FocusRow; title: string }) {
  const navigate = useNavigate()
  if (r.why.length === 0 && !r.likely_unsupported) return null
  const items =
    r.members.length > 0
      ? [
          {
            label: `Accept risk on ${plural(r.members.length, 'platform')}…`,
            onSelect: () => navigate(newAcceptanceHref(r.members.map((m) => ({ kind: 'platform', id: m.item_id })))),
          },
          ...r.members.map((m) => ({
            label: `Accept risk on ${m.display_name}…`,
            onSelect: () => navigate(newAcceptanceHref([{ kind: 'platform', id: m.item_id }])),
          })),
        ]
      : [{ label: 'Accept risk…', onSelect: () => navigate(newAcceptanceHref([{ kind: r.item_type, id: r.item_id }])) }]
  return <RowMenu label={title} items={items} />
}

/** A folded row's member (D-57): its own link and Oldest, under the row. */
function MemberRow({ member: m }: { member: FocusMember }) {
  return (
    <tr className="hover:bg-surface-muted">
      <th scope="row" className={cn(TD, 'pl-8 text-left font-normal @max-3xl:pl-6')}>
        <NameLink to={itemHref('platform', m.item_id)}>{m.display_name}</NameLink>
      </th>
      <td className={cn(TD, WIDE_ONLY)} />
      <td className={TD} />
      <td className={cn(TD, CVES)} />
      <td className={cn(TD, WIDE_ONLY)} />
      <td className={cn(TD, WIDE_ONLY)} />
      <td className={cn(TD, NARROW_ONLY)} />
      <td className={cn(TD, 'text-xs')}>
        <Oldest row={m} />
      </td>
      <td className={TD} />
    </tr>
  )
}

/** Support: "2 past end" with its band shape; the hover and accessible name name the versions. */
function Why({ why: w }: { why: FocusWhy }) {
  return (
    <CellTip inline text={w.versions.join('; ')} className="inline-flex items-center gap-1 text-xs whitespace-nowrap">
      <BandIcon band={w.support_ends_band} />
      <span>{w.text}</span>
    </CellTip>
  )
}

/** "1 likely unsupported version" with the Likely unsupported diamond; the hover names each version (D-60). */
function Likely({ likely: l }: { likely: FocusLikely }) {
  return (
    // Wraps inside its cell rather than running into Assessment (M69, 1024).
    <CellTip inline text={l.versions.join('; ')} className="inline-flex items-start gap-1 text-xs">
      <span className="mt-0.5 shrink-0 text-warning">
        <DiamondIcon />
      </span>
      <span>{l.text}</span>
    </CellTip>
  )
}

/** A value a rule cites, in the warning tone; a muted "—" otherwise (D-60). */
function Cited({ value }: { value: string | null }) {
  if (!value) return <None />
  return (
    <CellTip text={value} className="font-medium text-warning">
      {value}
    </CellTip>
  )
}

/** Documentation (D-63): every row's level, None or Basic in the warning tone, the rest muted. */
function Level({ value, thin }: { value: string; thin: boolean }) {
  return (
    <CellTip text={value} className={thin ? 'font-medium text-warning' : 'text-text-muted'}>
      {value}
    </CellTip>
  )
}

/** An empty cell: a muted dash, read as "None". */
function None() {
  return (
    <span className="text-text-muted">
      <span aria-hidden>—</span>
      <span className="sr-only">None</span>
    </span>
  )
}

/** "Jun 2024, 29 mo" past the end, "Mar 2027, in 3 mo" before it; the backend's months. */
export function Oldest({ row: r }: { row: Pick<FocusRow, 'oldest_end_date' | 'oldest_months' | 'oldest_past'> }) {
  if (!r.oldest_end_date || r.oldest_months === null) return <span className="text-text-muted">None</span>
  const month = formatMonth(r.oldest_end_date, { year: true })
  const spoken = `Oldest support end ${formatMonth(r.oldest_end_date, { long: true })}, ${plural(r.oldest_months, 'month')} ${r.oldest_past ? 'ago' : 'from now'}`
  return (
    <span className="font-mono tabular-nums">
      <span className="sr-only">{spoken}</span>
      <span aria-hidden>
        <span className="whitespace-nowrap">{month},</span>{' '}
        <span className="whitespace-nowrap">
          {r.oldest_past ? '' : 'in '}
          {r.oldest_months} mo
        </span>
      </span>
    </span>
  )
}
