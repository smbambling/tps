import { SkeletonBlock } from '@/components/page/States'
import { resultKind } from '@/lib/errors'
import { ResultPage } from '@/pages/ResultPage'

export { BackLink } from '@/components/page/Page'

/** Loading, not-found (404), unavailable (502) and failed states for the record detail pages. */
export function DetailState({
  error,
  back,
  backLabel,
  onRetry,
}: {
  error: Error | null
  what?: string
  back: string
  backLabel: string
  onRetry?: () => void
}) {
  if (error) {
    const kind = resultKind(error)
    if (kind) return <ResultPage kind={kind} back={{ to: back, label: backLabel }} />
    return (
      <div role="alert" className="rounded-lg border bg-surface p-6 text-center text-sm">
        <p className="font-medium">Could not load this record</p>
        <p className="mt-1 text-text-muted">{error.message}</p>
        {onRetry && (
          <button type="button" className="mt-3 text-primary hover:underline" onClick={onRetry}>
            Retry
          </button>
        )}
      </div>
    )
  }
  return (
    <div className="max-w-6xl space-y-4">
      <SkeletonBlock lines={2} />
      <SkeletonBlock lines={6} />
    </div>
  )
}
