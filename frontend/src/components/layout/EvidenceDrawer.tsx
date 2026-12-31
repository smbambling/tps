import { DatabaseIcon, RefreshCwIcon } from 'lucide-react'
import { Link } from 'react-router'

import { useProducts, useRebuild, useRefreshEvidence, useReportStatus, useEvidenceStatus } from '@/api/queries'
import type { RefreshRun, SourceResult } from '@/api/types'
import { StatusIcon, type StatusTone } from '@/components/report/Status'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent } from '@/components/ui/sheet'
import { formatDate, formatDateTime, plural } from '@/lib/format'
import { catalogEditHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

/** Evidence status tone: failures, then suggestions, then OK; never refreshed is neutral. */
function runTone(run: RefreshRun | null, warnings: number): StatusTone {
  if (run && run.failed_count > 0) return 'error'
  if (warnings > 0 || (run && run.advisory_count > 0)) return 'warning'
  return run ? 'success' : 'neutral'
}

/**
 * Sidebar footer evidence controls (D-30): the status opens the notifications drawer;
 * Refresh evidence fetches upstream evidence (manual only, O-2), then the report rebuilds.
 */
export function EvidenceFooter({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const status = useEvidenceStatus()
  const refresh = useRefreshEvidence()
  const report = useReportStatus()
  // The stored run first: a Catalog refresh of selected products replaces it too (M71).
  const run = status.data ?? refresh.data ?? null
  const warnings = report.data?.build_warnings.length ?? 0
  const problems = (run ? run.failed_count + run.advisory_count : 0) + warnings

  return (
    <div className="space-y-2">
      <button
        type="button"
        aria-label="Evidence status"
        aria-haspopup="dialog"
        onClick={() => onOpenChange(true)}
        className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-left text-xs text-text-muted hover:bg-surface hover:text-text"
      >
        <StatusIcon tone={runTone(run, warnings)} />
        <span className="min-w-0 flex-1 truncate">
          {run ? (
            <>
              Evidence <span className="font-mono">{formatDateTime(run.finished_at)}</span>
              {run.product_ids && <span>, {plural(run.product_ids.length, 'product')}</span>}
            </>
          ) : (
            'Evidence never refreshed'
          )}
        </span>
        {problems > 0 && (
          <span className="font-mono text-text" aria-label={`${problems} to review`}>
            {problems}
          </span>
        )}
      </button>
      <Button
        size="sm"
        variant="outline"
        className="w-full bg-surface"
        disabled={refresh.isPending}
        onClick={() => refresh.mutate(undefined)}
      >
        <DatabaseIcon className={cn(refresh.isPending && 'animate-pulse')} />
        {refresh.isPending ? 'Refreshing' : 'Refresh evidence'}
      </Button>
      {refresh.isError && (
        <p role="alert" className="text-xs text-error">
          Refresh failed: {refresh.error.message}
        </p>
      )}
      <EvidenceDrawer run={run} open={open} onOpenChange={onOpenChange} />
    </div>
  )
}

/** Notifications drawer: failures and suggestions per product, with links to fix them. */
function EvidenceDrawer({
  run,
  open,
  onOpenChange,
}: {
  run: RefreshRun | null
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const failed = run?.results.filter((r) => !r.ok) ?? []
  const advised = run?.results.filter((r) => r.advisory) ?? []
  const noted = run?.results.filter((r) => r.ok && r.note) ?? []
  // D-85: distro reads left for a later refresh (the budget or a rate limit); never a failure.
  const deferred = run?.results.filter((r) => (r.distro_not_checked ?? []).length > 0) ?? []
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        className="max-w-md"
        title="Evidence and report"
        description={
          !run
            ? 'Evidence never refreshed'
            : run.product_ids
              ? `Evidence refreshed ${formatDateTime(run.finished_at)} for ${plural(run.product_ids.length, 'product')}; the others keep their last refresh`
              : `Evidence refreshed ${formatDateTime(run.finished_at)}`
        }
      >
        <div className="space-y-6 p-4">
          {run && failed.length === 0 && advised.length === 0 && noted.length === 0 && deferred.length === 0 && (
            <p className="text-sm text-text-muted">Every source answered. No suggestions.</p>
          )}
          {failed.length > 0 && (
            <section aria-label="Failed sources" className="space-y-2">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold">
                <StatusIcon tone="error" /> Failed <span className="font-mono text-text-muted">{failed.length}</span>
              </h3>
              <p className="text-xs text-text-muted">Previous evidence from these sources is kept.</p>
              <SourceList results={failed} text={(r) => r.message} />
            </section>
          )}
          {advised.length > 0 && (
            <section aria-label="Source suggestions" className="space-y-2">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold">
                <StatusIcon tone="warning" /> Suggestions{' '}
                <span className="font-mono text-text-muted">{advised.length}</span>
              </h3>
              <p className="text-xs text-text-muted">endoflife.date is preferred where it lists the product.</p>
              <SourceList results={advised} text={(r) => r.advisory} />
            </section>
          )}
          {noted.length > 0 && (
            <section aria-label="Read another way" className="space-y-2">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold">
                <StatusIcon tone="warning" /> Read another way{' '}
                <span className="font-mono text-text-muted">{noted.length}</span>
              </h3>
              <SourceList results={noted} text={(r) => r.note} />
            </section>
          )}
          {deferred.length > 0 && (
            <section aria-label="Distro not checked this time" className="space-y-2">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold">
                Distro not checked this time{' '}
                <span className="font-mono text-text-muted">
                  {deferred.reduce((n, r) => n + (r.distro_not_checked ?? []).length, 0)}
                </span>
              </h3>
              <p className="text-xs text-text-muted">Read at a later refresh; every other result stands.</p>
              <ul className="divide-y rounded-lg border">
                {deferred.map((r) => (
                  <li key={`${r.kind}:${r.source}`} className="space-y-1 p-3">
                    <p className="flex flex-wrap gap-x-2 font-mono text-xs">
                      {(r.distro_not_checked ?? []).map((t) => (
                        <span key={t}>{t}</span>
                      ))}
                    </p>
                    <p className="text-xs">{r.distro_not_checked_reason}</p>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <ReportStatus />
        </div>
      </SheetContent>
    </Sheet>
  )
}

function SourceList({ results, text }: { results: SourceResult[]; text: (r: SourceResult) => string | null }) {
  const products = useProducts()
  const name = (id: string) => products.data?.find((p) => p.product_id === id)?.display_name ?? id
  return (
    <ul className="divide-y rounded-lg border">
      {results.map((r) => (
        <li key={`${r.kind}:${r.source}:${r.product_ids.join(',')}`} className="space-y-1 p-3">
          <p className="flex flex-wrap items-baseline gap-x-2">
            <span className="font-mono text-xs">{r.source}</span>
            <span className="text-xs text-text-muted">{r.kind}</span>
            {r.refreshed_at && (
              <span className="text-xs text-text-muted">
                read <span className="font-mono">{formatDateTime(r.refreshed_at)}</span>
              </span>
            )}
          </p>
          <p className="text-xs">{text(r)}</p>
          <p className="flex flex-wrap gap-x-3 text-xs">
            {r.product_ids.map((id) => (
              <Link key={id} to={catalogEditHref(id, 'sources')} className="text-primary hover:underline">
                Fix {name(id)}
              </Link>
            ))}
          </p>
        </li>
      ))}
    </ul>
  )
}

/** The report snapshot: when it was built, Rebuild, and any build warnings. */
function ReportStatus() {
  const status = useReportStatus()
  const rebuild = useRebuild()
  const meta = status.data
  if (!meta) return null
  return (
    <section aria-label="Report" className="space-y-2 border-t pt-4">
      <h3 className="text-sm font-semibold">Report</h3>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
        <dt className="text-text-muted">Assessed</dt>
        <dd className="font-mono">{formatDate(meta.assessment_date)}</dd>
        <dt className="text-text-muted">Built</dt>
        <dd className="font-mono">{formatDateTime(meta.generated_at)}</dd>
      </dl>
      <p className="text-xs text-text-muted">Saves and evidence refreshes already rebuild it.</p>
      <Button size="sm" variant="outline" disabled={rebuild.isPending} onClick={() => rebuild.mutate()}>
        <RefreshCwIcon /> Rebuild report
      </Button>
      {rebuild.isError && (
        <p role="alert" className="text-xs text-error">
          Rebuild failed: {rebuild.error.message}
        </p>
      )}
      {meta.build_warnings.length > 0 && (
        <ul role="status" className="space-y-1 text-xs text-warning">
          {meta.build_warnings.map((w) => (
            <li key={w.at} className="flex gap-1.5">
              <StatusIcon tone="warning" className="mt-0.5" />
              {w.message}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
