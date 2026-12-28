import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type { GlanceTile, RoadmapRow, RoadmapVersion, SupportRoadmap } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { formatDate, formatMonth, plural } from '@/lib/format'
import { listHref, roadmapHref, serviceHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { BandIcon, ColumnHeader } from './badges'
import { Panel } from './home'
import { StatusIcon } from './Status'
import { BAND_TONE } from './statusTone'
import { TOOLTIPS } from './tooltips'

// The Support roadmap on Priorities and Roadmap at a glance on Summary (D-53). Every row, count,
// version, quarter and date is the backend's (domain/support_roadmap.py); this file only lays them
// out and words the dates.

/** `Apr 21` (in a quarter column), `Mar 2029` (later). */
function when(v: RoadmapVersion, later = false): string {
  const d = v.support_end_date
  if (!d) return 'No date'
  return later ? formatMonth(d, { year: true }) : `${formatMonth(d)} ${Number(d.slice(8, 10))}`
}

const versionName = (v: RoadmapVersion) => (v.version ? `${v.product_display_name} ${v.version}` : v.product_display_name)

/** What a row's counts count: platforms in a platform row, instances in a service row. */
const unit = (row: RoadmapRow) => (row.kind === 'service' ? 'instance' : 'platform')

/** "OpenShift 4.20: support ends 2027-04-21 on 1 platform". */
function sentence(v: RoadmapVersion, what: string): string {
  const end = v.support_end_date
    ? v.months_past_end !== null
      ? `support ended ${formatDate(v.support_end_date)}, ${v.months_past_end} months ago`
      : `support ends ${formatDate(v.support_end_date)}`
    : 'no support date'
  return `${versionName(v)}: ${end} on ${plural(v.record_count, what)}`
}

// --- Support roadmap (Priorities) ---

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-2 text-left text-xs font-medium text-text-muted'
const TD = 'border-t px-2 py-2 align-top'
/** Quarter and later columns fold into one "Support ends" cell below 42rem (D-38, container widths). */
const WIDE = '@max-2xl:hidden'
const NARROW = '@2xl:hidden'
const SHOWN = 2 // versions a quarter cell names before "+N"

export function SupportRoadmapPanel({ data, team_id }: { data: SupportRoadmap; team_id: string }) {
  const cols = 2 + data.quarters.length + 1
  return (
    <section aria-labelledby="support-roadmap" className="flex min-w-0 scroll-mt-6 flex-col gap-3 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="support-roadmap" className="text-base font-semibold">
          <ColumnHeader tip={TOOLTIPS.supportRoadmap}>Support roadmap</ColumnHeader>
        </h2>
        <p className="text-xs text-text-muted">Each row opens the record, or Platforms filtered to its software</p>
      </div>
      <div className="@container">
        <table className="w-full table-fixed text-[13px]">
          <colgroup>
            <col className="w-[20%] @max-2xl:w-[34%]" />
            <col className="w-[22%] @max-2xl:w-[33%]" />
            {data.quarters.map((q) => (
              <col key={q.label} className={WIDE} />
            ))}
            <col className={cn('w-[9%]', WIDE)} />
            <col className={NARROW} />
          </colgroup>
          <thead>
            <tr>
              <th scope="col" className={TH}>
                Row
              </th>
              <th scope="col" className={TH}>
                Past end
              </th>
              {data.quarters.map((q) => (
                <th key={q.label} scope="col" className={cn(TH, 'font-mono', WIDE)}>
                  {q.label}
                </th>
              ))}
              <th scope="col" className={cn(TH, 'font-mono', WIDE)}>
                {data.later_label}
              </th>
              <th scope="col" className={cn(TH, NARROW)}>
                Support ends
              </th>
            </tr>
          </thead>
          {data.services.length > 0 && (
            <Group title="Services" count={plural(data.service_count, 'service')} cols={cols}>
              {data.services.map((r) => (
                <Row key={r.key} row={r} data={data} team_id={team_id} />
              ))}
            </Group>
          )}
          {data.platforms.length > 0 && (
            <Group title="Platforms by OS and orchestration" count={plural(data.platform_count, 'platform')} cols={cols}>
              {data.platforms.map((r) => (
                <Row key={`${r.kind}:${r.key}`} row={r} data={data} team_id={team_id} />
              ))}
            </Group>
          )}
        </table>
      </div>
      <p className="text-xs text-text-muted">
        A platform can sit in several rows. A service counts only its own software, never its hosts'.
      </p>
    </section>
  )
}

function Group({ title, count, cols, children }: { title: string; count: string; cols: number; children: ReactNode }) {
  return (
    <tbody>
      <tr>
        <th scope="colgroup" colSpan={cols} className="border-t px-2 pt-3 pb-1 text-left text-xs font-semibold">
          {title}
          <span className="ml-2 font-normal text-text-muted">{count}</span>
        </th>
      </tr>
      {children}
    </tbody>
  )
}

function Row({ row: r, data, team_id }: { row: RoadmapRow; data: SupportRoadmap; team_id: string }) {
  const { label } = useLabels()
  const kind =
    r.kind === 'service'
      ? label('BusinessCriticality', r.business_criticality ?? 'not_assessed')
      : `${r.kind === 'os' ? 'OS' : r.kind === 'orchestration' ? 'Orchestration' : 'No OS or orchestration'}, ${plural(r.records.length, 'platform')}`
  const to =
    r.kind === 'service'
      ? serviceHref(r.key)
      : r.kind === 'other'
        ? null
        : listHref('platforms', { software: r.key, team_id })
  const names = r.records.map((x) => x.display_name).join(', ')
  return (
    <tr className="hover:bg-surface-muted">
      <th scope="row" className={cn(TD, 'text-left font-normal')}>
        {to ? (
          <Link
            to={to}
            className="block truncate font-medium hover:underline"
            aria-label={r.kind === 'service' ? `${r.label}: open the service` : `${r.label}: open Platforms filtered to ${r.label}`}
          >
            {r.label}
          </Link>
        ) : (
          <CellTip text={`${r.label}: ${names}`} className="font-medium">
            {r.label}
          </CellTip>
        )}
        <span className="block truncate text-xs text-text-muted">{kind}</span>
      </th>
      <td className={TD}>
        <PastEnd row={r} />
      </td>
      {r.quarters.map((vs, n) => (
        <td key={data.quarters[n].label} className={cn(TD, WIDE)}>
          <Ends versions={vs} row={r} />
        </td>
      ))}
      <td className={cn(TD, WIDE)}>
        <Ends versions={r.later} row={r} later />
      </td>
      <td className={cn(TD, NARROW)}>
        <Folded row={r} data={data} />
      </td>
    </tr>
  )
}

/** "3 of 4 platforms past end" (or "2 past end" for a service), oldest months, no-date count. */
function PastEnd({ row: r }: { row: RoadmapRow }) {
  const what = unit(r)
  const count = r.kind === 'service' ? `${r.past_end_count} past end` : `${r.past_end_count} of ${r.records.length} past end`
  const hover = r.past_end.map((v) => sentence(v, what)).join('; ')
  const noDate =
    r.no_date_count > 0 &&
    (r.kind === 'service' ? `${r.no_date_count} no date` : `${r.no_date_count} of ${r.records.length} no date`)
  if (r.past_end_count === 0 && !noDate) return <span className="text-xs text-text-muted">None</span>
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
      {r.past_end_count > 0 && (
        <CellTip inline text={hover} className="inline-flex items-center gap-1 font-medium whitespace-nowrap text-error">
          <StatusIcon tone="error" />
          <span>{count}</span>
        </CellTip>
      )}
      {r.oldest_months_past_end !== null && (
        <span className="font-mono whitespace-nowrap text-text-muted tabular-nums">oldest {r.oldest_months_past_end} mo</span>
      )}
      {noDate && (
        <span className="inline-flex items-center gap-1 whitespace-nowrap text-text-muted">
          <StatusIcon tone="neutral" />
          {noDate}
        </span>
      )}
    </div>
  )
}

/** A quarter's versions: the first two as chips (band shape, version, date), then "+N". */
function Ends({ versions, row, later = false }: { versions: RoadmapVersion[]; row: RoadmapRow; later?: boolean }) {
  if (versions.length === 0) return null
  const what = unit(row)
  const rest = versions.slice(SHOWN)
  return (
    <div className="flex flex-wrap gap-1">
      {versions.slice(0, SHOWN).map((v) => (
        <CellTip
          key={`${v.product_id}:${v.version}`}
          inline
          text={sentence(v, what)}
          className="inline-flex max-w-full items-center gap-1 rounded-[6px] border bg-surface px-1.5 py-0.5 text-xs"
        >
          <StatusIcon tone={BAND_TONE[v.support_ends_band]} />
          <span className="truncate font-mono tabular-nums">{v.product_id === row.key ? (v.version ?? v.product_display_name) : versionName(v)}</span>
          <span className="whitespace-nowrap text-text-muted">{when(v, later)}</span>
        </CellTip>
      ))}
      {rest.length > 0 && (
        <CellTip
          inline
          text={rest.map((v) => sentence(v, what)).join('; ')}
          className="rounded-[6px] bg-surface-muted px-1.5 py-0.5 font-mono text-xs text-text-muted tabular-nums"
        >
          +{rest.length}
        </CellTip>
      )}
    </div>
  )
}

/** Below 42rem: every upcoming end in one cell, "Q2 2027: OpenShift 4.20 Apr 21". */
function Folded({ row: r, data }: { row: RoadmapRow; data: SupportRoadmap }) {
  const parts = [
    ...r.quarters.flatMap((vs, n) => vs.map((v) => ({ v, col: data.quarters[n].label, later: false }))),
    ...r.later.map((v) => ({ v, col: data.later_label, later: true })),
  ]
  if (parts.length === 0) return <span className="text-xs text-text-muted">None ahead</span>
  return (
    <ul className="flex flex-col gap-0.5 text-xs">
      {parts.map(({ v, col, later }) => (
        <li key={`${col}:${v.product_id}:${v.version}`} className="flex items-center gap-1">
          <BandIcon band={v.support_ends_band} />
          <CellTip text={sentence(v, unit(r))}>
            <span className="font-mono tabular-nums">{versionName(v)}</span>{' '}
            <span className="text-text-muted">{later ? when(v, true) : `${col}, ${when(v)}`}</span>
          </CellTip>
        </li>
      ))}
    </ul>
  )
}

// --- Roadmap at a glance (Summary) ---

/** "OpenShift 4.20, Apr 21 and 2 more", "4 versions", or "No support ends". */
function tileLine(t: GlanceTile): string {
  if (t.versions.length === 0) return t.kind === 'past_end' ? 'Nothing past end' : 'No support ends'
  if (t.kind === 'past_end') return plural(t.versions.length, 'version')
  const [first, ...rest] = t.versions
  const text = `${versionName(first)}, ${when(first, t.kind === 'later')}`
  return rest.length ? `${text} and ${rest.length} more` : text
}

/** Six tiles in a row (three below 40rem), each a link to the Support roadmap on Priorities. */
export function RoadmapGlancePanel({ tiles, team_id }: { tiles: GlanceTile[]; team_id: string }) {
  const to = roadmapHref(team_id)
  return (
    <Panel
      id="home-glance"
      title="Roadmap at a glance"
      tip={TOOLTIPS.roadmapGlance}
      aside={
        <Link className="text-primary hover:underline" to={to}>
          Support roadmap on Priorities
        </Link>
      }
    >
      <div className="@container">
        <ol className="grid grid-cols-3 gap-2 @2xl:grid-cols-6">
          {tiles.map((t) => {
            // The earliest version's band: past end is EOL, then Ends soon or Supported.
            const tone = t.versions.length > 0 ? BAND_TONE[t.versions[0].support_ends_band] : null
            const line = tileLine(t)
            return (
              <li key={t.label} className="min-w-0">
                <Link
                  to={to}
                  aria-label={`${t.label}: ${plural(t.record_count, 'record')} (${plural(t.platform_count, 'platform')}, ${plural(t.service_count, 'service')}). ${line}`}
                  className={cn(
                    'flex h-full flex-col gap-1 rounded-lg border px-3 py-2.5 transition-colors hover:bg-surface-muted',
                    t.kind === 'past_end' && t.record_count > 0 ? 'bg-error-subtle' : 'bg-surface',
                  )}
                >
                  <span className="font-mono text-xs text-text-muted">{t.label}</span>
                  <span className="flex items-center gap-1.5">
                    {tone && <StatusIcon tone={tone} />}
                    <span
                      className={cn(
                        'font-mono text-xl font-semibold tabular-nums',
                        tone === 'error' ? 'text-error' : tone === 'warning' ? 'text-warning' : t.record_count === 0 && 'text-text-muted',
                      )}
                    >
                      {t.record_count}
                    </span>
                    {t.record_count > 0 && <span className="text-xs text-text-muted">{t.record_count === 1 ? 'record' : 'records'}</span>}
                  </span>
                  <span className="truncate text-xs text-text-muted">{line}</span>
                </Link>
              </li>
            )
          })}
        </ol>
      </div>
    </Panel>
  )
}
