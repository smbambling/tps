import { CopyButton } from '@/components/report/badges'
import { cn } from '@/lib/utils'

/**
 * IDs locked by a first save, as one read-only muted line with a copy button per ID: "ID irrd"
 * or "IDs: IAD IRRd irrd-iad-instance  SEA IRRd irrd-sea-instance". Replaces a disabled ID
 * field: a locked ID can't change, but it still shows in URLs and the save review's paths.
 * Nothing renders for an empty list.
 */
export function SavedIds({ items, className }: { items: { label?: string; id: string }[]; className?: string }) {
  if (items.length === 0) return null
  return (
    <p className={cn('flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-text-muted', className)}>
      <span>{items.length === 1 && !items[0].label ? 'ID' : 'IDs:'}</span>
      {items.map((it) => (
        <span key={it.id} className="inline-flex items-center gap-1">
          {it.label && <span>{it.label}</span>}
          <code className="font-mono text-text">{it.id}</code>
          <CopyButton value={it.id} label={`Copy ID ${it.id}`} what="the ID" />
        </span>
      ))}
    </p>
  )
}
