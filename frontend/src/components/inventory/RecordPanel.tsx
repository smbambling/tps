import { useState, type ReactNode } from 'react'

import type { TargetType } from '@/api/types'

import { ConflictBanner, EditActions, ErrorNote, RemoveDialog, ReviewPanel } from './editFlow'
import { useEditFlow } from './useEditFlow'

/** Preview → save panel for flat records (teams, catalog products). */
export function RecordPanel<T extends object>({
  title,
  targetType,
  targetId,
  baseRevision,
  draft,
  name,
  onSaved,
  onRemoved,
  onReload,
  children,
}: {
  title: string
  targetType: TargetType
  targetId: string
  baseRevision: number
  draft: T
  name: string
  onSaved: (id: string) => void
  onRemoved: () => void
  onReload: () => void
  children: ReactNode
}) {
  const [removing, setRemoving] = useState(false)
  const flow = useEditFlow({
    targetType,
    targetId,
    baseRevision,
    payload: draft,
    onSaved: (r) => onSaved(r.target_id),
  })
  return (
    <section className="space-y-3 rounded-lg border p-3" aria-label={title}>
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold">{title}</h3>
        <EditActions flow={flow} canRemove={baseRevision > 0} onRemove={() => setRemoving(true)} />
      </div>
      {flow.conflict && <ConflictBanner onReload={onReload} />}
      <ErrorNote error={flow.error} />
      {children}
      {flow.preview && <ReviewPanel preview={flow.preview} onClose={flow.reset} />}
      {baseRevision > 0 && (
        <RemoveDialog
          open={removing}
          onOpenChange={setRemoving}
          targetType={targetType}
          targetId={targetId}
          baseRevision={baseRevision}
          name={name}
          onRemoved={onRemoved}
        />
      )}
    </section>
  )
}
