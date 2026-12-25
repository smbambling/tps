import { ChevronRightIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

/** Rarely used fields (D-29), closed unless `defaultOpen` (e.g. it holds a value or a review mark). */
export function Advanced({
  title = 'Advanced',
  defaultOpen = false,
  children,
  className,
}: {
  title?: string
  defaultOpen?: boolean
  children: ReactNode
  className?: string
}) {
  return (
    <details open={defaultOpen || undefined} className={cn('group rounded-lg border px-3 py-2', className)}>
      <summary className="flex cursor-pointer list-none items-center gap-1 text-sm font-medium select-none">
        <ChevronRightIcon className="size-4 text-text-muted transition-transform group-open:rotate-90" />
        {title}
      </summary>
      <div className="mt-3 space-y-3">{children}</div>
    </details>
  )
}
