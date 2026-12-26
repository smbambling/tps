import { InfoIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { useLabels } from '@/api/queries'
import type { EvaluatedInstallation, LifecycleStatus, ReportRollup, SupportEndRule, SupportEndsBand } from '@/api/types'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { shortVersion } from '@/lib/format'
import { cn } from '@/lib/utils'

import { StatusBadge, StatusIcon, StatusText } from './Status'
import { TOOLTIPS } from './tooltips'
import { BAND_TONE, LIFECYCLE_TONE } from './statusTone'

/** The support-ends shape for a band, named by the backend's band label. */
export function BandIcon({ band, className }: { band: SupportEndsBand; className?: string }) {
  const { label } = useLabels()
  return (
    <span role="img" aria-label={label('SupportEndsBand', band)} className={cn('inline-flex', className)}>
      <StatusIcon tone={BAND_TONE[band]} />
    </span>
  )
}

const ROLLUP_BANDS: [SupportEndsBand, keyof ReportRollup][] = [
  ['red', 'red_count'],
  ['amber', 'amber_count'],
  ['green', 'green_count'],
  ['gray', 'gray_count'],
]

/** The backend's support-ends rollup as "2 EOL  1 Ends soon  9 Supported"; zero counts hidden. */
export function RollupCounts({ rollup }: { rollup: ReportRollup }) {
  const { label } = useLabels()
  const parts = ROLLUP_BANDS.filter(([, k]) => rollup[k] > 0)
  if (parts.length === 0) return <span className="text-xs text-text-muted">No software</span>
  return (
    <span className="inline-flex items-center gap-3 whitespace-nowrap text-xs">
      {parts.map(([band, k]) => (
        <StatusText key={band} tone={BAND_TONE[band]}>
          <span className="font-mono tabular-nums">{rollup[k]}</span> {label('SupportEndsBand', band)}
        </StatusText>
      ))}
    </span>
  )
}

/** Lifecycle status: shape, colour and the backend's label. */
export function LifecycleBadge({ status }: { status: LifecycleStatus }) {
  const { label } = useLabels()
  const text = label('LifecycleStatus', status)
  return <StatusBadge tone={LIFECYCLE_TONE[status]} word={text} label={`Lifecycle: ${text}`} />
}

/** Support-ends date with its status badge; the rule and source are in the title. */
export function RunwayCell({
  band,
  date,
  rule,
  provider,
  showDate = true,
}: {
  band: SupportEndsBand
  date: string | null
  rule?: SupportEndRule | null
  provider?: string | null
  showDate?: boolean
}) {
  const { label } = useLabels()
  const bandText = label('SupportEndsBand', band)
  const ruleText = rule ? label('SupportEndRule', rule) : null
  const source = [ruleText && `Set by: ${ruleText}`, provider && `Source: ${provider}`].filter(Boolean).join('\n')
  return (
    <span
      className="inline-flex items-center gap-2 whitespace-nowrap"
      aria-label={`Support ends: ${date ?? 'no date'} (${bandText}${ruleText ? `, ${ruleText}` : ''}${provider ? `, ${provider}` : ''})`}
      title={source || undefined}
    >
      {showDate && (
        <span className={cn('w-[10ch] font-mono text-xs', !date && 'text-text-muted')}>{date ?? 'No date'}</span>
      )}
      <StatusBadge tone={BAND_TONE[band]} word={bandText} label={`Support ends: ${bandText}`} />
    </span>
  )
}

/**
 * Version with the update inline (`15.2 → 15.20`), then the other update scope (D-31) as a
 * grey tag: "Latest 1.31.11" (newest stable overall) or "4.20.x 4.20.48" (newest in the
 * release line). Fixed slot widths line versions, arrows and tags up down a column.
 * Build metadata is dropped from release names; the hover text has them in full.
 */
export function VersionCell({
  inst,
}: {
  inst: Pick<EvaluatedInstallation, 'recorded_version' | 'update_to' | 'version_complete'> &
    Partial<
      Pick<
        EvaluatedInstallation,
        'release_provider' | 'provenance' | 'evidence_validity' | 'release_line' | 'latest_in_line' | 'newest_stable'
      >
    >
}) {
  const { label } = useLabels()
  const stale = inst.evidence_validity === 'stale-chart-context'
  const { update_to, latest_in_line, newest_stable, release_line } = inst
  const tag =
    newest_stable && newest_stable !== update_to && newest_stable !== latest_in_line
      ? { word: 'Latest', version: newest_stable, label: `Latest stable release: ${newest_stable}` }
      : latest_in_line && latest_in_line !== update_to
        ? { word: release_line ?? 'Line', version: latest_in_line, label: `Newest in ${release_line}: ${latest_in_line}` }
        : null
  const title = [
    inst.provenance && inst.provenance !== 'manual'
      ? `Version from: ${label('VersionProvenance', inst.provenance)}`
      : null,
    update_to ? `Update: ${update_to}` : null,
    release_line ? `Newest in ${release_line}: ${latest_in_line ?? `${inst.recorded_version} (this version)`}` : null,
    release_line ? `Latest stable release: ${newest_stable ?? latest_in_line ?? inst.recorded_version}` : null,
    inst.release_provider ? `Releases: ${inst.release_provider}` : null,
  ]
    .filter(Boolean)
    .join('\n')
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-xs" title={title || undefined}>
      <span className="min-w-[8ch]">
        {inst.recorded_version ?? <span className="font-sans text-text-muted">Not recorded</span>}
      </span>
      <span className="min-w-[11ch]">
        {update_to && (
          <span className="text-primary" aria-label={`update available to ${update_to}`}>
            → {shortVersion(update_to)}
          </span>
        )}
      </span>
      {tag && (
        <span
          role="img"
          aria-label={tag.label}
          className="inline-flex h-5 items-center gap-1 rounded-sm bg-neutral-subtle px-1.5 text-text-muted"
        >
          <span aria-hidden className="font-sans">
            {tag.word}
          </span>
          <span aria-hidden>{shortVersion(tag.version)}</span>
        </span>
      )}
      {stale && (
        <StatusBadge
          tone="neutral"
          word="Stale"
          label="Stale chart context: the chart changed since this version was discovered"
          className="font-sans"
        />
      )}
      {!inst.version_complete && (
        <span role="img" aria-label="Version lacks its distribution revision (advisory)" title="Missing distribution revision">
          <StatusIcon tone="warning" />
        </span>
      )}
    </span>
  )
}

/** Column header whose explanation lives in a tooltip (and its aria-label). */
export function ColumnHeader({ children, tip }: { children: ReactNode; tip: string }) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span />}
        className="inline-flex cursor-help items-center gap-1"
        aria-label={`${typeof children === 'string' ? children : ''}: ${tip}`.trim()}
        tabIndex={0}
      >
        {children}
        <InfoIcon aria-hidden className="size-3 text-text-muted" />
      </TooltipTrigger>
      <TooltipContent className="max-w-sm">{tip}</TooltipContent>
    </Tooltip>
  )
}

/** D-33: the chart's publisher marked it deprecated on Artifact Hub. A fact, never a band. */
export function DeprecatedChartTag({ pageUrl }: { pageUrl: string | null }) {
  const tip = TOOLTIPS.deprecatedChart
  const chip = 'ml-2 inline-flex items-center rounded-[6px] border px-1 text-[11px] font-normal text-text-muted'
  return (
    <Tooltip>
      <TooltipTrigger
        render={pageUrl ? <a href={pageUrl} target="_blank" rel="noreferrer" /> : <span tabIndex={0} />}
        className={cn(chip, pageUrl && 'hover:underline')}
        aria-label={`Deprecated chart: ${tip}`}
      >
        Deprecated chart
      </TooltipTrigger>
      <TooltipContent className="max-w-sm">{tip}</TooltipContent>
    </Tooltip>
  )
}
