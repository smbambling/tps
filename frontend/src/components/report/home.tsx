import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type {
  DataGaps,
  HomeHeadline,
  RiskRow,
  TeamRecordRef,
  TeamRow,
  UnplannedWork,
  WorkByMonth,
  WorkQuarter,
  CustomerFacingExposure,
  ExposureRow,
  ExposureVersion,
  HomeSummary,
  ReportRollup,
  SummaryStatus,
  SupportEndsBand,
  WorkMixEntry,
} from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { formatMonth, formatMonthRange, plural } from '@/lib/format'
import { itemHref, listHref, MISSING_DATA, prioritiesHref, recordEditHref, workHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { ColumnHeader } from './badges'
import { StatusIcon } from './Status'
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

// --- Unplanned work and By team (D-53) ---

const groupRange = (g: WorkQuarter) => formatMonthRange(g.first_month, g.last_month)

/** "29% 5 of 17 tickets", or "No tickets" for a group with none. */
function shareText(g: WorkQuarter): string {
  return g.ticket_count === 0 ? 'No tickets' : `${g.unplanned_percent}% (${g.unplanned_count} of ${g.ticket_count})`
}

/** The unplanned share of the latest three-month group, with the group before; one link to
 *  Completed work for the team. */
export function UnplannedWorkPanel({ data, team_id }: { data: UnplannedWork; team_id: string }) {
  const { latest, previous } = data
  return (
    <Panel id="home-unplanned" title="Unplanned work" tip={TOOLTIPS.unplannedWork} className="lg:h-full">
      {latest.ticket_count === 0 && previous.ticket_count === 0 ? (
        <p className="text-sm text-text-muted">
          No tickets resolved {formatMonthRange(previous.first_month, latest.last_month)}.{' '}
          <Link className="text-primary hover:underline" to="/jira">
            Import from Jira
          </Link>
        </p>
      ) : (
        <Link
          to={workHref(team_id)}
          aria-label={`Unplanned work, ${groupRange(latest)}: ${shareText(latest)}. ${groupRange(previous)}: ${shareText(previous)}. Completed work`}
          className="group flex flex-col gap-1.5"
        >
          {latest.ticket_count === 0 ? (
            <span className="text-sm text-text-muted">No tickets resolved {groupRange(latest)}</span>
          ) : (
            <span className="flex flex-wrap items-baseline gap-x-2">
              <span className="font-mono text-2xl font-semibold tabular-nums">{latest.unplanned_percent}%</span>
              <span className="text-[13px] text-text-muted">
                <span className="font-mono tabular-nums">{latest.unplanned_count}</span> of{' '}
                <span className="font-mono tabular-nums">{latest.ticket_count}</span> tickets, {groupRange(latest)}
              </span>
            </span>
          )}
          <span className="text-xs text-text-muted">
            {groupRange(previous)}:{' '}
            {previous.ticket_count === 0 ? (
              'no tickets'
            ) : (
              <>
                <span className="font-mono tabular-nums">{previous.unplanned_percent}%</span> (
                <span className="font-mono tabular-nums">{previous.unplanned_count}</span> of{' '}
                <span className="font-mono tabular-nums">{previous.ticket_count}</span>)
              </>
            )}
          </span>
          <span className="text-xs text-primary group-hover:underline">Completed work</span>
        </Link>
      )}
    </Panel>
  )
}

/** A count in its band's tone (EOL, Ends soon), zeros muted. */
function BandCount({ n, band }: { n: number; band: SupportEndsBand }) {
  return (
    <span className={cn('font-mono tabular-nums', n === 0 ? 'text-text-muted' : RISK_TEXT[band])}>{n}</span>
  )
}

/** "irrd-sjc and irrd.sea", each a link to the record's Details tab; past 5, "and N more". */
function RecordLinks({ records }: { records: TeamRecordRef[] }) {
  const shown = records.slice(0, UNASSIGNED_SHOWN)
  const more = records.length - shown.length
  return (
    <>
      {shown.map((r, i) => (
        <span key={`${r.kind}:${r.record_id}`}>
          {i > 0 && (i === shown.length - 1 && more === 0 ? ' and ' : ', ')}
          <Link className="text-primary hover:underline" to={recordEditHref(r.kind, r.record_id)}>
            {r.display_name}
          </Link>
        </span>
      ))}
      {more > 0 && ` and ${more} more`}
    </>
  )
}

const UNASSIGNED_SHOWN = 5

/** Per team: records, records EOL and Ends soon, the latest group's unplanned share. Each team
 *  opens Priorities for it; Unassigned names its records under the table. */
export function ByTeamPanel({ rows, team_id }: { rows: TeamRow[]; team_id: string }) {
  if (rows.length === 0) return null
  const range = groupRange(rows[0].work)
  const unassigned = rows.find((r) => r.records.length > 0)
  return (
    <Panel
      id="home-teams"
      title="By team"
      tip={TOOLTIPS.byTeam}
      aside={team_id ? undefined : plural(rows.length, 'team')}
    >
      <div className="@container">
        <table className="w-full table-fixed text-[13px]">
          <thead>
            <tr>
              <th scope="col" className={cn(TH, 'w-[32%]')}>
                Team
              </th>
              <th scope="col" className={cn(TH, 'text-right')}>
                Records
              </th>
              <th scope="col" className={cn(TH, 'text-right')}>
                <span className="inline-flex items-center gap-1.5">
                  <StatusIcon tone="error" />
                  EOL
                </span>
              </th>
              <th scope="col" className={cn(TH, 'text-right')}>
                <span className="inline-flex items-center gap-1.5">
                  <StatusIcon tone="warning" />
                  Ends soon
                </span>
              </th>
              <th scope="col" className={cn(TH, 'w-[28%] text-right')}>
                Unplanned, {range}
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.team_id}>
                <th scope="row" className={cn(TD, 'text-left font-medium')}>
                  <Link
                    to={prioritiesHref(r.team_id)}
                    className="hover:underline"
                    aria-label={`${r.display_name}: ${plural(r.record_count, 'record')}, ${r.eol_count} EOL, ${r.ends_soon_count} Ends soon. Priorities`}
                    title={r.display_name}
                  >
                    {r.display_name}
                  </Link>
                </th>
                <td className={cn(TD, 'text-right font-mono tabular-nums')}>
                  <span aria-label={`${plural(r.platform_count, 'platform')}, ${plural(r.service_count, 'service')}`}>
                    {r.record_count}
                  </span>
                </td>
                <td className={cn(TD, 'text-right')}>
                  <BandCount n={r.eol_count} band="red" />
                </td>
                <td className={cn(TD, 'text-right')}>
                  <BandCount n={r.ends_soon_count} band="amber" />
                </td>
                <td className={cn(TD, 'text-right')}>
                  {r.work.ticket_count === 0 ? (
                    <span className="text-text-muted">No tickets</span>
                  ) : (
                    <>
                      <span className="font-mono tabular-nums">{r.work.unplanned_percent}%</span>{' '}
                      <span className="font-mono text-text-muted tabular-nums">
                        {r.work.unplanned_count} of {r.work.ticket_count}
                      </span>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {unassigned && (
        <p className="text-xs text-text-muted">
          Unassigned: <RecordLinks records={unassigned.records} />{' '}
          {unassigned.records.length === 1
            ? "has no owning team. Set one on the record's Details tab."
            : "have no owning team. Set one on each record's Details tab."}
        </p>
      )}
    </Panel>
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

// --- Customer-facing exposure (D-53) ---

const BANDS: [SupportEndsBand, keyof ReportRollup][] = [
  ['red', 'red_count'],
  ['amber', 'amber_count'],
  ['gray', 'gray_count'],
  ['green', 'green_count'],
]

/** "PostgreSQL 9.0 ended 2015-10-08" or "nginx 1.20, no date". */
function versionText(v: ExposureVersion, past: boolean) {
  if (!v.support_end_date) return `${v.name}, no date`
  return `${v.name} ${past ? 'ended' : 'ends'} ${v.support_end_date}`
}

/** The service's own status: its band and the products in it; the versions in the hover. */
function OwnSoftware({ row }: { row: ExposureRow }) {
  const { label } = useLabels()
  if (row.versions.length === 0) return <span className="text-text-muted">No software</span>
  const n = row.software[BANDS.find(([b]) => b === row.support_ends_band)![1]]
  const band = label('SupportEndsBand', row.support_ends_band)
  const hover = BANDS.map(([b]) => {
    const vs = row.versions.filter((v) => v.support_ends_band === b)
    return vs.length ? `${label('SupportEndsBand', b)}: ${vs.map((v) => versionText(v, b === 'red')).join(', ')}.` : ''
  })
    .filter(Boolean)
    .join(' ')
  return (
    <CellTip inline text={hover} className={cn('inline-flex items-center gap-1.5 whitespace-nowrap', RISK_TEXT[row.support_ends_band])}>
      <StatusIcon tone={BAND_TONE[row.support_ends_band]} />
      <span className="font-mono tabular-nums">{n}</span> {band}
    </CellTip>
  )
}

/** "2 of 2 EOL": hosts whose own software is past end, never added to the service's status. */
function HostPlatforms({ row }: { row: ExposureRow }) {
  if (row.hosts.length === 0) return <span className="text-text-muted">No instances</span>
  const past = row.host_past_end_count
  const hover = row.hosts
    .map((h) =>
      h.past_end.length
        ? `${h.display_name}: ${h.past_end.map((v) => versionText(v, true)).join(', ')}.`
        : `${h.display_name}: nothing past end.`,
    )
    .join(' ')
  return (
    <CellTip
      inline
      text={hover}
      className={cn('inline-flex items-center gap-1.5 whitespace-nowrap', past > 0 ? RISK_TEXT.red : 'text-text-muted')}
    >
      {past > 0 && <StatusIcon tone="error" />}
      <span className="font-mono tabular-nums">{past}</span> of <span className="font-mono tabular-nums">{row.hosts.length}</span>{' '}
      EOL
    </CellTip>
  )
}

/** Services marked customer-facing: own software beside host platforms, never combined (D-50, D-53). */
export function CustomerFacingPanel({ data, team_id }: { data: CustomerFacingExposure; team_id: string }) {
  const { label } = useLabels()
  const services = listHref('services', { team_id })
  return (
    <Panel
      id="home-customer-facing"
      title="Customer-facing exposure"
      tip={TOOLTIPS.customerFacing}
      aside={data.rows.length > 0 && `${data.rows.length} of ${plural(data.service_count, 'service')}`}
    >
      {data.rows.length === 0 ? (
        <p className="text-sm text-text-muted">
          No service is marked customer-facing
          {data.not_assessed_count > 0 && (
            <>
              ; <span className="font-mono tabular-nums">{data.not_assessed_count}</span> of{' '}
              {plural(data.service_count, 'service')} {data.not_assessed_count === 1 ? 'is' : 'are'} Not assessed
            </>
          )}
          . Set it on each service's Details tab.{' '}
          <Link className="text-primary hover:underline" to={services}>
            Open Services
          </Link>
        </p>
      ) : (
        <div className="@container">
          <table className="w-full table-fixed text-[13px]">
            <thead>
              <tr>
                <th scope="col" className={cn(TH, 'w-[40%]')}>
                  Service
                </th>
                <th scope="col" className={TH}>
                  Own software
                </th>
                <th scope="col" className={TH}>
                  <ColumnHeader tip={TOOLTIPS.customerFacingHosts}>Host platforms</ColumnHeader>
                </th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r) => (
                <tr key={r.service_id}>
                  <th scope="row" className={cn(TD, 'text-left font-normal')}>
                    <span className="flex min-w-0 items-baseline gap-2">
                      <NameLink className="font-medium" to={itemHref('service', r.service_id)}>
                        {r.display_name}
                      </NameLink>
                      <span className="shrink-0 text-xs text-text-muted">
                        {label('BusinessCriticality', r.business_criticality)}
                      </span>
                    </span>
                  </th>
                  <td className={TD}>
                    <OwnSoftware row={r} />
                  </td>
                  <td className={TD}>
                    <HostPlatforms row={r} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-3 text-left text-xs font-medium text-text-muted @max-xl:px-2'
const TD = 'h-10 truncate border-t px-3 @max-xl:px-2'
