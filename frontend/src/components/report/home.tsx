import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type {
  DataGaps,
  MatrixBand,
  RiskCell,
  RiskRow,
  TeamRecordRef,
  TeamRow,
  UnplannedWork,
  WorkByMonth,
  WorkQuarter,
  CustomerFacingExposure,
  CveCounts,
  ExposureRow,
  ReportRollup,
  SupportEndsBand,
  WorkMixEntry,
} from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { formatDate, formatMonth, formatMonthRange, plural } from '@/lib/format'
import { kindSplit } from '@/lib/kinds'
import {
  itemHref,
  listHref,
  MISSING_DATA,
  prioritiesHref,
  recordEditHref,
  vulnerabilitiesHref,
  workHref,
} from '@/lib/routes'
import { cn } from '@/lib/utils'

import { ColumnHeader } from './badges'
import { StatusIcon } from './Status'
import { BAND_TONE, WORK_FILL } from './statusTone'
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
  tipNote,
  aside,
  children,
  className,
}: {
  id: string
  title: string
  /** D-92 §1: the read date of the one source the panel is built on, in its heading's hover. */
  tipNote?: string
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
          {tip ? (
            <ColumnHeader tip={tip} note={tipNote}>
              {title}
            </ColumnHeader>
          ) : (
            title
          )}
          {count !== undefined && <span className="ml-2 font-mono text-text-muted tabular-nums">{count}</span>}
        </h2>
        {aside && <div className="text-xs text-text-muted">{aside}</div>}
      </div>
      {children}
    </section>
  )
}

// --- Unplanned work and By team (D-53) ---

const groupRange = (g: WorkQuarter) => formatMonthRange(g.first_month, g.last_month)

/** D-92 §1: the hover line of the panels built on the Jira import; undefined before the data loads. */
function jiraNote(read: string | null | undefined): string | undefined {
  if (read === undefined) return undefined
  return read ? `Jira imported ${formatDate(read)}.` : 'Jira not imported yet.'
}

/** "29% 5 of 17 tickets", or "No tickets" for a group with none. */
function shareText(g: WorkQuarter): string {
  return g.ticket_count === 0 ? 'No tickets' : `${g.unplanned_percent}% (${g.unplanned_count} of ${g.ticket_count})`
}

/** The unplanned share of the latest three-month group, with the group before; one link to
 *  Completed work for the team. */
export function UnplannedWorkPanel({
  data,
  team_id,
  jiraRead,
}: {
  data: UnplannedWork
  team_id: string
  /** D-92 §1: the latest Jira import (null: none yet). */
  jiraRead?: string | null
}) {
  const { latest, previous } = data
  return (
    <Panel
      id="home-unplanned"
      title="Unplanned work"
      tip={TOOLTIPS.unplannedWork}
      tipNote={jiraNote(jiraRead)}
      className="lg:h-full"
    >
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
export function ByTeamPanel({
  rows,
  team_id,
  jiraRead,
}: {
  rows: TeamRow[]
  team_id: string
  /** D-92 §1: the latest Jira import, in the Unplanned head's hover. */
  jiraRead?: string | null
}) {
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
              <th scope="col" className={cn(TH_COMPACT, 'w-[32%]')}>
                Team
              </th>
              <th scope="col" className={cn(TH_COMPACT, 'text-right')}>
                Records
              </th>
              <th scope="col" className={cn(TH_COMPACT, 'text-right')}>
                EOL
              </th>
              <th scope="col" className={cn(TH_COMPACT, 'text-right')}>
                Ends soon
              </th>
              <th scope="col" className={cn(TH_COMPACT, 'w-[28%] text-right')}>
                {/* D-91 §1: the window moves into the hover. */}
                <CellTip inline text={[`Unplanned share of tickets resolved ${range}.`, jiraNote(jiraRead)].filter(Boolean).join(' ')}>
                  Unplanned
                </CellTip>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.team_id}>
                <th scope="row" className={cn(TD_COMPACT, 'text-left font-medium')}>
                  <Link
                    to={prioritiesHref(r.team_id)}
                    className="hover:underline"
                    aria-label={`${r.display_name}: ${plural(r.record_count, 'record')}, ${r.eol_count} EOL, ${r.ends_soon_count} Ends soon. Priorities`}
                    title={r.display_name}
                  >
                    {r.display_name}
                  </Link>
                </th>
                <td className={cn(TD_COMPACT, 'text-right font-mono tabular-nums')}>
                  <span aria-label={kindSplit(r)} title={kindSplit(r)}>
                    {r.record_count}
                  </span>
                </td>
                <td className={cn(TD_COMPACT, 'text-right')}>
                  <BandCount n={r.eol_count} band="red" />
                </td>
                <td className={cn(TD_COMPACT, 'text-right')}>
                  <BandCount n={r.ends_soon_count} band="amber" />
                </td>
                <td className={cn(TD_COMPACT, 'text-right')}>
                  {r.work.ticket_count === 0 ? (
                    <span className="text-text-muted">No tickets</span>
                  ) : (
                    <>
                      <span className="font-mono tabular-nums">{r.work.unplanned_percent}%</span>{' '}
                      <span className="ml-1 font-mono text-text-muted tabular-nums">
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
 *  holding them (Platforms when any platform has it), filtered to the criticality, band and team.
 *  D-98: shaded as a risk matrix from the backend's `matrix_band` (columns rising to EOL). */
export function RiskByCriticalityPanel({ rows, team_id }: { rows: RiskRow[]; team_id: string }) {
  const { label } = useLabels()
  const bands = rows[0]?.cells.map((c) => c.band) ?? []
  const unassessed = rows.find((r) => r.business_criticality === 'not_assessed')
  return (
    <Panel id="home-risk" title="Risk by criticality" tip={TOOLTIPS.riskByCriticality} aside="Records by support ends">
      {/* @container (M69): the narrow padding applies here too; band heads wrap between words. */}
      <div className="@container">
        <table className="w-full table-fixed text-[13px]">
          <thead>
            <tr>
              <th scope="col" className={cn(TH_COMPACT, 'w-[24%]')}>
                Criticality
              </th>
              {bands.map((b) => (
                <th key={b} scope="col" className={cn(TH_COMPACT, 'text-center leading-tight whitespace-normal')}>
                  {label('SupportEndsBand', b)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const crit = label('BusinessCriticality', r.business_criticality)
              return (
                <tr key={r.business_criticality}>
                  <th scope="row" className={cn(TD_COMPACT, 'text-left font-medium')}>
                    {crit}
                  </th>
                  {r.cells.map((c) => (
                    <td
                      key={c.band}
                      className={cn(TD_COMPACT, 'border-l-2 border-l-surface text-center font-mono tabular-nums', matrixCell(c).td)}
                    >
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
                          className={cn('hover:underline', matrixCell(c).count)}
                          aria-label={`${c.count} ${crit} ${label('SupportEndsBand', c.band)}: ${kindSplit(c)}`}
                          title={kindSplit(c)}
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
      </div>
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

/** D-98 (10F): a cell with records in moderate, high or extreme fills with the band's colour;
 *  low cells and empty ones keep its tint, so only a strong colour says "look here". Not
 *  assessed (no band) keeps the plain look: EOL and Ends soon counts in their tone. */
function matrixCell(c: RiskCell): { td: string; count: string } {
  if (!c.matrix_band) return { td: '', count: RISK_TEXT[c.band] }
  if (c.count > 0 && c.matrix_band !== 'low') {
    return {
      td: MATRIX_FILL[c.matrix_band],
      count: cn('font-semibold', c.matrix_band === 'extreme' ? 'text-mark-on-extreme' : 'text-mark-on'),
    }
  }
  return { td: MATRIX_TINT[c.matrix_band], count: 'text-text' }
}

const MATRIX_FILL: Record<MatrixBand, string> = {
  low: 'bg-mark-low',
  moderate: 'bg-mark-moderate',
  high: 'bg-mark-high',
  extreme: 'bg-mark-extreme',
}
const MATRIX_TINT: Record<MatrixBand, string> = {
  low: 'bg-mark-low-subtle',
  moderate: 'bg-mark-moderate-subtle',
  high: 'bg-mark-high-subtle',
  extreme: 'bg-mark-extreme-subtle',
}

/** EOL and Ends soon counts in their tone (with the band's shape in the column head). */
const RISK_TEXT: Record<SupportEndsBand, string> = {
  red: 'font-semibold text-error',
  amber: 'font-semibold text-warning',
  green: 'text-text',
  gray: 'text-text',
  open: 'text-text',
}

// --- Priorities: data gaps line (D-53) ---

/** One muted line with Missing data's counts for the team, a link to Missing data; hidden at 0. */
export function DataGapsLine({ gaps }: { gaps: DataGaps }) {
  const unchecked = gaps.vulnerabilities_not_checked ?? 0
  if (gaps.total === 0 && unchecked === 0) return null
  const parts = [
    gaps.support_dates > 0 && `${plural(gaps.support_dates, 'version')} without support dates`,
    gaps.criticality > 0 && `${plural(gaps.criticality, 'record')} with criticality Not assessed`,
    gaps.other_dimensions > 0 && `${plural(gaps.other_dimensions, 'critical record')} with other assessment gaps`,
    gaps.jira_component > 0 && `${plural(gaps.jira_component, 'record')} with no Jira component`,
    (gaps.base_image_distro ?? 0) > 0 && `${plural(gaps.base_image_distro ?? 0, 'base image')} with no known distro`,
  ].filter((p): p is string => !!p)
  return (
    <div className="flex flex-wrap items-start gap-x-2 gap-y-1 rounded-lg border bg-surface-muted px-4 py-2.5 text-[13px] leading-5">
      <span className="flex h-5 items-center">
        <StatusIcon tone="neutral" />
      </span>
      <span className="min-w-[16rem] flex-1">
        {gaps.total > 0 && (
          <>
            <span className="font-mono font-semibold tabular-nums">{gaps.total}</span> data{' '}
            {gaps.total === 1 ? 'gap weakens' : 'gaps weaken'} this page: {parts.join(', ')}.
          </>
        )}
        {/* D-91 §4: not a Missing data gap; it opens Not checked on the Vulnerabilities page. */}
        {unchecked > 0 && (
          <>
            {gaps.total > 0 && ' '}
            <Link to={vulnerabilitiesHref('', '#not-checked')} className="text-primary hover:underline">
              <span className="font-mono tabular-nums">{unchecked}</span> {unchecked === 1 ? 'product' : 'products'} not checked
              for vulnerabilities
            </Link>
            .
          </>
        )}
      </span>
      {gaps.total > 0 && (
        <Link to={MISSING_DATA} className="ml-auto text-primary hover:underline">
          Fix on Missing data
        </Link>
      )}
    </div>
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
  ['open', 'open_count'],
  ['green', 'green_count'],
]


/** Service software's support: the worst band of what the service's instances run and the
 *  versions in it; all the versions in the hover. No end yet as the worst band (supported, no
 *  date announced, D-79) is no finding: muted text, "No end yet 1" with the word in the shape's
 *  place, kept at every width, so it reads as a note beside the findings; the hover stays. */
function ServiceSoftware({ row }: { row: ExposureRow }) {
  const { label } = useLabels()
  if (row.versions.length === 0) return <span className="text-text-muted">No software</span>
  const n = row.software[BANDS.find(([b]) => b === row.support_ends_band)![1]]
  const band = label('SupportEndsBand', row.support_ends_band)
  const quiet = row.support_ends_band === 'open'
  const hover = BANDS.map(([b]) => {
    const vs = row.versions.filter((v) => v.support_ends_band === b)
    return vs.length ? `${label('SupportEndsBand', b)}: ${vs.map((v) => v.text).join(', ')}.` : ''
  })
    .filter(Boolean)
    .join(' ')
  return (
    <CellTip inline text={hover} className={cn(
        'inline-flex flex-wrap items-center gap-x-1.5 whitespace-normal',
        quiet ? 'text-text-muted' : RISK_TEXT[row.support_ends_band],
      )}
    >
      {quiet ? (
        // The word stands where the other rows' shape is, the count after it.
        <>
          <span>{band}</span> <span className="font-mono tabular-nums">{n}</span>
        </>
      ) : (
        <>
          <StatusIcon tone={BAND_TONE[row.support_ends_band]} />
          <span className="font-mono tabular-nums">{n}</span> <span className={EXPOSURE_WORD}>{band}</span>
        </>
      )}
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
        ? `${h.display_name}: ${h.past_end.map((v) => v.text).join(', ')}.`
        : `${h.display_name}: nothing past end.`,
    )
    .join(' ')
  return (
    <CellTip
      inline
      text={hover}
      className={cn('inline-flex flex-wrap items-center gap-x-1.5 whitespace-normal', past > 0 ? RISK_TEXT.red : 'text-text-muted')}
    >
      {past > 0 && <StatusIcon tone="error" />}
      <span className="font-mono tabular-nums">{past}</span> of <span className="font-mono tabular-nums">{row.hosts.length}</span>{' '}
      <span className={EXPOSURE_WORD}>EOL</span>
    </CellTip>
  )
}

/** Fit (D-91 §1): in a half-width exposure panel the band word leaves the cell; shape, count and hover stay. */
const EXPOSURE_WORD = '@max-2xl:sr-only'

/** Up to five IDs, then "and N more". */
function someIds(ids: string[]): string {
  const shown = ids.slice(0, 5).join(', ')
  return ids.length > 5 ? `${shown} and ${ids.length - 5} more` : shown
}

/** D-92 §2: products here whose last read failed, as the Vulnerabilities page's Failed says it. */
function failedNote(counts: CveCounts): string | false {
  const failed = counts.failed ?? []
  if (failed.length === 0) return false
  return failed
    .map(
      (f) =>
        `${f.display_name}: last read failed${f.message ? ` (${f.message})` : ''}${
          f.kept_from ? `, kept from the read of ${formatDate(f.kept_from)}` : ', never read'
        }.`,
    )
    .join(' ')
}

/** D-91 §3: the backend's counts of CVEs In NVD's range here, each a link to the Vulnerabilities
 *  page filtered to them; Can't tell and the read date in the hover, and (D-95) the backend's
 *  sentence naming a service's operating systems left out. Nothing is counted here. */
export function CveCell({
  counts,
  whose,
  wrap = false,
  exploitedWord,
}: {
  counts: CveCounts | null | undefined
  whose: string
  /** Where to focus (D-91 §4): "N not checked" may wrap under the count in a multi-line row. */
  wrap?: boolean
  /** Where to focus: "exploited" after the count, with the class that moves it to screen-reader text when narrow. */
  exploitedWord?: string
}) {
  if (!counts) return <span className="text-text-muted">—</span>
  const page = vulnerabilitiesHref(counts.where)
  const unchecked = counts.not_checked > 0 && (
    <Link
      to={vulnerabilitiesHref(counts.where, '#not-checked')}
      className="inline-flex items-center gap-1 whitespace-nowrap text-xs text-text-muted hover:underline"
      aria-label={`${counts.not_checked} not checked: ${counts.not_checked_names.join(', ')} not mapped to NVD`}
    >
      {/* Fit (D-91 §3): below 56rem the dashed circle and the count; the words stay for screen readers. */}
      <StatusIcon tone="neutral" className="@4xl:hidden" />
      <span className="font-mono tabular-nums">{counts.not_checked}</span>
      <span className="@max-4xl:sr-only">not checked</span>
    </Link>
  )
  if (counts.status === 'no_software') return <span className="text-text-muted">No software</span>
  if (counts.status === 'not_checked')
    return <span className="inline-flex flex-wrap items-center gap-x-1.5 whitespace-normal">{unchecked}</span>
  if (counts.status === 'not_read')
    return (
      <Link to={page} className="text-text-muted hover:underline" aria-label={`Not read yet: refresh vulnerabilities for ${whose}${failedNote(counts) ? `. ${failedNote(counts)}` : ''}`}>
        Not read yet
      </Link>
    )
  const hover = [
    `${plural(counts.in_range, 'CVE')} in NVD's range on ${whose}${
      counts.exploited > 0 ? `, ${counts.exploited} exploited (${someIds(counts.exploited_ids)})` : ''
    }.`,
    counts.cant_tell > 0 && `Can't tell: ${counts.cant_tell} (${someIds(counts.cant_tell_ids)}).`,
    counts.not_read > 0 && `${plural(counts.not_read, 'product')} not read yet.`,
    counts.read_at && `Vulnerabilities read ${formatDate(counts.read_at)}.`,
    failedNote(counts),
    counts.os_left_out_note,
  ]
    .filter(Boolean)
    .join(' ')
  return (
    <span className={cn('inline-flex items-center gap-x-1.5 whitespace-nowrap', wrap && 'flex-wrap gap-y-0.5')}>
      <Tooltip>
        <TooltipTrigger
          render={<Link to={page} />}
          aria-label={hover}
          className={cn('inline-flex items-center gap-1 whitespace-nowrap hover:underline', counts.in_range === 0 && 'text-text-muted')}
        >
          <span className="font-mono tabular-nums">{counts.in_range}</span>
          {/* Fit: below 56rem the count alone (the header and hover say what it counts). */}
          <span className="@max-4xl:sr-only">in range</span>
          {counts.exploited > 0 && (
            <span className="inline-flex items-center gap-0.5 font-semibold text-warning">
              <StatusIcon tone="warning" />
              <span className="font-mono tabular-nums">{counts.exploited}</span>
              {exploitedWord !== undefined && <span className={exploitedWord}>exploited</span>}
            </span>
          )}
        </TooltipTrigger>
        <TooltipContent className="max-w-sm [overflow-wrap:anywhere]">{hover}</TooltipContent>
      </Tooltip>
      {unchecked}
    </span>
  )
}

const EXPOSURE_SHOWN = 5

/** Services marked customer-facing (or No, D-91 §2): service software beside host platforms, never
 *  combined (D-50, D-53), each with its CVE counts (D-91 §3). `limit` shows the first 5 with
 *  "Show all N". */
export function ExposurePanel({
  id,
  title,
  tip,
  data,
  team_id,
  empty,
  limit = false,
  expanded = false,
  onExpand,
}: {
  id: string
  title: string
  tip: Tip
  data: CustomerFacingExposure
  team_id: string
  /** What the empty panel says before its counts of Not assessed. */
  empty: string
  limit?: boolean
  expanded?: boolean
  onExpand?: (on: boolean) => void
}) {
  const { label } = useLabels()
  const services = listHref('services', { team_id })
  const rows = limit && !expanded ? data.rows.slice(0, EXPOSURE_SHOWN) : data.rows
  return (
    <Panel
      id={id}
      title={title}
      tip={tip}
      aside={data.rows.length > 0 && `${data.rows.length} of ${plural(data.service_count, 'service')}`}
    >
      {data.rows.length === 0 ? (
        <p className="text-sm text-text-muted">
          {empty}
          {data.not_assessed_count > 0 && (
            <>
              ; <span className="font-mono tabular-nums">{data.not_assessed_count}</span> of{' '}
              {plural(data.service_count, 'service')} {data.not_assessed_count === 1 ? 'is' : 'are'} Not assessed
            </>
          )}
          . Set it on each service&apos;s Details tab.{' '}
          <Link className="text-primary hover:underline" to={services}>
            Open Services
          </Link>
        </p>
      ) : (
        <>
          <div className="@container">
            <table className="w-full table-fixed text-[13px]">
              {/* M81 (user): a two-level head; the groups name whose software, the columns what is counted. */}
              <thead>
                <tr>
                  <th scope="col" rowSpan={2} className={cn(TH, 'w-[26%] pb-2 align-bottom')}>
                    Service
                  </th>
                  <th scope="colgroup" colSpan={2} className={cn(GROUP_TH, 'border-r')}>
                    Service software
                  </th>
                  <th scope="colgroup" colSpan={2} className={GROUP_TH}>
                    Host platforms
                  </th>
                </tr>
                <tr>
                  <th scope="col" className={cn(TH, EXPOSURE_TH)}>
                    <ColumnHeader tip={TOOLTIPS.exposureServiceSupport} name="Service software support">
                      Support
                    </ColumnHeader>
                  </th>
                  <th scope="col" className={cn(TH, EXPOSURE_TH, 'border-r')}>
                    <ColumnHeader tip={TOOLTIPS.exposureOwnCves} name="Service software CVEs">
                      CVEs
                    </ColumnHeader>
                  </th>
                  <th scope="col" className={cn(TH, EXPOSURE_TH)}>
                    <ColumnHeader tip={TOOLTIPS.customerFacingHosts} name="Host platforms support">
                      Support
                    </ColumnHeader>
                  </th>
                  <th scope="col" className={cn(TH, EXPOSURE_TH)}>
                    <ColumnHeader tip={TOOLTIPS.exposureHostCves} name="Host platforms CVEs">
                      CVEs
                    </ColumnHeader>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.service_id}>
                    <th scope="row" className={cn(TD, 'text-left font-normal')}>
                      {/* 2027-01-02 (user): the name alone, its criticality in the hover; rows stay most critical first. */}
                      <NameLink
                        className="font-medium"
                        to={itemHref('service', r.service_id)}
                        hint={`Criticality: ${label('BusinessCriticality', r.business_criticality)}`}
                      >
                        {r.display_name}
                      </NameLink>
                    </th>
                    <td className={TD}>
                      <ServiceSoftware row={r} />
                    </td>
                    <td className={cn(TD, 'border-r')}>
                      <CveCell counts={r.own_cves} whose={`${r.display_name}'s service software`} />
                    </td>
                    <td className={TD}>
                      <HostPlatforms row={r} />
                    </td>
                    <td className={TD}>
                      <CveCell counts={r.host_cves} whose={`the platforms ${r.display_name} runs on`} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {limit && data.rows.length > EXPOSURE_SHOWN && (
            <button
              type="button"
              className="self-start text-sm text-primary hover:underline"
              aria-expanded={expanded}
              onClick={() => onExpand?.(!expanded)}
            >
              {expanded ? 'Show the first 5' : `Show all ${data.rows.length}`}
            </button>
          )}
          {data.not_assessed_count > 0 && (
            <p className="text-xs text-text-muted">
              <Link to={`${MISSING_DATA}#missing-customer-facing`} className="hover:underline">
                <span className="font-mono tabular-nums">{data.not_assessed_count}</span> not assessed
              </Link>{' '}
              for Customer-facing, so in neither list.
            </p>
          )}
        </>
      )}
    </Panel>
  )
}

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-3 text-left text-xs font-medium text-text-muted @max-xl:px-2'
const TD = 'h-10 truncate border-t px-3 @max-xl:px-2'
/** D-93: Risk by criticality and By team, the compact rows below the exposure panels. */
// Heads wrap between words rather than clip when the panels are narrow.
const TH_COMPACT = 'h-7 whitespace-normal leading-tight bg-surface-muted px-3 py-1 text-left text-xs font-medium text-text-muted @max-xl:px-2'
const TD_COMPACT = 'h-8 truncate border-t px-3 @max-xl:px-2'
/** The exposure head's group row (M81): whose software, over Support and CVEs. */
const GROUP_TH = 'h-7 bg-surface-muted px-3 pt-1.5 text-left text-xs font-semibold text-text @max-xl:px-2'
/** Exposure heads wrap between words in a half-width panel rather than truncate. */
const EXPOSURE_TH = 'leading-tight whitespace-normal [&_.truncate]:whitespace-normal'
