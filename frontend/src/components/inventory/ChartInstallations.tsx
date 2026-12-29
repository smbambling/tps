import { InfoIcon, PencilIcon, PlusIcon, SearchIcon, Trash2Icon, UnlinkIcon } from 'lucide-react'
import { useState } from 'react'

import { addChartComponent, suggestId, useLabels, useProducts } from '@/api/queries'
import { ApiError } from '@/api/client'
import type {
  ChartInstallation,
  ComponentProfile,
  HelmAdoptResult,
  ServiceDraft,
  SoftwareInstallation,
} from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { Button } from '@/components/ui/button'
import { BulkBar, IconAction } from '@/components/table/toolkit'
import { Checkbox } from '@/components/ui/checkbox'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOptGroup, NativeSelectOption } from '@/components/ui/native-select'
import { cn } from '@/lib/utils'

import { SelectField, TextField } from './fields'
import { HelmDiscoveryDialog, ProvenanceBadge } from './HelmDiscoveryDialog'
import type { ReviewMarks } from './marks'

/**
 * Helm charts of one software set (SPEC §3, D-42): every instance using the set runs
 * them. Components are configured inside each chart: the installations it owns live in
 * the same set with `owner_chart_installation_id` set. Adding a chart creates and links
 * nothing.
 */
export function ChartInstallations({
  draft,
  profile,
  savedChartIds,
  marks,
  showIds = false,
  onChange,
  onAdopted,
}: {
  draft: ServiceDraft
  profile: ComponentProfile
  savedChartIds: Set<string>
  marks: ReviewMarks
  /** Chart installation IDs, installation IDs and repository overrides (Advanced). */
  showIds?: boolean
  onChange: (d: ServiceDraft) => void
  onAdopted: (r: HelmAdoptResult) => void
}) {
  const products = useProducts()
  const { label } = useLabels()
  const [discovering, setDiscovering] = useState<string | null>(null)
  const [editing, setEditing] = useState<Set<string>>(new Set())
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [adding, setAdding] = useState<string | null>(null)
  const charts = (products.data ?? []).filter((p) => p.package_type === 'helm-chart')
  const name = (id: string) => products.data?.find((p) => p.product_id === id)?.display_name ?? id
  /** M56 (D-73): a component naming a container image is one of its catalog builds. */
  const buildTags = (id: string) => {
    const p = products.data?.find((x) => x.product_id === id)
    return p?.package_type === 'image' ? (p.builds ?? []).map((b) => b.tag) : null
  }
  const installations = profile.installations
  const setCharts = profile.chart_installations
  const ipath = `component_profiles[${profile.profile_id}].chart_installations`

  const update = (patch: { charts?: ChartInstallation[]; installations?: SoftwareInstallation[] }) =>
    onChange({
      ...draft,
      component_profiles: draft.component_profiles.map((p) =>
        p.profile_id === profile.profile_id
          ? {
              ...p,
              installations: patch.installations ?? p.installations,
              chart_installations: patch.charts ?? p.chart_installations,
            }
          : p,
      ),
    })

  const setChart = (idx: number, patch: Partial<ChartInstallation>) =>
    update({ charts: setCharts.map((c, n) => (n === idx ? { ...c, ...patch } : c)) })

  const setInstallation = (iid: string, patch: Partial<SoftwareInstallation>) =>
    update({ installations: installations.map((i) => (i.installation_id === iid ? { ...i, ...patch } : i)) })

  const addChart = async () => {
    const product = charts[0]
    const base = `${draft.service_id || draft.display_name} ${product?.chart_name ?? 'chart'}`
    const id = await suggestId('chart_installation', base).then(
      (r) => r.id,
      () => '',
    )
    update({
      charts: [
        ...setCharts,
        {
          chart_installation_id: id,
          product_id: product?.product_id ?? '',
          chart_version: '',
          release_name: product?.chart_name ?? '',
          namespace: '',
          repo_url_override: null,
        },
      ],
    })
  }

  /** Removing a chart leaves its components as independent installations. */
  const removeChart = (idx: number) => {
    const id = setCharts[idx].chart_installation_id
    update({
      charts: setCharts.filter((_, n) => n !== idx),
      installations: installations.map((i) =>
        i.owner_chart_installation_id === id ? { ...i, owner_chart_installation_id: null } : i,
      ),
    })
  }

  const chartOptions = charts.map((p) => ({ value: p.product_id, label: p.display_name }))
  const discoveringChart = setCharts.find((c) => c.chart_installation_id === discovering)

  return (
    <section aria-label="Chart installations" className="space-y-2">
      <div className="flex items-center gap-2">
        <h4 className="text-sm font-semibold">Helm charts</h4>
        <Button size="sm" variant="ghost" onClick={addChart}>
          <PlusIcon /> Add chart
        </Button>
      </div>
      {products.isSuccess && charts.length === 0 && setCharts.length === 0 && (
        <p className="text-xs text-text-muted">
          Add a product with package type “Helm chart” in the Catalog to track charts.
        </p>
      )}
      {setCharts.map((c, idx) => {
        const owned = installations.filter((i) => i.owner_chart_installation_id === c.chart_installation_id)
        const options = chartOptions.some((o) => o.value === c.product_id)
          ? chartOptions
          : [{ value: c.product_id, label: c.product_id || 'Choose a chart' }, ...chartOptions]
        return (
          <div
            key={idx}
            className="space-y-2 rounded-md border p-2"
            aria-label={`Chart ${c.release_name || c.chart_installation_id}`}
          >
            <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
              <SelectField
                label="Chart"
                value={c.product_id}
                options={options}
                onChange={(v) => setChart(idx, { product_id: v })}
              />
              <TextField
                label="Chart version"
                path={`${ipath}[${c.chart_installation_id}].chart_version`}
                marks={marks}
                value={c.chart_version}
                onChange={(v) => setChart(idx, { chart_version: v })}
              />
              <TextField label="Release" value={c.release_name} onChange={(v) => setChart(idx, { release_name: v })} />
              <TextField label="Namespace" value={c.namespace} onChange={(v) => setChart(idx, { namespace: v })} />
              {showIds && (
                <TextField
                  label="Repository override"
                  value={c.repo_url_override}
                  placeholder="Catalog repository"
                  onChange={(v) => setChart(idx, { repo_url_override: v || null })}
                />
              )}
              {showIds && (
                <TextField
                  label="Chart installation ID"
                  value={c.chart_installation_id}
                  disabled={savedChartIds.has(c.chart_installation_id)}
                  hint={savedChartIds.has(c.chart_installation_id) ? 'Locked after the first save.' : undefined}
                  onChange={(v) => {
                    const old = c.chart_installation_id
                    update({
                      charts: setCharts.map((x, n) => (n === idx ? { ...x, chart_installation_id: v } : x)),
                      installations: installations.map((i) =>
                        i.owner_chart_installation_id === old ? { ...i, owner_chart_installation_id: v } : i,
                      ),
                    })
                  }}
                />
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={!c.product_id || !c.chart_version || !c.chart_installation_id}
                onClick={() => setDiscovering(c.chart_installation_id)}
              >
                <SearchIcon /> Discover components…
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={!c.chart_installation_id}
                aria-expanded={adding === c.chart_installation_id}
                onClick={() => setAdding((a) => (a === c.chart_installation_id ? null : c.chart_installation_id))}
              >
                <PlusIcon /> Add component
              </Button>
              <Button size="sm" variant="ghost" className="text-error" onClick={() => removeChart(idx)}>
                <Trash2Icon /> Remove chart
              </Button>
            </div>
            {adding === c.chart_installation_id && (
              <AddComponent
                draft={draft}
                profileId={profile.profile_id}
                chart={c}
                owned={owned.map((i) => i.product_id)}
                onAdded={(r) => {
                  setAdding(null)
                  onAdopted(r)
                }}
                onCancel={() => setAdding(null)}
              />
            )}
            {owned.length === 0 ? (
              <p className="text-xs text-text-muted">
                No components yet. Use Discover components to find what this chart installs, or Add component to
                enter one by hand.
              </p>
            ) : (
              <div className="space-y-2">
                <BulkBar
                  selected={owned.filter((i) => picked.has(i.installation_id)).length}
                  matching={owned.length}
                  onSelectAll={() => setPicked(new Set(owned.map((i) => i.installation_id)))}
                  onClear={() => setPicked(new Set())}
                >
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      const ids = new Set(
                        owned.filter((i) => picked.has(i.installation_id)).map((i) => i.installation_id),
                      )
                      update({
                        installations: installations.map((i) =>
                          ids.has(i.installation_id) ? { ...i, owner_chart_installation_id: null } : i,
                        ),
                      })
                      setPicked(new Set())
                    }}
                  >
                    <UnlinkIcon /> Unlink selected
                  </Button>
                </BulkBar>
                <table className="w-full text-sm" aria-label="Chart components">
                  <thead className="text-left text-xs text-text-muted">
                    <tr>
                      <th className="w-6 py-1" />
                      <th className="py-1 font-medium">Component</th>
                      {showIds && <th className="py-1 font-medium">Installation ID</th>}
                      <th className="py-1 font-medium">Version</th>
                      <th className="py-1 font-medium">From</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {owned.map((i) => {
                      const versionPath = profile
                        ? `component_profiles[${profile.profile_id}].installations[${i.installation_id}].recorded_version`
                        : ''
                      const flagged = !!versionPath && marks.has(versionPath)
                      const open = flagged || editing.has(i.installation_id)
                      return (
                        <tr key={i.installation_id} className="border-t">
                          <td className="py-1">
                            <Checkbox
                              aria-label={`Select ${name(i.product_id)}`}
                              checked={picked.has(i.installation_id)}
                              onCheckedChange={(c) =>
                                setPicked((p) => {
                                  const n = new Set(p)
                                  if (c) n.add(i.installation_id)
                                  else n.delete(i.installation_id)
                                  return n
                                })
                              }
                            />
                          </td>
                          <td className="py-1 pr-2">
                            {name(i.product_id)}
                            {buildTags(i.product_id) && (
                              <CellTip inline className="ml-1" text={BUILD_HELP}>
                                <span className="rounded-md border px-1.5 text-xs text-text-muted">build</span>
                              </CellTip>
                            )}
                          </td>
                          {showIds && <td className="py-1 pr-2 font-mono text-xs">{i.installation_id}</td>}
                          <td className="py-1 pr-2">
                            {open && buildTags(i.product_id) ? (
                              <NativeSelect
                                size="sm"
                                aria-label={`Build of ${i.installation_id}`}
                                className={cn('w-40 font-mono text-xs', flagged && 'ring-2 ring-warning')}
                                value={i.recorded_version ?? ''}
                                onChange={(e) => {
                                  if (versionPath) marks.clear(versionPath)
                                  // A picked build is entered by hand: it persists through chart changes.
                                  setInstallation(i.installation_id, {
                                    recorded_version: e.target.value || null,
                                    provenance: 'manual',
                                    chart_context: null,
                                    evidence_validity: 'unverified',
                                  })
                                }}
                              >
                                {!buildTags(i.product_id)?.includes(i.recorded_version ?? '') && (
                                  <NativeSelectOption value={i.recorded_version ?? ''}>
                                    {i.recorded_version ? `${i.recorded_version} (not in the catalog)` : 'Choose a build'}
                                  </NativeSelectOption>
                                )}
                                {buildTags(i.product_id)?.map((t) => (
                                  <NativeSelectOption key={t} value={t}>
                                    {t}
                                  </NativeSelectOption>
                                ))}
                              </NativeSelect>
                            ) : open ? (
                              <Input
                                aria-label={`Version of ${i.installation_id}`}
                                className={cn(
                                  'h-7 w-36 font-mono text-xs tabular-nums',
                                  flagged && 'ring-2 ring-warning',
                                )}
                                value={i.recorded_version ?? ''}
                                onChange={(e) => {
                                  if (versionPath) marks.clear(versionPath)
                                  // A typed version is a manual override: it persists through chart changes.
                                  setInstallation(i.installation_id, {
                                    recorded_version: e.target.value || null,
                                    provenance: 'manual',
                                    chart_context: null,
                                    evidence_validity: 'unverified',
                                  })
                                }}
                              />
                            ) : i.recorded_version ? (
                              <span className="font-mono text-xs tabular-nums">{i.recorded_version}</span>
                            ) : (
                              <UnknownVersion />
                            )}
                          </td>
                          <td className="py-1 pr-2">
                            <span className="inline-flex items-center gap-1">
                              <ProvenanceBadge provenance={i.provenance} />
                              {i.evidence_validity === 'stale-chart-context' && (
                                <CellTip
                                  inline
                                  className="rounded-sm border border-warning bg-warning-subtle px-1 text-xs text-warning"
                                  text={`${label('EvidenceValidity', i.evidence_validity)}: the chart version or repository changed since this version was discovered. Run Discover again or type the version.`}
                                >
                                  {label('EvidenceValidity', i.evidence_validity)}
                                </CellTip>
                              )}
                            </span>
                          </td>
                          <td className="py-1 text-right whitespace-nowrap">
                            {!open && (
                              <IconAction
                                label={`Change ${buildTags(i.product_id) ? 'build' : 'version'} of ${name(i.product_id)}`}
                                onClick={() => setEditing((e) => new Set(e).add(i.installation_id))}
                              >
                                <PencilIcon />
                              </IconAction>
                            )}
                            <IconAction
                              label={`Unlink ${i.installation_id}`}
                              onClick={() => setInstallation(i.installation_id, { owner_chart_installation_id: null })}
                            >
                              <UnlinkIcon />
                            </IconAction>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
                <p className="text-xs text-text-muted">
                  Unlinked components stay as independent software of this set.
                </p>
              </div>
            )}
          </div>
        )
      })}
      {discoveringChart && (
        <HelmDiscoveryDialog
          open
          onOpenChange={(o) => !o && setDiscovering(null)}
          draft={draft}
          profileId={profile.profile_id}
          chart={discoveringChart}
          independent={installations.filter((i) => i.owner_chart_installation_id === null)}
          onApplied={onAdopted}
        />
      )}
    </section>
  )
}

const BUILD_HELP =
  "A build of this container image from the catalog: its contents come with it. Its tag compares with the chart's newest version; pick another build only when you run one."

const UNKNOWN_HELP =
  "Discovery couldn't pick one version: the name matched several catalog products, or the chart lists different versions. Select Change to type the version, or run Discover components again to see the details."

function UnknownVersion() {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span />}
        tabIndex={0}
        aria-label={`Unknown version: ${UNKNOWN_HELP}`}
        className="inline-flex cursor-help items-center gap-1 text-xs text-text-muted"
      >
        Unknown <InfoIcon className="size-3" />
      </TooltipTrigger>
      <TooltipContent className="max-w-sm">{UNKNOWN_HELP}</TooltipContent>
    </Tooltip>
  )
}

/**
 * D-44 point 4: a component entered by hand, from the catalog only: a software product and a
 * version, or (M56) a container image and one of its builds (never a Helm chart, never one
 * the chart already owns), owned by the chart,
 * provenance "entered by hand". The backend builds the draft; a product not in the catalog
 * is added on the Catalog page first.
 */
function AddComponent({
  draft,
  profileId,
  chart,
  owned,
  onAdded,
  onCancel,
}: {
  draft: ServiceDraft
  profileId: string
  chart: ChartInstallation
  owned: string[]
  onAdded: (r: HelmAdoptResult) => void
  onCancel: () => void
}) {
  const products = useProducts()
  const [productId, setProductId] = useState('')
  const [version, setVersion] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const options = (products.data ?? []).filter((p) => p.package_type === 'software' && !owned.includes(p.product_id))
  // M56 (D-73): a container image with builds; the chart deploys one of them.
  const imageOptions = (products.data ?? []).filter(
    (p) => p.package_type === 'image' && (p.builds?.length ?? 0) > 0 && !owned.includes(p.product_id),
  )
  const image = imageOptions.find((p) => p.product_id === productId)
  const add = async () => {
    setBusy(true)
    setError(null)
    try {
      onAdded(
        await addChartComponent({
          draft,
          profile_id: profileId,
          chart_installation_id: chart.chart_installation_id,
          product_id: productId,
          version: version.trim() || null,
        }),
      )
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div role="group" aria-label={`Add a component to ${chart.release_name || chart.chart_installation_id}`} className="space-y-1">
      <div className="flex flex-wrap items-end gap-2">
        <label className="space-y-1">
          <span className="block text-xs text-text-muted">Catalog product</span>
          <NativeSelect
            size="sm"
            aria-label="Component product"
            value={productId}
            onChange={(e) => {
              setProductId(e.target.value)
              setVersion('')
            }}
          >
            <NativeSelectOption value="">Choose a product</NativeSelectOption>
            <NativeSelectOptGroup label="Software">
              {options.map((p) => (
                <NativeSelectOption key={p.product_id} value={p.product_id}>
                  {p.display_name}
                </NativeSelectOption>
              ))}
            </NativeSelectOptGroup>
            {imageOptions.length > 0 && (
              <NativeSelectOptGroup label="Container images (builds)">
                {imageOptions.map((p) => (
                  <NativeSelectOption key={p.product_id} value={p.product_id}>
                    {p.display_name}
                  </NativeSelectOption>
                ))}
              </NativeSelectOptGroup>
            )}
          </NativeSelect>
        </label>
        {image ? (
          <label className="space-y-1">
            <span className="block text-xs text-text-muted">Build</span>
            <NativeSelect
              size="sm"
              aria-label="Component build"
              className="font-mono"
              value={version}
              onChange={(e) => setVersion(e.target.value)}
            >
              <NativeSelectOption value="">Choose a build</NativeSelectOption>
              {(image.builds ?? []).map((b) => (
                <NativeSelectOption key={b.tag} value={b.tag}>
                  {b.tag}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </label>
        ) : (
          <label className="space-y-1">
            <span className="block text-xs text-text-muted">Version</span>
            <Input
              aria-label="Component version"
              className="h-8 w-36 font-mono text-xs tabular-nums"
              value={version}
              onChange={(e) => setVersion(e.target.value)}
            />
          </label>
        )}
        <Button size="sm" disabled={!productId || (!!image && !version) || busy} onClick={add}>
          Add to chart
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <LinkButton size="sm" variant="link" to="/catalog/new" target="_blank" rel="noreferrer">
          Not in the catalog? Add a product
        </LinkButton>
      </div>
      <p className="text-xs text-text-muted">
        Recorded as entered by hand; it keeps its version when the chart changes. The catalog opens in a new tab so
        this draft is kept.
      </p>
      {error && (
        <p role="alert" className="text-xs text-error">
          {error}
        </p>
      )}
    </div>
  )
}
