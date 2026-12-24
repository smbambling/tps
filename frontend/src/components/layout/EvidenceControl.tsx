import { DatabaseIcon } from 'lucide-react'
import { useState } from 'react'

import { useEvidenceStatus, useRefreshEvidence } from '@/api/queries'
import type { RefreshRun } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { cn } from '@/lib/utils'

const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })

/** Manual evidence refresh (O-2): fetch upstream evidence, then the report rebuilds. */
export function EvidenceControl() {
  const status = useEvidenceStatus()
  const refresh = useRefreshEvidence()
  const [open, setOpen] = useState(false)
  const run = refresh.data ?? status.data ?? null

  return (
    <div className="space-y-1">
      <Button
        size="sm"
        variant="outline"
        className="w-full"
        disabled={refresh.isPending}
        onClick={() => refresh.mutate()}
      >
        <DatabaseIcon className={cn(refresh.isPending && 'animate-pulse')} />
        {refresh.isPending ? 'Refreshing…' : 'Refresh evidence'}
      </Button>
      <p className="text-xs text-muted-foreground" aria-label="Evidence status">
        {run ? `Evidence ${when(run.finished_at)}` : 'Evidence never refreshed'}
      </p>
      {run && run.failed_count > 0 && (
        <button
          type="button"
          className="text-left text-xs text-amber-700 underline decoration-dotted underline-offset-4"
          onClick={() => setOpen(true)}
        >
          {run.failed_count} {run.failed_count === 1 ? 'source' : 'sources'} failed
        </button>
      )}
      {refresh.isError && (
        <p role="alert" className="text-xs text-destructive">
          Refresh failed: {refresh.error.message}
        </p>
      )}
      {run && <SourcesDialog run={run} open={open} onOpenChange={setOpen} />}
    </div>
  )
}

function SourcesDialog({
  run,
  open,
  onOpenChange,
}: {
  run: RefreshRun
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const failed = run.results.filter((r) => !r.ok)
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Evidence sources that failed</DialogTitle>
          <DialogDescription>
            Previous evidence from these sources is kept. Refreshed {when(run.finished_at)}.
          </DialogDescription>
        </DialogHeader>
        <ul className="space-y-2 text-sm">
          {failed.map((r) => (
            <li key={`${r.kind}:${r.source}`}>
              <span className="font-mono text-xs">{r.source}</span>
              <span className="ml-2 text-xs text-muted-foreground">
                {r.kind} · {r.product_ids.join(', ')}
              </span>
              <p className="text-xs text-destructive">{r.message}</p>
            </li>
          ))}
        </ul>
      </DialogContent>
    </Dialog>
  )
}
