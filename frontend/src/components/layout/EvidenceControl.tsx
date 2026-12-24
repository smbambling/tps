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
          className="block text-left text-xs text-amber-700 underline decoration-dotted underline-offset-4"
          onClick={() => setOpen(true)}
        >
          {run.failed_count} {run.failed_count === 1 ? 'source' : 'sources'} failed
        </button>
      )}
      {run && run.advisory_count > 0 && (
        <button
          type="button"
          className="block text-left text-xs text-muted-foreground underline decoration-dotted underline-offset-4"
          onClick={() => setOpen(true)}
        >
          {run.advisory_count} source {run.advisory_count === 1 ? 'suggestion' : 'suggestions'}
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
  const advised = run.results.filter((r) => r.advisory)
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Evidence sources</DialogTitle>
          <DialogDescription>Refreshed {when(run.finished_at)}.</DialogDescription>
        </DialogHeader>
        {failed.length > 0 && (
          <section aria-label="Failed sources" className="space-y-2">
            <h3 className="text-sm font-semibold">Failed</h3>
            <p className="text-xs text-muted-foreground">Previous evidence from these sources is kept.</p>
            <SourceList results={failed} text={(r) => r.message} className="text-destructive" />
          </section>
        )}
        {advised.length > 0 && (
          <section aria-label="Source suggestions" className="space-y-2">
            <h3 className="text-sm font-semibold">Suggestions</h3>
            <p className="text-xs text-muted-foreground">
              endoflife.date is preferred; change the source in the Catalog editor.
            </p>
            <SourceList results={advised} text={(r) => r.advisory} className="text-foreground" />
          </section>
        )}
      </DialogContent>
    </Dialog>
  )
}

function SourceList({
  results,
  text,
  className,
}: {
  results: RefreshRun['results']
  text: (r: RefreshRun['results'][number]) => string | null
  className: string
}) {
  return (
    <ul className="space-y-2 text-sm">
      {results.map((r) => (
        <li key={`${r.kind}:${r.source}`}>
          <span className="font-mono text-xs">{r.source}</span>
          <span className="ml-2 text-xs text-muted-foreground">
            {r.kind} · {r.product_ids.join(', ')}
          </span>
          <p className={cn('text-xs', className)}>{text(r)}</p>
        </li>
      ))}
    </ul>
  )
}
