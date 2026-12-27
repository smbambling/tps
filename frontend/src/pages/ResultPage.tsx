import { LinkButton } from '@/components/page/LinkButton'
import { resultKind } from '@/lib/errors'

/** Result pages (DESIGN.md §7): Record not found (404) and Source unavailable (502). */
export function ResultPage({
  kind,
  detail,
  back = { to: '/', label: 'Back to Overview' },
}: {
  kind: 'not-found' | 'unavailable'
  detail?: string
  back?: { to: string; label: string }
}) {
  const title = kind === 'not-found' ? 'Record not found' : 'Source unavailable'
  const text =
    kind === 'not-found'
      ? 'It may have been removed or its ID changed.'
      : 'The upstream source did not answer. Previous evidence is kept; try again later.'
  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <p className="font-mono text-xs text-text-muted">{kind === 'not-found' ? '404' : '502'}</p>
      <h1 className="mt-1 text-[20px] font-semibold">{title}</h1>
      <p className="mt-2 text-sm text-text-muted">{detail ?? text}</p>
      <div className="mt-6 flex justify-center">
        <LinkButton to={back.to} variant="outline" size="sm">
          {back.label}
        </LinkButton>
      </div>
    </div>
  )
}

export function NotFoundPage() {
  return <ResultPage kind="not-found" />
}

/** The result page for a failed record load; `fallback` for errors other than 404/502. */
export function ErrorResult({
  error,
  back,
  fallback,
}: {
  error: unknown
  back?: { to: string; label: string }
  fallback: React.ReactNode
}) {
  const kind = resultKind(error)
  return kind ? <ResultPage kind={kind} back={back} /> : <>{fallback}</>
}
