import { useLabels } from '@/api/queries'
import type { WorkMixEntry } from '@/api/types'
import { cn } from '@/lib/utils'

// Segment fills: shades of the primary colour plus a neutral for unspecified. Never status
// colours (DESIGN.md §2); the counts written next to the bar carry the meaning.
const FILL: Record<WorkMixEntry['work_type'], string> = {
  feature: 'bg-primary',
  maintenance: 'bg-primary/55',
  unplanned: 'bg-primary/25',
  unspecified: 'bg-border-strong',
}

/** The backend's work mix (counts and percents) as a thin stacked bar plus written counts. */
export function WorkMixBar({ mix, className }: { mix: WorkMixEntry[]; className?: string }) {
  const { label } = useLabels()
  const parts = mix.filter((w) => w.count > 0)
  if (parts.length === 0) return <span className="text-xs text-text-muted">No tickets</span>
  const name = (w: WorkMixEntry) =>
    w.work_type === 'unspecified' ? 'unspecified' : label('JiraWorkType', w.work_type).toLowerCase()
  const text = parts.map((w) => `${w.count} ${name(w)}`).join(', ')
  return (
    <span className={cn('inline-flex items-center gap-2 whitespace-nowrap', className)}>
      <span
        role="img"
        aria-label={`Work mix: ${parts.map((w) => `${w.count} ${name(w)} (${w.percent}%)`).join(', ')}`}
        className="flex h-2 w-20 shrink-0 overflow-hidden rounded-sm bg-neutral-subtle"
      >
        {parts.map((w) => (
          <span key={w.work_type} className={FILL[w.work_type]} style={{ width: `${w.percent}%` }} />
        ))}
      </span>
      <span aria-hidden className="text-xs tabular-nums">
        {text}
      </span>
    </span>
  )
}
