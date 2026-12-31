import { cn } from '@/lib/utils'

import type { StatusTone } from './statusTone'

export type { StatusTone } from './statusTone'

/**
 * The one status component (D-30, DESIGN.md §2): colour + shape + word, never colour
 * alone. Presentation only: the backend decides every status; this maps it to a tone.
 */
const TEXT: Record<StatusTone, string> = {
  error: 'text-error',
  warning: 'text-warning',
  success: 'text-success',
  neutral: 'text-neutral',
  open: 'text-neutral',
}

const FILL: Record<StatusTone, string> = {
  error: 'bg-error-subtle',
  warning: 'bg-warning-subtle',
  success: 'bg-success-subtle',
  neutral: 'bg-neutral-subtle',
  open: 'bg-neutral-subtle',
}

/** The shape for a tone: octagon, triangle, filled circle, dashed circle; No end yet (D-79) a solid grey circle. */
export function StatusIcon({ tone, className }: { tone: StatusTone; className?: string }) {
  const cls = cn('size-3 shrink-0', TEXT[tone], className)
  switch (tone) {
    case 'error':
      return (
        <svg viewBox="0 0 12 12" aria-hidden className={cls} data-shape="octagon">
          <path d="M3.8 0.8h4.4l3 3v4.4l-3 3H3.8l-3-3V3.8z" fill="currentColor" />
        </svg>
      )
    case 'warning':
      return (
        <svg viewBox="0 0 12 12" aria-hidden className={cls} data-shape="triangle">
          <path d="M6 1l5.2 9.5H0.8z" fill="currentColor" />
        </svg>
      )
    case 'open':
      return (
        <svg viewBox="0 0 12 12" aria-hidden className={cls} data-shape="solid-circle">
          <circle cx="6" cy="6" r="4.5" fill="currentColor" />
        </svg>
      )
    case 'success':
      return (
        <svg viewBox="0 0 12 12" aria-hidden className={cls} data-shape="circle">
          <circle cx="6" cy="6" r="4.5" fill="currentColor" />
        </svg>
      )
    default:
      return (
        <svg viewBox="0 0 12 12" aria-hidden className={cls} data-shape="dashed-circle">
          <circle cx="6" cy="6" r="4.25" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2 1.6" />
        </svg>
      )
  }
}

/** Badge: subtle fill, 6 px radius, 12 px text. `label` is the accessible name. */
export function StatusBadge({
  tone,
  word,
  label,
  title,
  className,
  fitIcon = false,
}: {
  tone: StatusTone
  word: string
  label?: string
  title?: string
  className?: string
  /** A secondary badge: shape only at fit step 3 (DESIGN §4); the word stays in the label. */
  fitIcon?: boolean
}) {
  return (
    <span
      role="img"
      aria-label={label ?? word}
      title={title}
      data-tone={tone}
      className={cn(
        'inline-flex h-5 items-center gap-1 rounded-sm px-1.5 text-xs font-medium whitespace-nowrap',
        FILL[tone],
        TEXT[tone],
        fitIcon && 'group-data-[fit-icons]/table:px-1',
        className,
      )}
    >
      <StatusIcon tone={tone} />
      <span aria-hidden className={fitIcon ? 'group-data-[fit-icons]/table:hidden' : undefined}>
        {word}
      </span>
    </span>
  )
}

/** Inline status without a fill: icon + word, for dense lists. */
export function StatusText({ tone, children, className }: { tone: StatusTone; children: React.ReactNode; className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-1', className)}>
      <StatusIcon tone={tone} />
      {children}
    </span>
  )
}
