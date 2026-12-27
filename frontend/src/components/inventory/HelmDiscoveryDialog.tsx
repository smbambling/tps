import { useState } from 'react'

import { ApiError } from '@/api/client'
import { adoptChart, discoverChart, useLabels, useProducts } from '@/api/queries'
import type {
  AdoptSelection,
  ChartInstallation,
  HelmAdoptResult,
  HelmCandidate,
  HelmDiscovery,
  ServiceDraft,
  SoftwareInstallation,
} from '@/api/types'
import { Advanced } from '@/components/page/Advanced'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'

import { CatalogSuggestions, DeclaredImages } from './CatalogSuggestions'

const STATUS_TEXT: Record<HelmCandidate['status'], string> = {
  matched: 'Matched',
  ambiguous: 'Ambiguous',
  unmatched: 'Not in catalog',
  'manual-override': 'Manual override kept',
}

export function ProvenanceBadge({ provenance }: { provenance: string }) {
  const { label } = useLabels()
  const text = label('VersionProvenance', provenance)
  return (
    <span
      className={cn(
        'inline-flex items-center rounded border px-1 text-[11px] whitespace-nowrap',
        provenance === 'manual' ? 'border-border text-text-muted' : 'border-primary text-primary',
      )}
      aria-label={`Provenance: ${text}`}
    >
      {text}
    </span>
  )
}

interface Choice {
  checked: boolean
  product_id: string
  version: string
}

/**
 * SPEC §3: discovery reads the exact chart (archive + packaged subcharts) and optional
 * imported values or manifest; nothing is linked automatically. Candidates are selected
 * one by one, and linking an existing independent installation is a separate action.
 * The result is an unsaved draft: the editor's Save stores it (D-4).
 */
export function HelmDiscoveryDialog({
  open,
  onOpenChange,
  draft,
  profileId,
  chart,
  independent,
  onApplied,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  draft: ServiceDraft
  /** The software set that holds the chart (D-42). */
  profileId: string
  chart: ChartInstallation
  independent: SoftwareInstallation[]
  onApplied: (r: HelmAdoptResult) => void
}) {
  const products = useProducts()
  const [values, setValues] = useState<{ name: string; text: string } | null>(null)
  const [manifest, setManifest] = useState<{ name: string; text: string } | null>(null)
  const [found, setFound] = useState<HelmDiscovery | null>(null)
  const [choices, setChoices] = useState<Record<string, Choice>>({})
  const [links, setLinks] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const software = (products.data ?? []).filter((p) => p.package_type !== 'helm-chart')
  const name = (id: string) => products.data?.find((p) => p.product_id === id)?.display_name ?? id
  // Where Discover downloads the chart: the installation's override, else the catalog's repository.
  const repo =
    chart.repo_url_override || products.data?.find((p) => p.product_id === chart.product_id)?.chart_repo_url || null

  const read = async (file: File | undefined, set: (v: { name: string; text: string } | null) => void) =>
    set(file ? { name: file.name, text: await file.text() } : null)

  const run = async (fn: () => Promise<void>) => {
    setError(null)
    setBusy(true)
    try {
      await fn()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const rediscover = async () => {
    const r = await discoverChart({
      draft,
      profile_id: profileId,
      chart_installation_id: chart.chart_installation_id,
      values_yaml: values?.text ?? null,
      manifest_yaml: manifest?.text ?? null,
    })
    setFound(r)
    // Keep what the user already chose; a newly matched candidate gets its product.
    setChoices((prev) =>
      Object.fromEntries(
        r.candidates.map((c) => {
          const was = prev[c.candidate_id]
          const matched = c.product_ids.length === 1 ? c.product_ids[0] : ''
          return [
            c.candidate_id,
            {
              checked: was?.checked ?? false,
              product_id: was?.product_id || matched,
              version: was?.version ?? c.version ?? '',
            },
          ]
        }),
      ),
    )
  }
  const discover = () => run(rediscover)

  const selections: AdoptSelection[] = (found?.candidates ?? []).flatMap((c) => {
    const ch = choices[c.candidate_id]
    if (!ch?.checked || !ch.product_id) return []
    return [{ candidate: c, product_id: ch.product_id, version_override: ch.version || null }]
  })

  const apply = () =>
    run(async () => {
      const r = await adoptChart({
        draft,
        profile_id: profileId,
        chart_installation_id: chart.chart_installation_id,
        chart_context: found?.chart_context ?? null,
        selections,
        link_installation_ids: links,
      })
      onApplied(r)
      onOpenChange(false)
    })

  const setChoice = (id: string, patch: Partial<Choice>) =>
    setChoices((cs) => ({ ...cs, [id]: { ...cs[id], ...patch } }))

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>
            Discover components in {chart.release_name || chart.chart_installation_id} {chart.chart_version}
          </DialogTitle>
          <DialogDescription>
            Reads the exact chart archive and its packaged subcharts. Templates are never rendered and no cluster is
            contacted. Imported values or manifests are parsed, then discarded; they don't prove what is running.
          </DialogDescription>
        </DialogHeader>

        <div className="flex flex-wrap items-center gap-3 text-sm">
          <Button size="sm" disabled={busy} onClick={discover}>
            {busy && !found ? 'Discovering…' : 'Discover'}
          </Button>
          <p className="min-w-0 text-xs text-text-muted">
            {found ? (
              <>
                Read from <span className="font-mono break-all">{found.archive_url}</span>
              </>
            ) : repo ? (
              <>
                Downloads {chart.chart_version} from <span className="font-mono break-all">{repo}</span>. Nothing to
                upload.
              </>
            ) : (
              <>Downloads {chart.chart_version} from the chart repository Artifact Hub lists. Nothing to upload.</>
            )}
          </p>
        </div>
        <Advanced title="Add your deployed values (optional)" defaultOpen={Boolean(values || manifest)}>
          <p className="text-xs text-text-muted">
            Without these, versions are the chart's defaults. Add the values you deploy with (for example from{' '}
            <code className="font-mono">helm get values</code>) when they pin image tags, then select Discover again.
          </p>
          <div className="flex flex-wrap items-end gap-3 text-sm">
            <label className="space-y-1">
              <span className="block text-xs text-text-muted">Values file (optional)</span>
              <Input
                type="file"
                accept=".yaml,.yml"
                aria-label="Values file"
                className="h-8 w-64"
                onChange={(e) => void read(e.target.files?.[0], setValues)}
              />
            </label>
            <label className="space-y-1">
              <span className="block text-xs text-text-muted">Manifest (optional)</span>
              <Input
                type="file"
                accept=".yaml,.yml"
                aria-label="Manifest file"
                className="h-8 w-64"
                onChange={(e) => void read(e.target.files?.[0], setManifest)}
              />
            </label>
          </div>
        </Advanced>
        {error && (
          <p role="alert" className="text-sm text-error">
            {error}
          </p>
        )}

        {found && (
          <div className="max-h-[50vh] space-y-3 overflow-y-auto">
            {found.warnings.map((w) => (
              <p key={w} className="text-xs text-warning">
                {w}
              </p>
            ))}
            <section aria-label="Discovered candidates">
              <h4 className="text-xs font-medium">
                Discovered in {found.chart_name} {found.chart_version}
                {found.app_version ? ` (app ${found.app_version})` : ''}
              </h4>
              {found.candidates.length === 0 ? (
                <p className="text-xs text-text-muted">The chart names no components.</p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-8" />
                      <TableHead>Found</TableHead>
                      <TableHead>Product</TableHead>
                      <TableHead>Version</TableHead>
                      <TableHead>Provenance</TableHead>
                      <TableHead>Status</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {found.candidates.map((c) => {
                      const ch = choices[c.candidate_id]
                      const locked = c.status === 'manual-override'
                      const options = c.product_ids.length > 1 ? c.product_ids : software.map((p) => p.product_id)
                      return (
                        <TableRow key={c.candidate_id}>
                          <TableCell>
                            <input
                              type="checkbox"
                              aria-label={`Select ${c.name} (${c.path})`}
                              disabled={locked}
                              checked={!!ch?.checked}
                              onChange={(e) => setChoice(c.candidate_id, { checked: e.target.checked })}
                            />
                          </TableCell>
                          <TableCell className="max-w-64 truncate text-xs" title={c.path}>
                            <span className="font-medium">{c.name}</span>{' '}
                            <span className="font-mono text-text-muted">{c.path}</span>
                          </TableCell>
                          <TableCell>
                            {c.product_ids.length === 1 ? (
                              <span className="text-xs">{name(c.product_ids[0])}</span>
                            ) : (
                              <NativeSelect
                                size="sm"
                                aria-label={`Product for ${c.name}`}
                                value={ch?.product_id ?? ''}
                                onChange={(e) => setChoice(c.candidate_id, { product_id: e.target.value })}
                              >
                                <NativeSelectOption value="">Choose…</NativeSelectOption>
                                {options.map((id) => (
                                  <NativeSelectOption key={id} value={id}>
                                    {name(id)}
                                  </NativeSelectOption>
                                ))}
                              </NativeSelect>
                            )}
                          </TableCell>
                          <TableCell>
                            <Input
                              aria-label={`Version for ${c.name}`}
                              className="h-7 w-32 font-mono text-xs tabular-nums"
                              placeholder={c.discovered_version ? `Unknown (${c.discovered_version}?)` : 'Unknown'}
                              disabled={locked}
                              value={ch?.version ?? ''}
                              onChange={(e) => setChoice(c.candidate_id, { version: e.target.value })}
                            />
                          </TableCell>
                          <TableCell>
                            <ProvenanceBadge provenance={c.provenance} />
                          </TableCell>
                          <TableCell className="text-xs" title={c.note ?? undefined}>
                            {STATUS_TEXT[c.status]}
                            {c.existing_version && (
                              <span className="ml-1 font-mono text-text-muted">now {c.existing_version}</span>
                            )}
                            {c.note && <span className="text-text-muted">: {c.note}</span>}
                          </TableCell>
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              )}
              <p className="mt-1 text-xs text-text-muted">
                A typed version that differs from the discovered one is recorded as a manual override.
              </p>
            </section>
            <DeclaredImages found={found} />
            <CatalogSuggestions
              key={found.suggestions.map((s) => s.suggestion_id).join('|')}
              found={found}
              onAdded={rediscover}
            />
          </div>
        )}

        <section aria-label="Existing independent installations" className="space-y-1">
          <h4 className="text-xs font-medium">Existing independent installations</h4>
          {independent.length === 0 ? (
            <p className="text-xs text-text-muted">None in this instance's software set.</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {independent.map((i) => (
                <li key={i.installation_id} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    aria-label={`Link ${i.installation_id} to this chart`}
                    checked={links.includes(i.installation_id)}
                    onChange={(e) =>
                      setLinks((ls) =>
                        e.target.checked ? [...ls, i.installation_id] : ls.filter((x) => x !== i.installation_id),
                      )
                    }
                  />
                  <span>{name(i.product_id)}</span>
                  <span className="font-mono text-xs text-text-muted">
                    {i.installation_id}, version {i.recorded_version ?? "not recorded"}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="text-xs text-text-muted">Linking keeps the installation's version and provenance.</p>
        </section>

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button disabled={busy || (selections.length === 0 && links.length === 0)} onClick={apply}>
            Add selected to draft
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
