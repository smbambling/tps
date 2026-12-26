import { cn } from '@/lib/utils'

/** The TPS mark (same drawing as public/favicon.svg), in theme tokens. Decorative. */
export function AppMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={cn('size-5 shrink-0', className)}>
      <rect width="32" height="32" rx="7" className="fill-primary" />
      <rect x="7" y="8" width="18" height="3.5" rx="1.25" className="fill-primary-content" />
      <rect x="7" y="14.25" width="13" height="3.5" rx="1.25" className="fill-primary-content" />
      <rect x="7" y="20.5" width="8" height="3.5" rx="1.25" className="fill-primary-content" />
    </svg>
  )
}
