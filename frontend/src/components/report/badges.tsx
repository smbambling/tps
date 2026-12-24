import { TriangleAlertIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { useLabels } from '@/api/queries'
import type {
  EvaluatedInstallation,
  LifecycleStatus,
  ReportRollup,
  SupportEndRule,
  SupportEndsBand,
} from '@/api/types'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

// Presentation only: maps a backend band to a colour.
const BAND_DOT: Record<SupportEndsBand, string> = {
  red: 'bg-red-600',
  amber: 'bg-amber-500',
  green: 'bg-emerald-600',
  gray: 'bg-zinc-300',
}

// Never colour alone (ui-design-system): red and amber also carry a short word.
const BAND_TEXT: Record<SupportEndsBand, string | null> = {
  red: 'ended',
  amber: '≤6 mo',
  green: null,
  gray: null,
}
const BAND_TEXT_TONE: Record<SupportEndsBand, string> = {
  red: 'text-red-700',
  amber: 'text-amber-700',
  green: '',
  gray: '',
}

const LIFECYCLE_TONE: Record<LifecycleStatus, string> = {
  eol: 'text-red-700',
  extended: 'text-amber-700',
  maintenance: 'text-amber-700',
  supported: 'text-muted-foreground',
  unknown: 'text-muted-foreground',
}

export function Dot({ band, className }: { band: SupportEndsBand; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn('inline-block size-2 shrink-0 rounded-full', BAND_DOT[band], className)}
    />
  )
}

/** Lifecycle text is shown only where it means something (EOL, Maintenance, Extended). */
export function LifecycleBadge({ status }: { status: LifecycleStatus }) {
  const { label } = useLabels()
  const text = label('LifecycleStatus', status)
  const quiet = status === 'supported' || status === 'unknown'
  return (
    <span
      className={cn('text-xs whitespace-nowrap', LIFECYCLE_TONE[status], !quiet && 'font-medium')}
      aria-label={`Lifecycle: ${text}`}
    >
      {quiet ? <span className="text-muted-foreground/60">{text}</span> : text}
    </span>
  )
}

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
  const source = [ruleText && `Set by: ${ruleText}`, provider && `Source: ${provider}`].filter(Boolean).join(' · ')
  return (
    <span
      className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs"
      aria-label={`Support ends: ${date ?? 'no date'} (${bandText}${ruleText ? `, ${ruleText}` : ''}${provider ? `, ${provider}` : ''})`}
      title={source || undefined}
    >
      <Dot band={band} />
      {showDate && <span className={cn('tabular-nums', !date && 'text-muted-foreground')}>{date ?? '—'}</span>}
      {BAND_TEXT[band] && <span className={BAND_TEXT_TONE[band]}>{BAND_TEXT[band]}</span>}
    </span>
  )
}

export function VersionCell({
  inst,
}: {
  inst: Pick<EvaluatedInstallation, 'recorded_version' | 'update_to' | 'version_complete'> &
    Partial<Pick<EvaluatedInstallation, 'release_provider' | 'provenance' | 'evidence_validity'>>
}) {
  const { label } = useLabels()
  const stale = inst.evidence_validity === 'stale-chart-context'
  const title = [
    inst.provenance && inst.provenance !== 'manual' ? `Version from: ${label('VersionProvenance', inst.provenance)}` : null,
    inst.release_provider ? `Releases: ${inst.release_provider}` : null,
  ]
    .filter(Boolean)
    .join(' · ')
  return (
    <span
      className="inline-flex items-center gap-1 whitespace-nowrap font-mono text-xs tabular-nums"
      title={title || undefined}
    >
      {inst.recorded_version ?? <span className="text-muted-foreground">—</span>}
      {inst.update_to && (
        <span className="text-amber-700" aria-label={`update available to ${inst.update_to}`}>
          → {inst.update_to}
        </span>
      )}
      {stale && (
        <span
          className="rounded border border-amber-400 px-0.5 font-sans text-[10px] text-amber-800"
          aria-label="Stale chart context: the chart changed since this version was discovered"
        >
          stale
        </span>
      )}
      {!inst.version_complete && (
        <TriangleAlertIcon
          className="size-3 text-amber-600"
          aria-label="Version lacks its distribution revision (advisory)"
        />
      )}
    </span>
  )
}

export function RollupBadges({ rollup, label: what }: { rollup: ReportRollup; label: string }) {
  const { label } = useLabels()
  const parts: [SupportEndsBand, number][] = [
    ['red', rollup.red_count],
    ['amber', rollup.amber_count],
    ['green', rollup.green_count],
    ['gray', rollup.gray_count],
  ]
  return (
    <span className="inline-flex items-center gap-3 text-xs" aria-label={`${what} by support-ends band`}>
      <span className="text-muted-foreground">{what}</span>
      {parts.map(([band, n]) => (
        <span key={band} className="inline-flex items-center gap-1 tabular-nums" aria-label={`${label('SupportEndsBand', band)}: ${n}`}>
          <Dot band={band} />
          <span className="text-muted-foreground">{label('SupportEndsBand', band)}</span>
          {n}
        </span>
      ))}
      <span className="tabular-nums text-muted-foreground" aria-label={`updates available: ${rollup.confirmed_update_count}`}>
        Updates {rollup.confirmed_update_count}
      </span>
    </span>
  )
}

/** Column header whose explanation lives in a tooltip (and its aria-label). */
export function ColumnHeader({ children, tip }: { children: ReactNode; tip: string }) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span />}
        className="cursor-help underline decoration-dotted underline-offset-4"
        aria-label={`${typeof children === 'string' ? children : ''}: ${tip}`.trim()}
        tabIndex={0}
      >
        {children}
      </TooltipTrigger>
      <TooltipContent className="max-w-sm">{tip}</TooltipContent>
    </Tooltip>
  )
}
