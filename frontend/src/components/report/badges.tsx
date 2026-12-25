import { InfoIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { useLabels } from '@/api/queries'
import type { EvaluatedInstallation, LifecycleStatus, SupportEndRule, SupportEndsBand } from '@/api/types'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

import { StatusBadge, StatusIcon } from './Status'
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

/** Version with the update inline (`15.2 → 15.20`), provenance in the title. */
export function VersionCell({
  inst,
}: {
  inst: Pick<EvaluatedInstallation, 'recorded_version' | 'update_to' | 'version_complete'> &
    Partial<Pick<EvaluatedInstallation, 'release_provider' | 'provenance' | 'evidence_validity'>>
}) {
  const { label } = useLabels()
  const stale = inst.evidence_validity === 'stale-chart-context'
  const title = [
    inst.provenance && inst.provenance !== 'manual'
      ? `Version from: ${label('VersionProvenance', inst.provenance)}`
      : null,
    inst.release_provider ? `Releases: ${inst.release_provider}` : null,
  ]
    .filter(Boolean)
    .join('\n')
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-xs" title={title || undefined}>
      {inst.recorded_version ?? <span className="font-sans text-text-muted">Not recorded</span>}
      {inst.update_to && (
        <span className="text-primary" aria-label={`update available to ${inst.update_to}`}>
          → {inst.update_to}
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
