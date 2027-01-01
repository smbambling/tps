import { MoreHorizontalIcon } from 'lucide-react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { toast } from 'sonner'

import { ApiError, BlockedError, ConflictError, STALE_MESSAGE } from '@/api/client'
import { invalidateAfterWrite, previewChange, saveChange } from '@/api/queries'
import type { EditFlow } from './useEditFlow'
import type { ChangePreview, ChangeRequest, ChangeTarget, ImpactWarning } from '@/api/types'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { CellTip } from '@/components/page/CellTip'
import { Button } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'

export function ConflictBanner({ onReload }: { onReload: () => void }) {
  // The save that hit the conflict can't go on: focus goes to the way out (M22).
  const reload = useRef<HTMLButtonElement>(null)
  useEffect(() => reload.current?.focus(), [])
  return (
    <div
      role="alert"
      className="flex items-center justify-between rounded-md border border-warning bg-warning-subtle px-3 py-2 text-sm"
    >
      <span>{STALE_MESSAGE}</span>
      <Button ref={reload} size="sm" variant="outline" onClick={onReload}>
        Reload
      </Button>
    </div>
  )
}

export function ErrorNote({ error }: { error: ApiError | null }) {
  if (!error) return null
  const detail = error.detail as { errors?: { loc?: unknown[]; msg?: string }[] } | null
  return (
    <div role="alert" className="rounded-md border border-error px-3 py-2 text-sm text-error">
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
  blocking: 'border-error text-error',
  warning: 'border-warning text-warning',
  info: 'border-border text-text-muted',
}

function show(v: unknown): string {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'string') return v
  return JSON.stringify(v)
}

export function Impacts({ impacts }: { impacts: ImpactWarning[] }) {
  const sorted = [...impacts].sort((a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity))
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

/**
 * Path | Current | Proposed, plus impacts (D-4). Shown when a save needs confirming
 * (warnings), is blocked, or the user asked to "Show changes".
 */
export function ReviewPanel({ preview, onClose }: { preview: ChangePreview; onClose?: () => void }) {
  const blocked = preview.impacts.some((i) => i.severity === 'blocking')
  const warned = preview.impacts.some((i) => i.severity === 'warning')
  const title = blocked ? "Can't save yet" : warned ? 'Check before saving' : 'Changes'
  return (
    <section aria-label={title} className="space-y-2 rounded-lg border p-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{title}</h3>
        {onClose && (
          <Button size="sm" variant="ghost" onClick={onClose}>
            Hide
          </Button>
        )}
      </div>
      {warned && !blocked && (
        <p className="text-xs text-text-muted">Read the warnings, then select Confirm save.</p>
      )}
      <Impacts impacts={preview.impacts} />
      {preview.diffs.length === 0 ? (
        <p className="text-xs text-text-muted">No field changes.</p>
      ) : (
        <Table className="table-fixed">
          <TableHeader>
            <TableRow>
              <TableHead>Path</TableHead>
              <TableHead className="w-[25%]">Current</TableHead>
              <TableHead className="w-[25%]">Proposed</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {preview.diffs.map((d) => (
              <TableRow key={d.path}>
                <TableCell className="font-mono text-xs">
                  {/* Truncates from the start: the end of a path names the field. */}
                  <CellTip text={d.path} className="text-left [direction:rtl]">
                    <bdi>{d.path}</bdi>
                  </CellTip>
                </TableCell>
                <TableCell className="font-mono text-xs">
                  {d.change_type === 'added' ? '—' : <CellTip text={show(d.old_value)}>{show(d.old_value)}</CellTip>}
                </TableCell>
                <TableCell className="font-mono text-xs">
                  {d.change_type === 'removed' ? (
                    <span className="text-error">removed</span>
                  ) : (
                    <CellTip text={show(d.new_value)}>{show(d.new_value)}</CellTip>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </section>
  )
}

/** Save (or Confirm save) · More actions (Show changes, Duplicate…, Remove…). */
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
  const unavailable = flow.blocked || flow.busy || flow.conflict
  return (
    <div className="flex items-center gap-2">
      {/* aria-disabled, not disabled: the button keeps keyboard focus while it saves, then
          reads Confirm save, so the keyboard path is Save, Enter, read, Enter (M22). */}
      <Button
        size="sm"
        data-save=""
        aria-disabled={unavailable || undefined}
        className="aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
        onClick={() => {
          if (!unavailable) void flow.save()
        }}
      >
        {flow.busy ? 'Saving…' : flow.confirming ? 'Confirm save' : 'Save'}
      </Button>
      <DropdownMenu>
        <DropdownMenuTrigger render={<Button size="sm" variant="ghost" aria-label="More actions" />}>
          <MoreHorizontalIcon />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-40">
          <DropdownMenuItem disabled={flow.busy || flow.conflict} onClick={() => void flow.review()}>
            Show changes
          </DropdownMenuItem>
          {onDuplicate && <DropdownMenuItem onClick={onDuplicate}>Duplicate…</DropdownMenuItem>}
          {canRemove && onRemove && (
            <DropdownMenuItem onClick={onRemove} className="text-error">
              Remove…
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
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
  targetType: ChangeTarget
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
  const error =
    err && !conflict && !(err instanceof BlockedError)
      ? err instanceof ApiError
        ? err
        : new ApiError(0, String(err))
      : null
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
        {conflict && (
          <p role="alert" className="text-sm text-warning">
            {STALE_MESSAGE}
          </p>
        )}
        <ErrorNote error={error} />
        {preview ? (
          <Impacts impacts={preview.impacts} />
        ) : (
          !error && <p className="text-xs text-text-muted">Checking…</p>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <Button variant="destructive" disabled={busy || blocked || conflict} onClick={remove}>
            Remove
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

/**
 * Sticky Save bar (D-29): unsaved flag, Discard, Save / Confirm save and More actions.
 * Review, conflict and error notes sit directly above it so they are seen when saving.
 */
export function SaveBar({
  flow,
  dirty,
  onDiscard,
  canRemove,
  onRemove,
  onDuplicate,
  onReload,
  extra,
  className,
}: {
  flow: EditFlow
  dirty: boolean
  /** Decisions needed before saving (e.g. the shared software set choice). */
  extra?: ReactNode
  onDiscard: () => void
  canRemove: boolean
  onRemove?: () => void
  onDuplicate?: () => void
  onReload: () => void
  className?: string
}) {
  const bar = useRef<HTMLDivElement>(null)
  return (
    <div ref={bar} className={cn('sticky bottom-0 z-10 space-y-2 border-t bg-background py-3', className)}>
      {flow.conflict && <ConflictBanner onReload={onReload} />}
      <ErrorNote error={flow.error} />
      {extra}
      {flow.preview && (
        <div className="max-h-[40vh] overflow-y-auto">
          <ReviewPanel preview={flow.preview} onClose={flow.reset} />
        </div>
      )}
      <div className="flex items-center justify-between gap-3">
        <p role="status" className={cn('text-sm', dirty ? 'font-medium text-warning' : 'text-text-muted')}>
          {dirty ? 'Unsaved changes' : 'No unsaved changes'}
        </p>
        <div className="flex items-center gap-2">
          {dirty && (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                onDiscard()
                // Discard goes away with the changes; keep focus in the bar (M22).
                bar.current?.querySelector<HTMLElement>('[data-save]')?.focus()
              }}
              disabled={flow.busy}
            >
              Discard
            </Button>
          )}
          <EditActions flow={flow} canRemove={canRemove} onRemove={onRemove} onDuplicate={onDuplicate} />
        </div>
      </div>
    </div>
  )
}
