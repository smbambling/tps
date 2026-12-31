import { ExternalLinkIcon, SearchIcon } from 'lucide-react'
import { useState } from 'react'

import { findCpe } from '@/api/queries'
import type { CpeCandidates, SoftwareProductDraft } from '@/api/types'
import { Abbr } from '@/components/report/Abbr'
import { ColumnHeader } from '@/components/report/badges'
import { TOOLTIPS } from '@/components/report/tooltips'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

const PART: Record<'a' | 'o' | 'h', string> = { a: 'application', o: 'operating system', h: 'hardware' }

/**
 * D-89 §2: the catalog product's CPE vendor and product, read on the Vulnerabilities page.
 * Find searches NVD's CPE dictionary by the product's name and lists candidates to pick;
 * nothing is set until Use. The preview checks the format (`nvd_cpe_invalid`).
 */
export function NvdCpeField({
  draft,
  set,
}: {
  draft: SoftwareProductDraft
  set: (patch: Partial<SoftwareProductDraft>) => void
}) {
  const [result, setResult] = useState<CpeCandidates | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const name = draft.display_name.trim()
  const find = async () => {
    if (!name) return
    setBusy(true)
    setError(null)
    try {
      setResult(await findCpe(draft.product_id, name))
    } catch (e) {
      setResult(null)
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  const current = (draft.nvd_cpe ?? '').trim().toLowerCase()
  return (
    <section aria-label="Vulnerabilities from (NVD)" className="space-y-3 rounded-lg border bg-surface p-4">
      <div className="space-y-1">
        <p className="text-sm font-medium">
          <ColumnHeader tip={TOOLTIPS.vulnCpe} name="Vulnerabilities from (NVD)">
            Vulnerabilities from (<Abbr id="nvd" />)
          </ColumnHeader>
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            aria-label="Vulnerabilities from (NVD)"
            className="h-8 w-72 font-mono"
            value={draft.nvd_cpe ?? ''}
            placeholder="isc:bind"
            onChange={(e) => set({ nvd_cpe: e.target.value.trim() ? e.target.value : null })}
          />
          <Button size="sm" variant="outline" disabled={busy || !name} onClick={() => void find()}>
            <SearchIcon /> {busy ? 'Searching' : result ? 'Search again' : 'Find'}
          </Button>
        </div>
        <p className="text-xs text-text-muted">
          The <Abbr id="cpe" /> vendor and product, such as isc:bind or redhat:enterprise_linux. A full CPE name pasted
          from NVD keeps only those two. An operating system is read as one only when Operating system is ticked on
          Details. Left empty, the product is listed under Not checked.
        </p>
      </div>
      {error && (
        <p role="alert" className="text-xs text-error">
          {error}
        </p>
      )}
      {result && (
        <div role="status" aria-label="CPE candidates" className="space-y-1">
          {result.message ? (
            <p className="text-xs text-warning">NVD could not be searched: {result.message}</p>
          ) : result.candidates.length === 0 ? (
            <p className="text-xs text-text-muted">
              NVD&apos;s CPE dictionary lists nothing for {result.query}. Search NVD by another name, or type the CPE.
            </p>
          ) : (
            <ul className="divide-y rounded-md border text-sm">
              {result.candidates.map((c) => (
                <li key={`${c.part}:${c.cpe}`} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 px-2 py-1.5">
                  <p className="flex min-w-0 flex-wrap items-baseline gap-x-2">
                    <span className="font-mono text-xs">{c.cpe}</span>
                    <span className="truncate">{c.title}</span>
                    <span className="text-xs text-text-muted">
                      {PART[c.part]}, {c.entries} {c.entries === 1 ? 'entry' : 'entries'}
                    </span>
                    <a
                      href={`https://nvd.nist.gov/products/cpe/search/results?namingFormat=2.3&keyword=${encodeURIComponent(`cpe:2.3:${c.part}:${c.cpe}`)}`}
                      target="_blank"
                      rel="noreferrer"
                      aria-label={`${c.cpe} on NVD`}
                      className="inline-flex items-center gap-0.5 text-xs text-text-muted hover:underline"
                    >
                      nvd.nist.gov
                      <ExternalLinkIcon aria-hidden className="size-3" />
                    </a>
                  </p>
                  {current === c.cpe ? (
                    <span className="text-xs text-success">In use</span>
                  ) : (
                    <Button size="sm" variant="outline" aria-label={`Use ${c.cpe}`} onClick={() => set({ nvd_cpe: c.cpe })}>
                      Use
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
