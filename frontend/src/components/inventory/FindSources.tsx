import { ExternalLinkIcon, SearchIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { findSources } from '@/api/queries'
import type { FindSourcesResult, SoftwareProductDraft, SourceCandidate } from '@/api/types'
import { Button } from '@/components/ui/button'

/**
 * Find sources (D-34): the backend searches endoflife.date, Anitya, Artifact Hub and known
 * repositories and ranks what it finds; the user picks one. Nothing is set until "Use".
 * `auto` runs the search once the product's name settles (create steps, `?find=1`).
 */
export function FindSources({
  draft,
  onUse,
  auto = false,
  title = 'Find sources',
}: {
  draft: SoftwareProductDraft
  onUse: (c: SourceCandidate) => void
  auto?: boolean
  title?: string
}) {
  const [result, setResult] = useState<FindSourcesResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const latest = useRef(draft)
  useEffect(() => {
    latest.current = draft
  })
  const run = async () => {
    if (!latest.current.display_name.trim() && !latest.current.product_id.trim()) return
    setBusy(true)
    setError(null)
    try {
      setResult(await findSources(latest.current))
    } catch (e) {
      setResult(null)
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const runRef = useRef(run)
  useEffect(() => {
    runRef.current = run
  })
  const name = draft.display_name.trim()
  useEffect(() => {
    if (!auto || name.length < 2) return
    const t = setTimeout(() => void runRef.current(), 500)
    return () => clearTimeout(t)
  }, [auto, name, draft.package_type])

  const used = (c: SourceCandidate) =>
    (c.release_source ?? null) === draft.release_source &&
    (!c.lifecycle_source || c.lifecycle_source === draft.lifecycle_source)

  return (
    <section aria-label={title} className="space-y-2 rounded-lg border bg-surface p-4">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="text-sm font-medium">{title}</h3>
        <Button size="sm" variant="outline" disabled={busy} onClick={() => void run()}>
          <SearchIcon /> {busy ? 'Searching' : result ? 'Search again' : 'Find sources'}
        </Button>
        <p className="text-xs text-text-muted">
          {draft.package_type === 'helm-chart'
            ? 'Searches Artifact Hub by chart name, then the chart repository.'
            : 'Searches endoflife.date, then release-monitoring.org, then known GitHub/GitLab repositories.'}
        </p>
      </div>
      {error && (
        <p role="alert" className="text-xs text-error">
          {error}
        </p>
      )}
      {result && (
        <div role="status" aria-label="Found sources" className="space-y-1">
          {result.candidates.length === 0 ? (
            <p className="text-xs text-text-muted">
              Nothing found by this name. Enter a source below, or Manual dates with a link to the vendor's policy.
            </p>
          ) : (
            <ul className="divide-y rounded-md border text-sm">
              {result.candidates.map((c) => (
                <li
                  key={`${c.provider}:${c.key ?? c.release_source}`}
                  className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 px-2 py-1.5"
                >
                  <div className="min-w-0 space-y-0.5">
                    <p className="flex flex-wrap items-baseline gap-x-2">
                      <span className="font-medium">{c.provider_label}</span>
                      <span className="truncate font-mono text-xs">{c.title}</span>
                      {c.latest_version && (
                        <span className="font-mono text-xs text-text-muted">latest {c.latest_version}</span>
                      )}
                      {c.source_url && (
                        <a
                          href={c.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-0.5 text-xs text-text-muted hover:underline"
                          aria-label={`${c.title} on ${c.provider_label}`}
                        >
                          {hostOf(c.source_url)}
                          <ExternalLinkIcon aria-hidden className="size-3" />
                        </a>
                      )}
                      {c.homepage && (
                        <a
                          href={c.homepage}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-0.5 text-xs text-text-muted hover:underline"
                          aria-label={`${c.title} homepage`}
                        >
                          {hostOf(c.homepage)}
                          <ExternalLinkIcon aria-hidden className="size-3" />
                        </a>
                      )}
                    </p>
                    {c.note && <p className="text-xs text-text-muted">{c.note}</p>}
                  </div>
                  {used(c) ? (
                    <span className="text-xs text-success">In use</span>
                  ) : (
                    <Button size="sm" variant="outline" aria-label={`Use ${c.provider_label} ${c.title}`} onClick={() => onUse(c)}>
                      Use
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {result.unavailable.length > 0 && (
            <p className="text-xs text-warning">Couldn't search {result.unavailable.join(' or ')} right now.</p>
          )}
        </div>
      )}
    </section>
  )
}

function hostOf(url: string): string {
  try {
    return new URL(url).host
  } catch {
    return url
  }
}
