import type { ReactNode } from 'react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/*
 * Loading and empty states (DESIGN.md §7). Skeletons keep the final dimensions; the three
 * empty kinds are never confused: nothing yet, no matches, failed.
 */

export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden className={cn('block animate-pulse rounded-sm bg-neutral-subtle', className)} />
}

/** Table-shaped placeholder: a 34 px header and 40 px rows. */
export function SkeletonTable({ rows = 6, columns = 5 }: { rows?: number; columns?: number }) {
  return (
    <div role="status" aria-label="Loading" className="overflow-hidden rounded-lg border bg-surface">
      <div className="flex h-[34px] items-center gap-6 border-b bg-surface-muted px-3">
        {Array.from({ length: columns }, (_, c) => (
          <Skeleton key={c} className="h-2.5 w-20" />
        ))}
      </div>
      {Array.from({ length: rows }, (_, r) => (
        <div key={r} className="flex h-10 items-center gap-6 border-b px-3 last:border-b-0">
          {Array.from({ length: columns }, (_, c) => (
            <Skeleton key={c} className={cn('h-3', c === 0 ? 'w-40' : 'w-20')} />
          ))}
        </div>
      ))}
    </div>
  )
}

/** Block placeholder for a page body or a panel. */
export function SkeletonBlock({ lines = 4, className }: { lines?: number; className?: string }) {
  return (
    <div role="status" aria-label="Loading" className={cn('space-y-3 rounded-lg border bg-surface p-4', className)}>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={cn('h-3', i === 0 ? 'w-1/3' : 'w-2/3')} />
      ))}
    </div>
  )
}

/** Summary-card row placeholder. */
export function SkeletonCards({ count = 4 }: { count?: number }) {
  return (
    <div role="status" aria-label="Loading" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="h-[104px] space-y-2 rounded-lg border bg-surface p-3">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-6 w-10" />
          <Skeleton className="h-3 w-32" />
        </div>
      ))}
    </div>
  )
}

function Box({ title, children, action, role }: { title: string; children?: ReactNode; action?: ReactNode; role?: string }) {
  return (
    <div role={role} className="rounded-lg border bg-surface px-6 py-8 text-center">
      <p className="text-sm font-medium">{title}</p>
      {children && <p className="mt-1 text-sm text-text-muted">{children}</p>}
      {action && <div className="mt-4 flex justify-center gap-2">{action}</div>}
    </div>
  )
}

/** Nothing yet: say what is missing and give the next step. */
export function EmptyNothing({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <Box title={title} action={action}>
      {children}
    </Box>
  )
}

/** No matches for the current filters, with Clear filters. */
export function EmptyNoMatches({ onClear }: { onClear: () => void }) {
  return (
    <Box
      title="No matches for these filters"
      action={
        <Button size="sm" variant="outline" onClick={onClear}>
          Clear filters
        </Button>
      }
    />
  )
}

/** Failed: what failed and a Retry. */
export function LoadFailed({ what, error, onRetry }: { what: string; error: Error; onRetry: () => void }) {
  return (
    <Box
      role="alert"
      title={`Could not load ${what}`}
      action={
        <Button size="sm" variant="outline" onClick={onRetry}>
          Retry
        </Button>
      }
    >
      {error.message}
    </Box>
  )
}
