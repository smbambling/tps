import { InfoIcon, PencilIcon, PlusIcon, SearchIcon, Trash2Icon, UnlinkIcon } from 'lucide-react'
import { useState } from 'react'

import { suggestId, useLabels, useProducts } from '@/api/queries'
import type {
  ChartInstallation,
  ComponentProfile,
  HelmAdoptResult,
  ServiceDraft,
  ServiceInstance,
  SoftwareInstallation,
} from '@/api/types'
import { Button } from '@/components/ui/button'
import { BulkBar, IconAction } from '@/components/table/toolkit'
import { Checkbox } from '@/components/ui/checkbox'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'

import { SelectField, TextField } from './fields'
import { HelmDiscoveryDialog, ProvenanceBadge } from './HelmDiscoveryDialog'
import type { ReviewMarks } from './marks'

/**
 * Chart installations of one instance (SPEC §3). Components are configured inside each
 * chart: the installations it owns live in the instance's profile with
 * `owner_chart_installation_id` set. Adding a chart creates and links nothing.
 */
export function ChartInstallations({
  draft,
  instance,
  profile,
  savedChartIds,
  marks,
  showIds = false,
  onChange,
  onAdopted,
}: {
  draft: ServiceDraft
  instance: ServiceInstance
  profile: ComponentProfile | undefined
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
  const charts = (products.data ?? []).filter((p) => p.package_type === 'helm-chart')
  const name = (id: string) => products.data?.find((p) => p.product_id === id)?.display_name ?? id
  const installations = profile?.installations ?? []
  const ipath = `instances[${instance.instance_id}].chart_installations`

  const update = (patch: { charts?: ChartInstallation[]; installations?: SoftwareInstallation[] }) =>
    onChange({
      ...draft,
      instances: draft.instances.map((i) =>
        i.instance_id === instance.instance_id
          ? { ...i, chart_installations: patch.charts ?? i.chart_installations }
          : i,
      ),
      component_profiles: draft.component_profiles.map((p) =>
        profile && p.profile_id === profile.profile_id
          ? { ...p, installations: patch.installations ?? p.installations }
          : p,
      ),
    })

  const setChart = (idx: number, patch: Partial<ChartInstallation>) =>
    update({ charts: instance.chart_installations.map((c, n) => (n === idx ? { ...c, ...patch } : c)) })

  const setInstallation = (iid: string, patch: Partial<SoftwareInstallation>) =>
    update({ installations: installations.map((i) => (i.installation_id === iid ? { ...i, ...patch } : i)) })

  const addChart = async () => {
    const product = charts[0]
    const base = `${instance.instance_id} ${product?.chart_name ?? 'chart'}`
    const id = await suggestId('chart_installation', base).then(
      (r) => r.id,
      () => '',
    )
    update({
      charts: [
        ...instance.chart_installations,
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
    const id = instance.chart_installations[idx].chart_installation_id
    update({
      charts: instance.chart_installations.filter((_, n) => n !== idx),
      installations: installations.map((i) =>
        i.owner_chart_installation_id === id ? { ...i, owner_chart_installation_id: null } : i,
      ),
    })
  }

  const chartOptions = charts.map((p) => ({ value: p.product_id, label: p.display_name }))
  const discoveringChart = instance.chart_installations.find((c) => c.chart_installation_id === discovering)

  return (
    <section aria-label="Chart installations" className="space-y-2">
      <div className="flex items-center gap-2">
        <h4 className="text-sm font-semibold">Helm charts</h4>
        <Button size="sm" variant="ghost" onClick={addChart} disabled={!profile}>
          <PlusIcon /> Add chart
        </Button>
      </div>
      {products.isSuccess && charts.length === 0 && instance.chart_installations.length === 0 && (
        <p className="text-xs text-text-muted">
          Add a product with package type “Helm chart” in the Catalog to track charts.
        </p>
      )}
      {instance.chart_installations.map((c, idx) => {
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
                    onChange({
                      ...draft,
                      instances: draft.instances.map((i) =>
                        i.instance_id === instance.instance_id
                          ? {
                              ...i,
                              chart_installations: i.chart_installations.map((x, n) =>
                                n === idx ? { ...x, chart_installation_id: v } : x,
                              ),
                            }
                          : i,
                      ),
                      component_profiles: draft.component_profiles.map((p) => ({
                        ...p,
                        installations: p.installations.map((i) =>
                          i.owner_chart_installation_id === old ? { ...i, owner_chart_installation_id: v } : i,
                        ),
                      })),
                    })
                  }}
                />
              )}
            </div>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={!c.product_id || !c.chart_version || !c.chart_installation_id}
                onClick={() => setDiscovering(c.chart_installation_id)}
              >
                <SearchIcon /> Discover components…
              </Button>
              <Button size="sm" variant="ghost" className="text-error" onClick={() => removeChart(idx)}>
                <Trash2Icon /> Remove chart
              </Button>
            </div>
            {owned.length === 0 ? (
              <p className="text-xs text-text-muted">
                No components yet. Use Discover components to find what this chart installs.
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
                          <td className="py-1 pr-2">{name(i.product_id)}</td>
                          {showIds && <td className="py-1 pr-2 font-mono text-xs">{i.installation_id}</td>}
                          <td className="py-1 pr-2">
                            {open ? (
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
                                <span
                                  className="rounded-sm border border-warning bg-warning-subtle px-1 text-xs text-warning"
                                  title="The chart version or repository changed since this version was discovered. Run Discover again or type the version."
                                >
                                  {label('EvidenceValidity', i.evidence_validity)}
                                </span>
                              )}
                            </span>
                          </td>
                          <td className="py-1 text-right whitespace-nowrap">
                            {!open && (
                              <IconAction
                                label={`Change version of ${name(i.product_id)}`}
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
                  Unlinked components stay as independent software of this instance.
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
          instanceId={instance.instance_id}
          chart={discoveringChart}
          independent={installations.filter((i) => i.owner_chart_installation_id === null)}
          onApplied={onAdopted}
        />
      )}
    </section>
  )
}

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
