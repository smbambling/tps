import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type { GlanceTile, RoadmapRow, RoadmapSort, RoadmapVersion, SupportRoadmap } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { formatDate, formatMonth, plural } from '@/lib/format'
import { kindSplit } from '@/lib/kinds'
import { listHref, prioritiesHref, roadmapHref, serviceHref } from '@/lib/routes'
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

/** What a row's counts count: platforms in a platform row, images in an image row, instances in a service row. */
const unit = (row: RoadmapRow) => (row.kind === 'service' ? 'instance' : row.kind === 'image' ? 'container image' : 'platform')

/** "OpenShift 4.20: support ends 2027-04-21 on 1 platform"; "…, in a build stage" (D-66). */
function sentence(v: RoadmapVersion, what: string): string {
  const end = v.support_end_date
    ? v.months_past_end !== null
      ? `support ended ${formatDate(v.support_end_date)}, ${v.months_past_end} months ago`
      : `support ends ${formatDate(v.support_end_date)}`
    : 'no support date'
  const stage = v.image_role === 'build' ? ', in a build stage' : ''
  return `${versionName(v)}: ${end} on ${plural(v.record_count, what)}${stage}`
}

// --- Support roadmap (Priorities) ---

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-2 text-left text-xs font-medium text-text-muted'
const TD = 'border-t px-2 py-2 align-top'
/** Quarter and later columns fold into one "Support ends" cell below 42rem (D-38, container widths). */
/**
 * Cells of the other layout stay in the row with their content hidden and no padding, over a
 * zero-width column: a `display: none` cell shifts the cells after it into the wrong columns (M45).
 */
const WIDE = '@max-2xl:border-0 @max-2xl:p-0! @max-2xl:*:hidden'
const NARROW = '@2xl:border-0 @2xl:p-0! @2xl:*:hidden'
const WIDE_COL = '@max-2xl:w-0'
const NARROW_COL = 'w-0 @max-2xl:w-auto'
const SHOWN = 2 // versions a quarter cell names before "+N"
/** The image row for software outside the base images (domain/support_roadmap.py TOOLS_KEY). */
const TOOLS_KEY = 'tools'

const SORTS: { value: RoadmapSort; label: string }[] = [
  { value: 'default', label: 'Default order' },
  { value: 'soonest', label: 'Soonest end' },
]

/** "Q1", "Q1 or Q2", "Q1, Q2 or 2028+". */
function either(labels: string[]): string {
  return labels.length < 2 ? (labels[0] ?? '') : `${labels.slice(0, -1).join(', ')} or ${labels.at(-1)}`
}

export function SupportRoadmapPanel({
  data,
  team_id,
  onQuarters,
  onSort,
}: {
  data: SupportRoadmap
  team_id: string
  /** The picked column keys (D-62); empty is All. */
  onQuarters?: (keys: string[]) => void
  onSort?: (sort: RoadmapSort) => void
}) {
  const later = data.later_shown
  const cols = 1 + data.quarters.length + (later ? 1 : 0) + 1
  const picked = data.chips.filter((c) => c.picked)
  return (
    <section aria-labelledby="support-roadmap" className="flex min-w-0 scroll-mt-6 flex-col gap-3 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h2 id="support-roadmap" className="text-base font-semibold">
          <ColumnHeader tip={TOOLTIPS.supportRoadmap}>Support roadmap</ColumnHeader>
        </h2>
        {onQuarters && <QuarterChips data={data} onQuarters={onQuarters} />}
        {onSort && (
          <NativeSelect
            size="sm"
            aria-label="Sort the Support roadmap"
            className="ml-auto"
            value={data.sort}
            onChange={(e) => onSort(e.target.value as RoadmapSort)}
          >
            {SORTS.map((o) => (
              <NativeSelectOption key={o.value} value={o.value}>
                {o.label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        )}
      </div>
      {data.services.length === 0 && data.platforms.length === 0 && data.images.length === 0 ? (
        <p className="text-sm text-text-muted">
          {picked.length > 0
            ? `No support ends in ${either(picked.map((c) => c.label))}.`
            : 'No support ends ahead. Software already past its end is in Where to focus.'}
        </p>
      ) : (
      <div className="@container">
        <table className="w-full table-fixed text-[13px]">
          <colgroup>
            <col className="w-[24%] @max-2xl:w-[40%]" />
            {data.quarters.map((q) => (
              <col key={q.key} className={WIDE_COL} />
            ))}
            {later && <col className={cn(data.quarters.length > 0 && 'w-[9%]', WIDE_COL)} />}
            <col className={NARROW_COL} />
          </colgroup>
          <thead>
            <tr>
              <th scope="col" className={TH}>
                Row
              </th>
              {data.quarters.map((q) => (
                <th key={q.key} scope="col" className={cn(TH, 'font-mono', WIDE)}>
                  <span>{q.label}</span>
                </th>
              ))}
              {later && (
                <th scope="col" className={cn(TH, 'font-mono', WIDE)}>
                  <span>{data.later_label}</span>
                </th>
              )}
              <th scope="col" className={cn(TH, NARROW)}>
                <span>Support ends</span>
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
          {data.images.length > 0 && (
            <Group title="Container images by base image" count={plural(data.image_count, 'container image')} cols={cols}>
              {data.images.map((r) => (
                <Row key={`${r.kind}:${r.key}`} row={r} data={data} team_id={team_id} />
              ))}
            </Group>
          )}
        </table>
      </div>
      )}
      <p className="text-xs text-text-muted">
        Support ends ahead only; software past its end is in Where to focus. Each row opens the record, or Platforms
        filtered to its software. A platform can sit in several rows. A service counts only its own software, never its
        hosts'. A container image counts the contents of every stage of its base images, build stages included.
      </p>
    </section>
  )
}

/**
 * Quarter chips (D-62): one toggle per column plus All, several on at once; `aria-pressed`
 * buttons in the Kind control's style, never a tab bar. The backend says which are picked.
 */
function QuarterChips({ data, onQuarters }: { data: SupportRoadmap; onQuarters: (keys: string[]) => void }) {
  const picked = new Set(data.chips.filter((c) => c.picked).map((c) => c.key))
  const toggle = (key: string) => {
    const next = new Set(picked)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    // Every column picked is All.
    onQuarters(next.size === data.chips.length ? [] : data.chips.filter((c) => next.has(c.key)).map((c) => c.key))
  }
  const chip = (on: boolean) =>
    cn(
      'h-6 rounded-md px-2 text-xs transition-colors',
      on ? 'bg-surface font-medium text-text shadow-raised' : 'text-text-muted hover:text-text',
    )
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-text-muted">
      <ColumnHeader tip={TOOLTIPS.roadmapQuarters}>Quarters</ColumnHeader>
      <span role="group" aria-label="Quarters" className="inline-flex flex-wrap gap-0.5 rounded-lg bg-border p-0.5">
        <button type="button" aria-pressed={picked.size === 0} onClick={() => picked.size > 0 && onQuarters([])} className={chip(picked.size === 0)}>
          All
        </button>
        {data.chips.map((c) => (
          <button
            key={c.key}
            type="button"
            aria-pressed={picked.has(c.key)}
            onClick={() => toggle(c.key)}
            className={cn(chip(picked.has(c.key)), 'font-mono')}
          >
            {c.label}
          </button>
        ))}
      </span>
    </span>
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
  const noDate =
    r.no_date_count > 0 ? `, ${r.kind === 'service' ? r.no_date_count : `${r.no_date_count} of ${r.records.length}`} no date` : ''
  const kind =
    (r.kind === 'service'
      ? label('BusinessCriticality', r.business_criticality ?? 'not_assessed')
      : r.kind === 'image'
        ? plural(r.records.length, 'container image')
        : `${r.kind === 'os' ? 'OS' : r.kind === 'orchestration' ? 'Orchestration' : 'No OS or orchestration'}, ${plural(r.records.length, 'platform')}`) + noDate
  const to =
    r.kind === 'service'
      ? serviceHref(r.key)
      : r.kind === 'other'
        ? null
        : r.kind === 'image'
          ? listHref('platforms', { category: 'image', software: r.key === TOOLS_KEY ? '' : r.key, team_id })
          : listHref('platforms', { software: r.key, team_id })
  const opens =
    r.kind === 'service'
      ? `${r.label}: open the service`
      : r.kind === 'image'
        ? r.key === TOOLS_KEY
          ? `${r.label}: open Platforms filtered to Container image`
          : `${r.label}: open Platforms filtered to Container image and ${r.label}`
        : `${r.label}: open Platforms filtered to ${r.label}`
  const names = r.records.map((x) => x.display_name).join(', ')
  return (
    <tr className="hover:bg-surface-muted">
      <th scope="row" className={cn(TD, 'text-left font-normal')}>
        {to ? (
          <Link
            to={to}
            className="block truncate font-medium hover:underline"
            aria-label={opens}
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
      {r.quarters.map((vs, n) => (
        <td key={data.quarters[n].key} className={cn(TD, WIDE)}>
          <Ends versions={vs} row={r} />
        </td>
      ))}
      {data.later_shown && (
        <td className={cn(TD, WIDE)}>
          <Ends versions={r.later} row={r} later />
        </td>
      )}
      <td className={cn(TD, NARROW)}>
        <Folded row={r} data={data} />
      </td>
    </tr>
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
          className={cn(
            'inline-flex max-w-full items-center gap-x-1 rounded-[6px] border bg-surface px-1.5 py-0.5 text-xs',
            // The narrow later column wraps the date under the name, and between month and year,
            // instead of running out of its cell (M47).
            later && 'flex-wrap',
          )}
        >
          <StatusIcon tone={BAND_TONE[v.support_ends_band]} />
          <span className={cn('truncate font-mono tabular-nums', later && 'max-w-full')}>{v.product_id === row.key ? (v.version ?? v.product_display_name) : versionName(v)}</span>
          <span className={cn('text-text-muted', !later && 'whitespace-nowrap')}>{when(v, later)}</span>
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

/** Below 42rem: every upcoming end in one cell, "Q2: OpenShift 4.20 Apr 21". */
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

/**
 * Six tiles in a row (three below 40rem): Past end opens Where to focus on Priorities (D-56), the
 * others the Support roadmap with their quarter picked (D-62).
 */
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
                  to={t.kind === 'past_end' ? prioritiesHref(team_id) : roadmapHref(team_id, t.key ?? '')}
                  aria-label={`${t.label}: ${plural(t.record_count, 'record')} (${kindSplit(t)}). ${line}`}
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
