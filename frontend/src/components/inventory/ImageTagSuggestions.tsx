import { CheckIcon } from 'lucide-react'
import { useEffect, useState } from 'react'

import { useImageContents } from '@/api/queries'
import type { ContentProposal, SoftwareInstallation } from '@/api/types'
import { Button } from '@/components/ui/button'

import { ProvenanceBadge } from './HelmDiscoveryDialog'
import { freeId, newInstallation } from './installation'

const key = (p: ContentProposal) => `${p.name}:${p.version}`

/**
 * D-70: under a base image's "Inside", the contents its tag names (`postgres:15.20-trixie` →
 * PostgreSQL 15.20, Debian 13), read by the backend for known official images only. Nothing is
 * added until the user ticks a suggestion and adds it; added rows carry the provenance "Image
 * tag", and ticking a version that differs from the recorded one replaces it.
 */
export function ImageTagSuggestions({
  imageProductId,
  repository = null,
  tag,
  inside,
  takenIds,
  onChange,
}: {
  imageProductId: string
  /** The draft's typed repository; the saved product's is used when absent. */
  repository?: string | null
  tag: string
  inside: SoftwareInstallation[]
  takenIds: string[]
  onChange: (rows: SoftwareInstallation[]) => void
}) {
  const [debounced, setDebounced] = useState(tag)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(tag), 400)
    return () => clearTimeout(t)
  }, [tag])
  const query = useImageContents({
    product_id: imageProductId,
    repository,
    tag: debounced,
    contents: inside.map((c) => ({
      installation_id: c.installation_id,
      product_id: c.product_id,
      recorded_version: c.recorded_version,
      is_os_layer: c.is_os_layer,
    })),
  })
  const [ticked, setTicked] = useState<string[]>([])
  const data = query.data
  if (!data?.known || !debounced.trim() || (data.proposals.length === 0 && data.notes.length === 0)) return null
  const open = data.proposals.filter((p) => p.state === 'new' || p.state === 'differs')
  const chosen = open.filter((p) => ticked.includes(key(p)))

  const add = () => {
    let rows = [...inside]
    const ids = [...takenIds, ...inside.map((c) => c.installation_id)]
    for (const p of chosen) {
      const pid = p.product_id as string
      if (p.distro) rows = rows.map((r) => (r.is_os_layer ? { ...r, is_os_layer: false } : r))
      if (p.state === 'differs' && p.existing_installation_id) {
        rows = rows.map((r) =>
          r.installation_id === p.existing_installation_id
            ? { ...r, recorded_version: p.version, provenance: 'image-tag', is_os_layer: r.is_os_layer || p.distro }
            : r,
        )
      } else {
        const id = freeId(pid, ids)
        ids.push(id)
        rows.push({ ...newInstallation(pid), installation_id: id, recorded_version: p.version, provenance: 'image-tag', is_os_layer: p.distro })
      }
    }
    setTicked([])
    onChange(rows)
  }

  return (
    <div role="group" aria-label={`Suggested from the tag ${data.tag}`} className="space-y-2 rounded-lg border bg-surface-muted p-3">
      <div className="flex flex-wrap items-center gap-2">
        <h5 className="text-xs font-semibold">Suggested from the tag</h5>
        <ProvenanceBadge provenance="image-tag" />
      </div>
      {data.proposals.length > 0 && (
        <ul className="space-y-1 text-sm">
          {data.proposals.map((p) => {
            const what = `${p.product_name ?? p.name} ${p.version}${p.distro ? ' as the distro' : ''}`
            return (
              <li key={key(p)} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                {p.state === 'new' || p.state === 'differs' ? (
                  <label className="inline-flex items-center gap-2">
                    <input
                      type="checkbox"
                      aria-label={`Add ${what}`}
                      checked={ticked.includes(key(p))}
                      onChange={(e) =>
                        setTicked((t) => (e.target.checked ? [...t, key(p)] : t.filter((k) => k !== key(p))))
                      }
                    />
                    <span>
                      {p.product_name ?? p.name} <span className="font-mono text-xs tabular-nums">{p.version}</span>
                    </span>
                  </label>
                ) : (
                  <span className="inline-flex items-center gap-2 text-text-muted">
                    {p.state === 'inside' ? <CheckIcon className="size-4" aria-hidden /> : <span className="size-4" />}
                    <span>
                      {p.product_name ?? p.name} <span className="font-mono text-xs tabular-nums">{p.version}</span>
                    </span>
                  </span>
                )}
                {p.distro && <span className="rounded border px-1 text-[11px] text-text-muted">Distro</span>}
                <span className="text-xs text-text-muted">{p.reason}</span>
                {p.state === 'inside' && <span className="text-xs text-text-muted">Already inside</span>}
                {p.state === 'differs' && (
                  <span className="text-xs text-warning">
                    Recorded <span className="font-mono tabular-nums">{p.existing_version ?? 'no version'}</span>; adding replaces it
                  </span>
                )}
                {p.state === 'not_in_catalog' && (
                  <span className="text-xs">
                    <span className="text-text-muted">Not in the catalog. </span>
                    <a
                      href={`/catalog/new?name=${encodeURIComponent(p.name)}&find=1`}
                      target="_blank"
                      rel="noreferrer"
                      className="underline"
                    >
                      Add {p.name} in the Catalog
                    </a>
                  </span>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {data.notes.map((n) => (
        <p key={n} className="text-xs text-text-muted">
          {n}
        </p>
      ))}
      {open.length > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <Button size="sm" variant="outline" disabled={chosen.length === 0} onClick={add}>
            {chosen.length > 1 ? `Add ${chosen.length} ticked` : 'Add ticked'}
          </Button>
          <span className="text-xs text-text-muted">Read from the tag only; check what the image really holds.</span>
        </div>
      )}
    </div>
  )
}
