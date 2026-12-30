import { useQueryClient } from '@tanstack/react-query'
import { InfoIcon, RotateCwIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { ApiError, STALE_MESSAGE } from '@/api/client'
import { adoptChart, discoverChart, keptChartRead, keys, saveChange, useLabels, useProducts } from '@/api/queries'
import type {
  AdoptSelection,
  ChartInstallation,
  ChartRead,
  HelmAdoptResult,
  HelmCandidate,
  HelmDiscovery,
  ServiceDraft,
} from '@/api/types'
import { Advanced } from '@/components/page/Advanced'
import { CellTip } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { FilePicker } from '@/components/page/FilePicker'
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
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

import { CatalogSuggestions, DeclaredImages } from './CatalogSuggestions'

const STATUS_TEXT: Record<HelmCandidate['status'], string> = {
  matched: 'Matched',
  ambiguous: 'Ambiguous',
  unmatched: 'Not in catalog',
  'manual-override': 'Entered by hand',
  'build-not-in-catalog': 'No build in catalog',
  'not-image': 'Software, not an image',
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
  /** D-44 point 5: replace the version entered by hand with the discovered one. */
  useDiscovered?: boolean
}

/** 2026-12-27T10:00:00Z → 2026-12-27 */
const day = (iso: string) => iso.slice(0, 10)

/** D-44 point 9: "Read 2026-12-27 from …82.2.0.tgz, kept copy". */
function readLine(r: ChartRead): string {
  return `Read ${day(r.read_at)} from ${r.source}${r.kept ? ', kept copy' : ''}`
}

const toBase64 = async (file: File) => {
  const bytes = new Uint8Array(await file.arrayBuffer())
  let bin = ''
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(bin)
}

const MAX_ARCHIVE_BYTES = 20 * 1024 * 1024

/**
 * SPEC §3: discovery reads the exact chart (archive + packaged subcharts) and optional
 * imported values or manifest; nothing is linked automatically. Candidates are selected
 * one by one (D-76): a chart default is recorded as an image of the chart's catalog version
 * (saved to the catalog here, through its own preview → save with a revision check); a tag
 * from values, a manifest or typed is the service's own build, left in the unsaved draft
 * for the editor's Save (D-4). D-75: only catalog image builds can be ticked.
 */
export function HelmDiscoveryDialog({
  open,
  onOpenChange,
  draft,
  profileId,
  chart,
  onApplied,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
  draft: ServiceDraft
  /** The software set that holds the chart (D-42). */
  profileId: string
  chart: ChartInstallation
  onApplied: (r: HelmAdoptResult) => void
}) {
  const products = useProducts()
  const qc = useQueryClient()
  const [archive, setArchive] = useState<File | null>(null)
  const [kept, setKept] = useState<ChartRead | null>(null)
  const [values, setValues] = useState<{ name: string; text: string } | null>(null)
  const [manifest, setManifest] = useState<{ name: string; text: string } | null>(null)
  const [found, setFound] = useState<HelmDiscovery | null>(null)
  const [choices, setChoices] = useState<Record<string, Choice>>({})
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  /** D-75: a chart deploys builds, so a candidate is matched to a catalog image with builds. */
  const images = (products.data ?? []).filter((p) => p.package_type === 'image' && (p.builds?.length ?? 0) > 0)
  /** M56 (D-73): an image candidate's catalog builds (tags), for its Build select. */
  const buildTags = (id: string) => (products.data?.find((p) => p.product_id === id)?.builds ?? []).map((b) => b.tag)
  const isImage = (id: string) => images.some((p) => p.product_id === id)
  const listed = (found?.candidates ?? []).filter((c) => c.build_in_catalog !== false && c.status !== 'not-image')
  const noBuild = (found?.candidates ?? []).filter((c) => c.build_in_catalog === false)
  const notImage = (found?.candidates ?? []).filter((c) => c.status === 'not-image')
  const name = (id: string) => products.data?.find((p) => p.product_id === id)?.display_name ?? id
  // Where Discover downloads the chart: the installation's override, else the catalog's repository.
  const repo =
    chart.repo_url_override || products.data?.find((p) => p.product_id === chart.product_id)?.chart_repo_url || null

  const downloadable = !!repo && /^https?:\/\//.test(repo)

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

  const rediscover = async (opts: { readAgain?: boolean; keptOnly?: boolean } = {}) => {
    if (archive && archive.size > MAX_ARCHIVE_BYTES) throw new Error('The chart archive is larger than 20 MB.')
    const upload = archive && !opts.keptOnly ? archive : null
    const r = await discoverChart({
      draft,
      profile_id: profileId,
      chart_installation_id: chart.chart_installation_id,
      values_yaml: opts.keptOnly ? null : (values?.text ?? null),
      manifest_yaml: opts.keptOnly ? null : (manifest?.text ?? null),
      archive_base64: upload ? await toBase64(upload) : null,
      archive_name: upload?.name ?? null,
      read_again: opts.readAgain ?? false,
    })
    setFound(r)
    // The upload is now the kept read; a later Discover uses it without uploading again.
    if (upload) setArchive(null)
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
              useDiscovered: was?.useDiscovered ?? false,
            },
          ]
        }),
      ),
    )
  }
  const discover = () => run(() => rediscover())
  const readAgain = () => run(() => rediscover({ readAgain: true }))

  // D-44 point 9: a chart version Discover has read before offers its components at once.
  const asked = useRef(false)
  useEffect(() => {
    if (!open || asked.current) return
    asked.current = true
    const target = { draft, profile_id: profileId, chart_installation_id: chart.chart_installation_id }
    keptChartRead(target).then(
      (r) => {
        setKept(r)
        if (r) void run(() => rediscover({ keptOnly: true }))
      },
      () => setKept(null),
    )
    // Once per opening: the draft changes as candidates are applied.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  const selections: AdoptSelection[] = (found?.candidates ?? []).flatMap((c): AdoptSelection[] => {
    const ch = choices[c.candidate_id]
    if (!ch?.checked || !ch.product_id) return []
    if (ch.useDiscovered) return [{ candidate: c, product_id: ch.product_id, use_discovered: true }]
    return [{ candidate: c, product_id: ch.product_id, version_override: ch.version || null }]
  })

  const apply = () =>
    run(async () => {
      const r = await adoptChart({
        draft,
        profile_id: profileId,
        chart_installation_id: chart.chart_installation_id,
        selections,
      })
      // D-76: the chart version's images are catalog data: saved now, before the draft
      // that picks them, with the chart product's revision (a stale one is a 409).
      if (r.product) {
        try {
          await saveChange({
            target_type: 'software_product',
            target_id: r.product.product_id,
            operation: 'upsert',
            base_revision: r.product_base_revision ?? 0,
            payload: r.product,
            shared_profile_choices: [],
          })
        } catch (e) {
          if (e instanceof ApiError && e.status === 409) throw new Error(STALE_MESSAGE)
          throw e
        }
        await qc.invalidateQueries({ queryKey: keys.inventory })
      }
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
          <p className="min-w-0 flex-1 text-xs text-text-muted" aria-live="polite">
            {found?.read ? (
              <>
                <span className="font-mono break-all">{readLine(found.read)}</span>
                {found.read.note ? `. ${found.read.note}` : ''}
              </>
            ) : archive ? (
              <>
                Reads the uploaded <span className="font-mono break-all">{archive.name}</span> instead of downloading.
              </>
            ) : kept ? (
              <>
                <span className="font-mono break-all">{readLine(kept)}</span>.
              </>
            ) : downloadable ? (
              <>
                Downloads {chart.chart_version} from <span className="font-mono break-all">{repo}</span>. Nothing to
                upload.
              </>
            ) : repo ? (
              <>
                Can't download from <span className="font-mono break-all">{repo}</span>: upload the chart archive below.
              </>
            ) : (
              <>No chart repository URL: upload the chart archive below.</>
            )}
          </p>
          {found?.read?.kept && found.read.origin === 'download' && (
            <Button size="sm" variant="outline" disabled={busy} onClick={readAgain}>
              <RotateCwIcon /> Read again
            </Button>
          )}
        </div>
        <Advanced title="Upload the chart archive (optional)" defaultOpen={Boolean(archive) || !downloadable}>
          <p className="text-xs text-text-muted">
            For a chart Discover can't download (a registry that needs a login, or OCI), upload the archive from{' '}
            <code className="font-mono">helm pull</code>. It is read the same way (up to 20 MB), then discarded; what
            was read is kept for {chart.chart_version}, so later runs need no upload. No registry credentials are stored.
          </p>
          <FilePicker
            label="Chart archive"
            accept=".tgz,.tar.gz,application/gzip"
            file={archive}
            onChange={setArchive}
            chooseLabel="Choose chart archive"
            hint={`the .tgz of ${chart.chart_version}, or drop it here`}
            disabled={busy}
          />
        </Advanced>
        <Advanced title="Add your deployed values (optional)" defaultOpen={Boolean(values || manifest)}>
          <p className="text-xs text-text-muted">
            Without these, versions are the chart's defaults. Add the values you deploy with (for example from{' '}
            <code className="font-mono">helm get values</code>) when they pin image tags, then select Discover again.
            Values need the archive itself: a downloadable chart is downloaded again, an uploaded one is uploaded with
            them.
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
              {listed.length === 0 ? (
                <p className="text-xs text-text-muted">The chart names no components.</p>
              ) : (
                <Table className="table-fixed">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-8" />
                      <TableHead>Found</TableHead>
                      <TableHead className="w-[22%]">Product</TableHead>
                      <TableHead className="w-32">Version</TableHead>
                      <TableHead className="w-28">Provenance</TableHead>
                      <TableHead className="w-52">Status</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {listed.map((c) => {
                      const ch = choices[c.candidate_id]
                      const byHand = c.status === 'manual-override'
                      const canUse = byHand && !!c.version
                      const locked = byHand && !ch?.useDiscovered
                      const options = c.product_ids.length > 1 ? c.product_ids : images.map((p) => p.product_id)
                      const imageChosen = !!ch?.product_id && isImage(ch.product_id)
                      const status = [
                        STATUS_TEXT[c.status],
                        c.existing_version ? `now ${c.existing_version}` : null,
                        c.note,
                      ]
                        .filter(Boolean)
                        .join(': ')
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
                          <TableCell className="text-xs">
                            <CellTip text={`${c.name} ${c.path}`}>
                              <span className="font-medium">{c.name}</span>{' '}
                              <span className="font-mono text-text-muted">{c.path}</span>
                            </CellTip>
                          </TableCell>
                          <TableCell>
                            {c.product_ids.length === 1 ? (
                              <CellTip text={name(c.product_ids[0])} className="text-xs">
                                {name(c.product_ids[0])}
                              </CellTip>
                            ) : (
                              <NativeSelect
                                size="sm"
                                className="w-full min-w-0"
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
                            {(c.build_in_catalog || imageChosen) && !byHand ? (
                              <NativeSelect
                                size="sm"
                                className="w-full min-w-0 font-mono"
                                aria-label={`Build for ${c.name}`}
                                value={ch?.useDiscovered ? (c.version ?? '') : (ch?.version ?? '')}
                                onChange={(e) => setChoice(c.candidate_id, { version: e.target.value })}
                              >
                                {!buildTags(ch?.product_id || c.product_ids[0]).includes(ch?.version ?? '') && (
                                  <NativeSelectOption value={ch?.version ?? ''}>Choose a build</NativeSelectOption>
                                )}
                                {buildTags(ch?.product_id || c.product_ids[0]).map((t) => (
                                  <NativeSelectOption key={t} value={t}>
                                    {t}
                                  </NativeSelectOption>
                                ))}
                              </NativeSelect>
                            ) : (
                            <Input
                              aria-label={`Version for ${c.name}`}
                              className="h-7 w-full font-mono text-xs tabular-nums"
                              placeholder={c.discovered_version ? `Unknown (${c.discovered_version}?)` : 'Unknown'}
                              disabled={byHand}
                              value={ch?.useDiscovered ? (c.version ?? '') : byHand ? (c.existing_version ?? '') : (ch?.version ?? '')}
                              onChange={(e) => setChoice(c.candidate_id, { version: e.target.value })}
                            />
                            )}
                          </TableCell>
                          <TableCell>
                            <ProvenanceBadge provenance={ch?.useDiscovered ? c.provenance : byHand ? 'manual' : c.provenance} />
                          </TableCell>
                          <TableCell className="text-xs">
                            <span className="flex min-w-0 items-center gap-1">
                              {canUse ? (
                                <label className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap">
                                  <input
                                    type="checkbox"
                                    aria-label={`Use discovered version ${c.version} for ${c.name} (entered by hand: ${c.existing_version ?? 'none'})`}
                                    checked={!!ch?.useDiscovered}
                                    onChange={(e) =>
                                      setChoice(c.candidate_id, { useDiscovered: e.target.checked, checked: e.target.checked })
                                    }
                                  />
                                  Use discovered version
                                </label>
                              ) : (
                                <span className="shrink-0">{STATUS_TEXT[c.status]}</span>
                              )}
                              {(c.note || c.existing_version || canUse) && (
                                <Tooltip>
                                  <TooltipTrigger
                                    render={<span tabIndex={0} />}
                                    aria-label={status}
                                    className="inline-flex shrink-0 cursor-help text-text-muted"
                                  >
                                    <InfoIcon className="size-3.5" />
                                  </TooltipTrigger>
                                  <TooltipContent className="max-w-sm">{status}</TooltipContent>
                                </Tooltip>
                              )}
                            </span>
                          </TableCell>
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              )}
              <p className="mt-1 text-xs text-text-muted">
                A chart default is recorded on the chart's version in the Catalog, shared by every service running it. A
                tag from your values, or another build picked, is this service's own build. A build entered by hand is
                kept unless you tick Use discovered version.
              </p>
            </section>
            {noBuild.length > 0 && (
              <section aria-label="Images with no build in the catalog" className="space-y-1">
                <h4 className="text-xs font-medium">Images with no build in the catalog</h4>
                <ul className="space-y-1 text-xs">
                  {noBuild.map((c) => (
                    <li key={c.candidate_id} className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{name(c.product_ids[0])}</span>
                      <span className="font-mono text-text-muted">
                        {c.discovered_version ?? 'no tag'} {c.path}
                      </span>
                      <ProvenanceBadge provenance={c.provenance} />
                      <LinkButton
                        size="sm"
                        variant="link"
                        to={`/catalog/${encodeURIComponent(c.product_ids[0])}?tab=builds`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Add the build in the Catalog
                      </LinkButton>
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-text-muted">
                  A chart deploys builds the catalog holds. Add the tag on the image's Builds, then select Discover again.
                </p>
              </section>
            )}
            {notImage.length > 0 && (
              <section aria-label="Software, not container images" className="space-y-1">
                <h4 className="text-xs font-medium">Software, not container images</h4>
                <ul className="space-y-1 text-xs">
                  {notImage.map((c) => (
                    <li key={c.candidate_id} className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{name(c.product_ids[0])}</span>
                      <span className="font-mono text-text-muted">
                        {c.discovered_version ?? 'no version'} {c.path}
                      </span>
                      <ProvenanceBadge provenance={c.provenance} />
                      {c.repository && (
                        <LinkButton
                          size="sm"
                          variant="link"
                          to={`/catalog/new?type=image&image=${encodeURIComponent(c.repository)}`}
                          target="_blank"
                          rel="noreferrer"
                        >
                          Add its image in the Catalog
                        </LinkButton>
                      )}
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-text-muted">
                  A chart deploys container images, so the software it brings comes inside their builds. Add the image
                  and the build it runs, then select Discover again.
                </p>
              </section>
            )}
            <DeclaredImages found={found} />
            <CatalogSuggestions
              key={found.suggestions.map((s) => s.suggestion_id).join('|')}
              found={found}
              onAdded={() => rediscover()}
            />
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button disabled={busy || selections.length === 0} onClick={apply}>
            Add selected
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
