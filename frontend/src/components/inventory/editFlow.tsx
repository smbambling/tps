import { MoreHorizontalIcon } from 'lucide-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { toast } from 'sonner'

import { ApiError, BlockedError, ConflictError, STALE_MESSAGE } from '@/api/client'
import { invalidateAfterWrite, previewChange, saveChange } from '@/api/queries'
import type { EditFlow } from './useEditFlow'
import type { ChangePreview, ChangeRequest, ImpactWarning, TargetType } from '@/api/types'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'

export function ConflictBanner({ onReload }: { onReload: () => void }) {
  return (
    <div role="alert" className="flex items-center justify-between rounded-md border border-amber-400 bg-amber-50 px-3 py-2 text-sm">
      <span>{STALE_MESSAGE}</span>
      <Button size="sm" variant="outline" onClick={onReload}>
        Reload
      </Button>
    </div>
  )
}

export function ErrorNote({ error }: { error: ApiError | null }) {
  if (!error) return null
  const detail = error.detail as { errors?: { loc?: unknown[]; msg?: string }[] } | null
  return (
    <div role="alert" className="rounded-md border border-destructive/40 px-3 py-2 text-sm text-destructive">
      {error.message}
      {detail?.errors && (
        <ul className="mt-1 list-disc pl-5 text-xs">
          {detail.errors.map((e, i) => (
            <li key={i}>
              {(e.loc ?? []).join('.')}: {e.msg}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

const SEVERITY_ORDER: ImpactWarning['severity'][] = ['blocking', 'warning', 'info']
const SEVERITY_TEXT = { blocking: 'Blocking', warning: 'Warning', info: 'Info' }
const SEVERITY_TONE = {
  blocking: 'border-destructive/50 text-destructive',
  warning: 'border-amber-400 text-amber-800',
  info: 'border-border text-muted-foreground',
}

function show(v: unknown): string {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'string') return v
  return JSON.stringify(v)
}

export function Impacts({ impacts }: { impacts: ImpactWarning[] }) {
  const sorted = [...impacts].sort(
    (a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity),
  )
  if (sorted.length === 0) return null
  return (
    <ul className="space-y-1" aria-label="Impact warnings">
      {sorted.map((i, n) => (
        <li key={`${i.code}-${n}`} className={cn('rounded-md border px-2 py-1 text-xs', SEVERITY_TONE[i.severity])}>
          <span className="font-medium">{SEVERITY_TEXT[i.severity]}:</span> {i.message}
          {i.affected_ids.length > 0 && <span className="ml-1 font-mono">({i.affected_ids.join(', ')})</span>}
        </li>
      ))}
    </ul>
  )
}

/** Path | Current | Proposed, plus impacts (ui-design-system: edit preview). */
export function ReviewPanel({ preview }: { preview: ChangePreview }) {
  return (
    <section aria-label="Review changes" className="space-y-2 rounded-lg border p-3">
      <h3 className="text-sm font-semibold">Review changes</h3>
      <Impacts impacts={preview.impacts} />
      {preview.diffs.length === 0 ? (
        <p className="text-xs text-muted-foreground">No field changes.</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Path</TableHead>
              <TableHead>Current</TableHead>
              <TableHead>Proposed</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {preview.diffs.map((d) => (
              <TableRow key={d.path}>
                <TableCell className="font-mono text-xs">{d.path}</TableCell>
                <TableCell className="max-w-72 truncate font-mono text-xs" title={show(d.old_value)}>
                  {d.change_type === 'added' ? '—' : show(d.old_value)}
                </TableCell>
                <TableCell className="max-w-72 truncate font-mono text-xs" title={show(d.new_value)}>
                  {d.change_type === 'removed' ? <span className="text-destructive">removed</span> : show(d.new_value)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </section>
  )
}

/** Review changes · Save · More actions (Duplicate…, Remove…). */
export function EditActions({
  flow,
  canRemove,
  onRemove,
  onDuplicate,
}: {
  flow: EditFlow
  canRemove: boolean
  onRemove?: () => void
  onDuplicate?: () => void
}) {
  return (
    <div className="flex items-center gap-2">
      <Button size="sm" variant="outline" disabled={flow.busy || flow.conflict} onClick={flow.review}>
        Review changes
      </Button>
      <Button size="sm" disabled={!flow.preview || flow.blocked || flow.busy || flow.conflict} onClick={flow.save}>
        Save
      </Button>
      {(onDuplicate || (canRemove && onRemove)) && (
        <DropdownMenu>
          <DropdownMenuTrigger render={<Button size="sm" variant="ghost" aria-label="More actions" />}>
            <MoreHorizontalIcon />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-40">
            {onDuplicate && <DropdownMenuItem onClick={onDuplicate}>Duplicate…</DropdownMenuItem>}
            {canRemove && onRemove && (
              <DropdownMenuItem onClick={onRemove} className="text-destructive">
                Remove…
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </div>
  )
}

/** Removal: preview → confirm (SPEC §2.6). Blocked removals show the affected IDs. */
export function RemoveDialog({
  open,
  onOpenChange,
  targetType,
  targetId,
  baseRevision,
  name,
  onRemoved,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  targetType: TargetType
  targetId: string
  baseRevision: number
  name: string
  onRemoved: () => void
}) {
  const qc = useQueryClient()
  const [saveError, setSaveError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const request: ChangeRequest = {
    target_type: targetType,
    target_id: targetId,
    operation: 'remove',
    base_revision: baseRevision,
    payload: {},
    shared_profile_choices: [],
  }
  const check = useQuery({
    queryKey: ['remove-preview', request],
    queryFn: () => previewChange(request),
    enabled: open,
    gcTime: 0,
    staleTime: 0,
  })
  const err = saveError ?? check.error
  const conflict = err instanceof ConflictError
  const preview = err instanceof BlockedError ? err.preview : check.data
  const error = err && !conflict && !(err instanceof BlockedError) ? (err instanceof ApiError ? err : new ApiError(0, String(err))) : null
  const blocked = preview?.impacts.some((i) => i.severity === 'blocking') ?? true

  const remove = async () => {
    setBusy(true)
    setSaveError(null)
    try {
      await saveChange(request)
      onOpenChange(false)
      await invalidateAfterWrite(qc)
      toast.success(`Removed ${name}`)
      onRemoved()
    } catch (e) {
      setSaveError(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent className="sm:max-w-md">
        <AlertDialogHeader>
          <AlertDialogTitle>Remove {name}?</AlertDialogTitle>
          <AlertDialogDescription>This cannot be undone.</AlertDialogDescription>
        </AlertDialogHeader>
        {conflict && <p role="alert" className="text-sm text-amber-800">{STALE_MESSAGE}</p>}
        <ErrorNote error={error} />
        {preview ? <Impacts impacts={preview.impacts} /> : !error && <p className="text-xs text-muted-foreground">Checking…</p>}
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <Button
            variant="destructive"
            disabled={busy || blocked || conflict}
            onClick={remove}
          >
            Remove
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
