import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type {
  DataGaps,
  HomeHeadline,
  RiskRow,
  WorkByMonth,
  HomeRecordRow,
  HomeSummary,
  HomeSupportEnds,
  ReportRollup,
  SummaryStatus,
  SupportEndsBand,
  SupportVersion,
  WorkMixEntry,
} from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { formatDate, formatMonth, formatMonthRange, plural } from '@/lib/format'
import { itemHref, listHref, MISSING_DATA, prioritiesHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { BandIcon, ColumnHeader } from './badges'
import { StatusIcon, StatusText } from './Status'
import { BAND_TONE, WORK_FILL } from './statusTone'
import { UpdateIcon } from './SummaryCards'
import { TOOLTIPS, type Tip } from './tooltips'

// Summary, the leadership view (D-46, D-47, D-53), and Priorities' data gaps line. Every number is the
// backend's (domain/home.py, domain/gaps.py); this file only lays them out. Bars always have their
// counts written beside them.


/** A report panel (Summary, Priorities, Completed work): one heading, an optional muted line or link at the right. */
export function Panel({
  id,
  title,
  count,
  tip,
  aside,
  children,
  className,
}: {
  id: string
  title: string
  /** Shown in the heading after the title (Missing data's counts, D-48). */
  count?: number
  tip?: Tip
  aside?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section aria-labelledby={id} className={cn('flex min-w-0 flex-col gap-3 rounded-lg border bg-surface p-4', className)}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id={id} className="text-base font-semibold">
          {tip ? <ColumnHeader tip={tip}>{title}</ColumnHeader> : title}
          {count !== undefined && <span className="ml-2 font-mono text-text-muted tabular-nums">{count}</span>}
        </h2>
        {aside && <div className="text-xs text-text-muted">{aside}</div>}
      </div>
      {children}
    </section>
  )
}

// --- Summary line ---

const STATUS_TONE: Record<Exclude<SummaryStatus, 'update'>, 'error' | 'warning' | 'success' | 'neutral'> = {
  red: 'error',
  amber: 'warning',
  gray: 'neutral',
  green: 'success',
}

/** D-48, D-53: one line above the summary line, the backend's wording; a link to Where to focus on
 *  Priorities for the same team. */
export function Headline({ headline, team_id }: { headline: HomeHeadline | null; team_id: string }) {
  if (!headline) return null
  return (
    <p className="text-base font-semibold">
      <Link to={prioritiesHref(team_id)} className="hover:underline">
        {headline.text}
      </Link>
    </p>
  )
}

/** Records by status, each number a link to the list page holding them, filtered (D-47). */
export function SummaryLine({ summary, team_id }: { summary: HomeSummary; team_id: string }) {
  const { label } = useLabels()
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border bg-surface px-4 py-3 text-sm">
      {summary.statuses.map((s) => {
        const tab = s.platform_count > 0 || s.count === 0 ? 'platforms' : 'services'
        const word = label('SummaryStatus', s.status)
        return (
          <Link
            key={s.status}
            to={listHref(tab, { status: s.status, team_id })}
            className="inline-flex items-center gap-1.5 hover:underline"
            aria-label={`${s.count} ${word}: ${plural(s.platform_count, 'platform')}, ${plural(s.service_count, 'service')}`}
          >
            {s.status === 'update' ? <UpdateIcon /> : <StatusIcon tone={STATUS_TONE[s.status]} />}
            <span className="font-mono font-semibold tabular-nums">{s.count}</span> {word}
          </Link>
        )
      })}
      <span className="text-text-muted">
        of <span className="font-mono tabular-nums">{summary.record_count}</span> records (
        {plural(summary.platform_count, 'platform')}, {plural(summary.service_count, 'service')})
      </span>
      {/* D-48: the installations without a date are listed on Missing data. */}
      <Link to={MISSING_DATA} className="text-xs text-text-muted hover:underline sm:ml-auto">
        <span className="font-mono tabular-nums">{summary.dated_installation_count}</span> of{' '}
        <span className="font-mono tabular-nums">{summary.installation_count}</span> installations have support dates
      </Link>
    </div>
  )
}

// --- Risk by criticality (D-53) ---

/** Records by business criticality and their own support-ends band; each count opens the list
 *  holding them (Platforms when any platform has it), filtered to the criticality, band and team. */
export function RiskByCriticalityPanel({ rows, team_id }: { rows: RiskRow[]; team_id: string }) {
  const { label } = useLabels()
  const bands = rows[0]?.cells.map((c) => c.band) ?? []
  const unassessed = rows.find((r) => r.business_criticality === 'not_assessed')
  return (
    <Panel id="home-risk" title="Risk by criticality" tip={TOOLTIPS.riskByCriticality} aside="Records by support ends">
      <table className="w-full table-fixed text-[13px]">
        <thead>
          <tr>
            <th scope="col" className={cn(TH, 'w-[28%]')}>
              Criticality
            </th>
            {bands.map((b) => (
              <th key={b} scope="col" className={cn(TH, 'text-right')}>
                <span className="inline-flex items-center gap-1.5">
                  <StatusIcon tone={BAND_TONE[b]} />
                  {label('SupportEndsBand', b)}
                </span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const crit = label('BusinessCriticality', r.business_criticality)
            return (
              <tr key={r.business_criticality}>
                <th scope="row" className={cn(TD, 'text-left font-medium')}>
                  {crit}
                </th>
                {r.cells.map((c) => (
                  <td key={c.band} className={cn(TD, 'text-right font-mono tabular-nums')}>
                    {c.count === 0 ? (
                      <span className="text-text-muted" aria-label={`0 ${crit} ${label('SupportEndsBand', c.band)}`}>
                        0
                      </span>
                    ) : (
                      <Link
                        to={listHref(c.platform_count > 0 ? 'platforms' : 'services', {
                          status: c.band,
                          criticality: r.business_criticality,
                          team_id,
                        })}
                        className={cn('hover:underline', RISK_TEXT[c.band])}
                        aria-label={`${c.count} ${crit} ${label('SupportEndsBand', c.band)}: ${plural(c.platform_count, 'platform')}, ${plural(c.service_count, 'service')}`}
                      >
                        {c.count}
                      </Link>
                    )}
                  </td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
      {unassessed && unassessed.count > 0 && (
        <p className="text-xs text-text-muted">
          Not assessed records are left out of Where to focus.{' '}
          <Link className="text-primary hover:underline" to={MISSING_DATA}>
            Assess them on Missing data
          </Link>
        </p>
      )}
    </Panel>
  )
}

/** EOL and Ends soon counts in their tone (with the band's shape in the column head). */
const RISK_TEXT: Record<SupportEndsBand, string> = {
  red: 'font-semibold text-error',
  amber: 'font-semibold text-warning',
  green: 'text-text',
  gray: 'text-text',
}

// --- Priorities: data gaps line (D-53) ---

/** One muted line with Missing data's counts for the team, a link to Missing data; hidden at 0. */
export function DataGapsLine({ gaps }: { gaps: DataGaps }) {
  if (gaps.total === 0) return null
  const parts = [
    gaps.support_dates > 0 && `${plural(gaps.support_dates, 'version')} without support dates`,
    gaps.criticality > 0 && `${plural(gaps.criticality, 'record')} with criticality Not assessed`,
    gaps.other_dimensions > 0 && `${plural(gaps.other_dimensions, 'critical record')} with other assessment gaps`,
    gaps.jira_component > 0 && `${plural(gaps.jira_component, 'record')} with no Jira component`,
  ].filter((p): p is string => !!p)
  return (
    <Link
      to={MISSING_DATA}
      className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border bg-surface-muted px-4 py-2.5 text-[13px] hover:bg-surface"
    >
      <StatusIcon tone="neutral" />
      <span>
        <span className="font-mono font-semibold tabular-nums">{gaps.total}</span> data{' '}
        {gaps.total === 1 ? 'gap weakens' : 'gaps weaken'} this page: {parts.join(', ')}.
      </span>
      <span className="ml-auto text-primary">Fix on Missing data</span>
    </Link>
  )
}

// --- Support ends ---

function versionName(v: SupportVersion): string {
  return v.version ? `${v.product_display_name} ${v.version}` : v.product_display_name
}

/** "IRRd" (a link) for one record, else "4 platforms" with the names on hover. */
function Where({ v }: { v: SupportVersion }) {
  if (v.records.length === 1) {
    const r = v.records[0]
    return (
      <Link className="text-text-muted hover:underline" to={itemHref(r.kind, r.record_id)}>
        {r.display_name}
      </Link>
    )
  }
  const text =
    v.service_count === 0
      ? plural(v.platform_count, 'platform')
      : v.platform_count === 0
        ? plural(v.service_count, 'service')
        : `${plural(v.platform_count, 'platform')}, ${plural(v.service_count, 'service')}`
  return (
    <CellTip inline text={v.records.map((r) => r.display_name).join(', ')} className="text-text-muted">
      {text}
    </CellTip>
  )
}

export function SupportEndsPanel({ data }: { data: HomeSupportEnds }) {
  return (
    <Panel id="home-support-ends" title="Support ends" tip={TOOLTIPS.homeSupportEnds} aside="Months past end of support, by product version">
      {data.ended.length === 0 ? (
        <p className="text-sm text-text-muted">No product version is past its end of support.</p>
      ) : (
        <ul className="grid grid-cols-[minmax(0,15rem)_minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 text-sm">
          {data.ended.map((v) => {
            const months = v.months_past_end ?? 0
            const width = Math.max(2, Math.round((Math.min(months, data.scale_months) / data.scale_months) * 100))
            return (
              <li key={`${v.product_id}:${v.version}`} className="contents">
                <span className="min-w-0 truncate">
                  <span className="font-medium">{versionName(v)}</span> <Where v={v} />
                </span>
                <span aria-hidden className="h-3 rounded-sm bg-error" style={{ width: `${width}%` }} />
                <span className="text-right font-mono text-xs tabular-nums">
                  <span className="sr-only">
                    {versionName(v)}: support ended {formatDate(v.support_end_date)},{' '}
                  </span>
                  {months} mo
                  <span className="sr-only"> past end</span>
                </span>
              </li>
            )
          })}
        </ul>
      )}
      <div className="flex flex-col gap-1 border-t pt-3 text-xs">
        <p className="flex flex-wrap items-center gap-x-2">
          <StatusIcon tone="warning" />
          <span className="font-medium">Next {data.upcoming_months} months:</span>
          {data.upcoming.length === 0 ? (
            <span className="text-text-muted">no support ends</span>
          ) : (
            data.upcoming.map((v, n) => (
              <span key={`${v.product_id}:${v.version}`}>
                {versionName(v)} on <Where v={v} /> ends{' '}
                <span className="font-mono tabular-nums">{formatDate(v.support_end_date)}</span>
                {n < data.upcoming.length - 1 && ','}
              </span>
            ))
          )}
        </p>
        <p className="flex flex-wrap items-center gap-x-2 text-text-muted">
          <StatusIcon tone="neutral" />
          <span>No support dates:</span>
          <span>{data.no_date.length === 0 ? 'none' : data.no_date.map(versionName).join(', ')}</span>
        </p>
        {data.ended.length > 0 && <p className="text-text-muted">Bars scaled to {data.scale_months} months</p>}
      </div>
    </Panel>
  )
}

// --- Completed work by month ---

const WORK_ORDER: WorkMixEntry['work_type'][] = ['unplanned', 'maintenance', 'feature', 'unspecified']

export function CompletedWorkPanel({ data }: { data: WorkByMonth }) {
  const { label } = useLabels()
  const name = (t: WorkMixEntry['work_type']) => (t === 'unspecified' ? 'Not set' : label('JiraWorkType', t))
  const max = Math.max(1, ...data.months.map((m) => m.ticket_count))
  const used = WORK_ORDER.filter((t) => data.months.some((m) => m.work_mix.some((e) => e.work_type === t && e.count > 0)))
  const range = formatMonthRange(data.first_month, data.last_month)
  return (
    <Panel
      id="home-work"
      title="Completed work by month"
      tip={TOOLTIPS.homeWork}
      aside={
        <>
          <span className="font-mono tabular-nums">{data.ticket_count}</span> {data.ticket_count === 1 ? 'ticket' : 'tickets'}{' '}
          resolved {range}, each counted once
        </>
      }
    >
      {data.ticket_count === 0 ? (
        <p className="text-sm text-text-muted">
          No tickets resolved {range}. <Link className="text-primary hover:underline" to="/jira">Import from Jira</Link>
        </p>
      ) : (
        <>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-muted" aria-label="Work types">
            {used.map((t) => (
              <li key={t} className="inline-flex items-center gap-1.5">
                <span aria-hidden className={cn('size-2.5 rounded-sm', WORK_FILL[t])} />
                {name(t)}
              </li>
            ))}
          </ul>
          <ol className="grid h-40 grid-cols-12 items-end gap-1.5 border-b border-border-strong sm:gap-2">
            {data.months.map((m) => {
              const parts = WORK_ORDER.map((t) => m.work_mix.find((e) => e.work_type === t)).filter(
                (e): e is WorkMixEntry => !!e && e.count > 0,
              )
              const text = parts.map((e) => `${e.count} ${name(e.work_type).toLowerCase()}`).join(', ')
              return (
                <li
                  key={m.month}
                  className="flex h-full flex-col justify-end gap-0.5"
                  aria-label={`${formatMonth(m.month, { long: true })}: ${plural(m.ticket_count, 'ticket')}${text ? ` (${text})` : ''}`}
                >
                  <span aria-hidden className="text-center font-mono text-xs tabular-nums">
                    {m.ticket_count}
                  </span>
                  <span aria-hidden className="flex flex-col overflow-hidden rounded-t-sm" style={{ height: `${(m.ticket_count / max) * 85}%` }}>
                    {parts.map((e) => (
                      <span key={e.work_type} className={WORK_FILL[e.work_type]} style={{ flexGrow: e.count }} />
                    ))}
                  </span>
                </li>
              )
            })}
          </ol>
          <div aria-hidden className="-mt-2 grid grid-cols-12 gap-1.5 text-center font-mono text-xs text-text-muted sm:gap-2">
            {data.months.map((m) => (
              <span key={m.month}>{formatMonth(m.month)}</span>
            ))}
          </div>
          <dl className="grid grid-cols-2 gap-3 border-t pt-3 text-xs sm:grid-cols-4">
            {data.quarters.map((q) => (
              <div key={q.first_month}>
                <dt className="text-text-muted">{formatMonthRange(q.first_month, q.last_month)} unplanned</dt>
                <dd>
                  <span className="font-mono text-base font-semibold tabular-nums">{q.unplanned_percent}%</span>{' '}
                  <span className="text-text-muted">
                    <span className="font-mono tabular-nums">{q.unplanned_count}</span> of{' '}
                    <span className="font-mono tabular-nums">{q.ticket_count}</span>
                  </span>
                </dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </Panel>
  )
}

// --- Status by service, Platforms most at risk ---

const BANDS: [SupportEndsBand, keyof ReportRollup][] = [
  ['red', 'red_count'],
  ['amber', 'amber_count'],
  ['green', 'green_count'],
  ['gray', 'gray_count'],
]
const BAND_FILL: Record<SupportEndsBand, string> = {
  red: 'bg-error',
  amber: 'bg-warning',
  green: 'bg-success',
  gray: 'bg-neutral/40',
}

/** "2 EOL (PostgreSQL 9.0, Python 3.9), oldest ended 2015-10-08  1 Unknown". */
function SoftwareFacts({ row }: { row: HomeRecordRow }) {
  const { label } = useLabels()
  const parts = BANDS.filter(([, k]) => row.software[k] > 0)
  if (parts.length === 0) return <span className="text-text-muted">No software</span>
  return (
    <>
      {parts.map(([band, k]) => (
        <span key={band} className="flex items-start gap-1">
          <StatusIcon tone={BAND_TONE[band]} className="mt-0.5" />
          <span>
            <span className="font-mono tabular-nums">{row.software[k]}</span> {label('SupportEndsBand', band)}
            {band === 'red' && row.eol_versions.length > 0 && (
              <span className="text-text-muted"> ({row.eol_versions.join(', ')})</span>
            )}
            {band === 'red' && row.oldest_end_date && (
              <span className="text-text-muted">
                , oldest ended <span className="font-mono tabular-nums">{row.oldest_end_date}</span>
              </span>
            )}
          </span>
        </span>
      ))}
    </>
  )
}

/** The software counts as one stacked bar; its accessible name carries the counts. */
function SoftwareBar({ rollup }: { rollup: ReportRollup }) {
  const { label } = useLabels()
  const parts = BANDS.filter(([, k]) => rollup[k] > 0)
  if (parts.length === 0) return null
  return (
    <span
      role="img"
      aria-label={`Software: ${parts.map(([b, k]) => `${rollup[k]} ${label('SupportEndsBand', b)}`).join(', ')}`}
      className="flex h-3.5 gap-0.5 overflow-hidden rounded-sm"
    >
      {parts.map(([band, k]) => (
        <span key={band} className={BAND_FILL[band]} style={{ flexGrow: rollup[k] }} />
      ))}
    </span>
  )
}

function topLink(shown: number, total: number, page: string) {
  return total > shown ? `Top ${shown} of ${total}, all on ${page}` : `All ${total} shown`
}

export function ServicesPanel({ rows, total, team_id }: { rows: HomeRecordRow[]; total: number; team_id: string }) {
  return (
    <Panel
      id="home-services"
      title="Status by service"
      tip={TOOLTIPS.homeServices}
      aside={
        total > 0 && (
          <Link className="text-primary hover:underline" to={listHref('services', { team_id })}>
            {topLink(rows.length, total, 'Services')}
          </Link>
        )
      }
    >
      {rows.length === 0 ? (
        <p className="text-sm text-text-muted">No services.</p>
      ) : (
        <ul className="flex flex-col gap-4">
          {rows.map((r) => (
            <li key={r.record_id} className="flex flex-col gap-1.5">
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <NameLink className="font-medium" to={itemHref('service', r.record_id)}>
                  {r.display_name}
                </NameLink>
                <span className="shrink-0 text-xs text-text-muted">
                  {plural(r.product_count, 'product')}, {plural(r.instance_count, 'instance')}
                </span>
              </div>
              <SoftwareBar rollup={r.software} />
              <div className="flex flex-col gap-0.5 text-xs">
                <SoftwareFacts row={r} />
                <span className="pl-4 text-text-muted">
                  <span className="font-mono tabular-nums">{r.ticket_count}</span>{' '}
                  {r.ticket_count === 1 ? 'ticket' : 'tickets'},{' '}
                  <span className="font-mono tabular-nums">{r.unplanned_count}</span> unplanned
                </span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-3 text-left text-xs font-medium text-text-muted @max-xl:px-2'
const TD = 'h-10 truncate border-t px-3 @max-xl:px-2'
// Below 36rem the Team column hides to fit (DESIGN §4); a note under the table says so.
const TEAM = '@max-xl:hidden'

export function PlatformsPanel({ rows, total, team_id }: { rows: HomeRecordRow[]; total: number; team_id: string }) {
  const { label } = useLabels()
  return (
    <Panel
      id="home-platforms"
      title="Platforms most at risk"
      tip={TOOLTIPS.homePlatforms}
      className="p-0 pt-4 [&>div:first-child]:px-4"
      aside={
        total > 0 && (
          <Link className="text-primary hover:underline" to={listHref('platforms', { team_id })}>
            {topLink(rows.length, total, 'Platforms')}
          </Link>
        )
      }
    >
      {rows.length === 0 ? (
        <p className="px-4 pb-4 text-sm text-text-muted">No platforms.</p>
      ) : (
        <div className="@container">
        <table className="w-full table-fixed text-[13px]">
          <colgroup>
            <col className="w-[22%] @max-xl:w-[26%]" />
            <col className={cn('w-[14%]', TEAM)} />
            <col className="w-[22%] @max-xl:w-[35%]" />
            <col />
            <col className="w-[13%] @max-xl:w-[15%]" />
          </colgroup>
          <thead>
            <tr>
              <th scope="col" className={TH}>
                Platform
              </th>
              <th scope="col" className={cn(TH, TEAM)}>
                Team
              </th>
              <th scope="col" className={TH}>
                <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
              </th>
              <th scope="col" className={TH}>
                <ColumnHeader tip={TOOLTIPS.software}>Software</ColumnHeader>
              </th>
              <th scope="col" className={cn(TH, 'text-right')}>
                <ColumnHeader tip={TOOLTIPS.homeWork}>Tickets</ColumnHeader>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const band = label('SupportEndsBand', r.support_ends_band)
              const eol = r.software.red_count
              const software =
                eol > 0
                  ? `${eol} EOL: ${r.eol_versions.join(', ')}`
                  : BANDS.filter(([, k]) => r.software[k] > 0)
                      .map(([b, k]) => `${r.software[k]} ${label('SupportEndsBand', b)}`)
                      .join(', ') || 'No software'
              return (
                <tr key={r.record_id} className="hover:bg-surface-muted">
                  <th scope="row" className={cn(TD, 'text-left font-medium')}>
                    <NameLink to={itemHref('platform', r.record_id)}>{r.display_name}</NameLink>
                    <span className="sr-only @xl:hidden">Team: {r.team_name}</span>
                  </th>
                  <td className={cn(TD, 'text-text-muted', TEAM)}>
                    <CellTip text={r.team_name}>{r.team_name}</CellTip>
                  </td>
                  <td className={TD}>
                    <span className="inline-flex items-center gap-1.5" aria-label={`Support ends: ${band} ${formatDate(r.earliest_support_end_date)}`}>
                      <BandIcon band={r.support_ends_band} />
                      <span aria-hidden className="font-medium">
                        {band}
                      </span>
                      <span aria-hidden className="font-mono text-xs text-text-muted tabular-nums">
                        {r.earliest_support_end_date ?? 'No date'}
                      </span>
                    </span>
                  </td>
                  <td className={TD}>
                    <CellTip text={software}>
                      {eol > 0 ? (
                        <>
                          <StatusText tone="error" className="mr-1.5">
                            <span className="font-mono tabular-nums">{eol}</span> EOL
                          </StatusText>
                          <span className="text-text-muted">{r.eol_versions.join(', ')}</span>
                        </>
                      ) : (
                        <span className="text-text-muted">{software}</span>
                      )}
                    </CellTip>
                  </td>
                  <td className={cn(TD, 'text-right font-mono tabular-nums')}>
                    <span aria-label={`${plural(r.ticket_count, 'ticket')}, ${r.unplanned_count} unplanned`}>
                      {r.ticket_count} ({r.unplanned_count})
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <p className="hidden border-t px-2 py-2 text-xs text-text-muted @max-xl:block">Team hidden to fit; open a platform for its team.</p>
        </div>
      )}
    </Panel>
  )
}
