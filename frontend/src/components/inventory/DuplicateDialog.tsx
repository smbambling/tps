import { useState } from 'react'

import { ApiError } from '@/api/client'
import { duplicateDraft } from '@/api/queries'
import type { DuplicateDraft, DuplicateKind } from '@/api/types'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

/**
 * SPEC §2.4: the backend builds the copy (fresh IDs, no assessment notes). Platforms and
 * services ask for a shared or separate Jira component; instances take attribution from
 * the service and host platform components.
 */
export function DuplicateDialog({
  open,
  onOpenChange,
  kind,
  sourceId,
  instanceId,
  name,
  onReady,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  kind: DuplicateKind
  sourceId: string
  instanceId?: string
  name: string
  onReady: (draft: DuplicateDraft) => void
}) {
  const [jira, setJira] = useState<'shared' | 'separate'>('shared')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const askJira = kind !== 'instance'

  const go = async () => {
    setBusy(true)
    setError(null)
    try {
      const d = await duplicateDraft({ kind, source_id: sourceId, instance_id: instanceId ?? null, jira_component: jira })
      onOpenChange(false)
      onReady(d)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Duplicate {name}</DialogTitle>
          <DialogDescription>
            The copy opens in the editor unsaved. Names and IDs to review are highlighted; assessment notes are not copied.
          </DialogDescription>
        </DialogHeader>
        {askJira && (
          <fieldset className="space-y-1 text-sm">
            <legend className="mb-1 text-xs font-medium">Jira component</legend>
            <label className="flex items-center gap-2">
              <input type="radio" name="jira" checked={jira === 'shared'} onChange={() => setJira('shared')} />
              Shared with {name}
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" name="jira" checked={jira === 'separate'} onChange={() => setJira('separate')} />
              Separate component (enter it in the editor)
            </label>
          </fieldset>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button disabled={busy} onClick={go}>
            Duplicate
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
