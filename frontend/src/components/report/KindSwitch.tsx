import type { FocusKind } from '@/api/types'
import { KIND_CHOICES } from '@/lib/kinds'
import { cn } from '@/lib/utils'

import { ColumnHeader } from './badges'
import type { Tip } from './tooltips'

/**
 * Kind (D-54, D-66): All / Platforms / Container images / Services as a small segmented control,
 * never a tab bar (D-47). On Where to focus and Completed work; the backend narrows the records.
 */
export function KindSwitch({ kind, onKind, tip }: { kind: FocusKind; onKind: (k: FocusKind) => void; tip: Tip }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-text-muted">
      <ColumnHeader tip={tip}>Kind</ColumnHeader>
      <span role="group" aria-label="Kind" className="inline-flex flex-wrap gap-0.5 rounded-lg bg-border p-0.5">
        {KIND_CHOICES.map((k) => (
          <button
            key={k.value}
            type="button"
            aria-pressed={kind === k.value}
            onClick={() => kind !== k.value && onKind(k.value)}
            className={cn(
              'h-6 rounded-md px-2 text-xs transition-colors',
              kind === k.value ? 'bg-surface font-medium text-text shadow-raised' : 'text-text-muted hover:text-text',
            )}
          >
            {k.label}
          </button>
        ))}
      </span>
    </span>
  )
}
