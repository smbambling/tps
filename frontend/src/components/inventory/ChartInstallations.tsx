import { PlusIcon, SearchIcon, Trash2Icon } from 'lucide-react'
import { useState } from 'react'

import { useImageBuilds, useProducts } from '@/api/queries'
import type { ChartImageOverride, ChartInstallation, ComponentProfile, HelmAdoptResult, ServiceDraft } from '@/api/types'
import { NEW_OPTION } from '@/components/catalog/builds'
import { useNewBuild } from '@/components/catalog/useNewBuild'
import { useNewChartVersion } from '@/components/catalog/useNewChartVersion'
import { CellTip } from '@/components/page/CellTip'
import { SavedIds } from '@/components/page/SavedIds'
import { TOOLTIPS } from '@/components/report/tooltips'
import { Button } from '@/components/ui/button'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { buildFromValue, buildLabel, buildValue, findBuild, refOf } from '@/lib/buildRefs'

import { SelectField, TextField } from './fields'
import { HelmDiscoveryDialog, ProvenanceBadge } from './HelmDiscoveryDialog'
import type { ReviewMarks } from './marks'
import { SetSection } from './SetSection'
import { newChartInstallation } from './setRows'

/**
 * Helm charts of one software set (SPEC §3, D-42, D-76): every instance using the set runs
 * them. A chart names one of its catalog versions; the images that version deploys are
 * recorded once in the catalog and shown here read-only, each with a Build select for the
 * service's own build ("Default (tag)" first). Adding a chart creates and links nothing.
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
  /** Chart installation IDs and repository overrides (Advanced). */
  showIds?: boolean
  onChange: (d: ServiceDraft) => void
  onAdopted: (r: HelmAdoptResult) => void
}) {
  const products = useProducts()
  const catalogBuilds = useImageBuilds()
  const [discovering, setDiscovering] = useState<string | null>(null)
  const newBuild = useNewBuild()
  const newVersion = useNewChartVersion()
  const charts = (products.data ?? []).filter((p) => p.package_type === 'helm-chart')
  const product = (id: string) => products.data?.find((p) => p.product_id === id)
  const setCharts = profile.chart_installations
  const ipath = `component_profiles[${profile.profile_id}].chart_installations`

  const update = (next: ChartInstallation[]) =>
    onChange({
      ...draft,
      component_profiles: draft.component_profiles.map((p) =>
        p.profile_id === profile.profile_id ? { ...p, chart_installations: next } : p,
      ),
    })

  const setChart = (idx: number, patch: Partial<ChartInstallation>) =>
    update(setCharts.map((c, n) => (n === idx ? { ...c, ...patch } : c)))

  const setOwn = (idx: number, name: string, tag: string) => {
    const own: Record<string, ChartImageOverride> = { ...(setCharts[idx].image_builds ?? {}) }
    if (tag) own[name] = { tag, provenance: 'manual' }
    else delete own[name]
    marks.clear(`${ipath}[${setCharts[idx].chart_installation_id}].image_builds.${name}`)
    setChart(idx, { image_builds: own })
  }

  const addChart = async () => update([...setCharts, await newChartInstallation(draft, charts)])

  const chartOptions = charts.map((p) => ({ value: p.product_id, label: p.display_name }))
  const discoveringChart = setCharts.find((c) => c.chart_installation_id === discovering)

  return (
    <SetSection
      label="Chart installations"
      title="Helm charts"
      count={setCharts.length}
      hint="Each release deploys the images of the chart version you pick."
      tip={TOOLTIPS.serviceCharts}
      actions={
        <Button size="sm" variant="outline" onClick={() => void addChart()}>
          <PlusIcon /> Add chart
        </Button>
      }
    >
      {setCharts.length === 0 &&
        (products.isSuccess && charts.length === 0 ? (
          <p className="text-sm text-text-muted">
            No Helm charts yet. Add a product with package type “Helm chart” in the Catalog to track charts.
          </p>
        ) : (
          <p className="text-sm text-text-muted">No Helm charts yet.</p>
        ))}
      {setCharts.map((c, idx) => {
        const chartProduct = product(c.product_id)
        const versions = chartProduct?.chart_versions ?? []
        const picked = versions.find((v) => v.version === c.chart_version.trim())
        const versionId = `chart-version-${profile.profile_id}-${idx}`
        const versionPath = `${ipath}[${c.chart_installation_id}].chart_version`
        const known = versions.some((v) => v.version === c.chart_version)
        const options = chartOptions.some((o) => o.value === c.product_id)
          ? chartOptions
          : [{ value: c.product_id, label: c.product_id || 'Choose a chart' }, ...chartOptions]
        return (
          <div
            key={idx}
            className="space-y-2 rounded-lg border p-3"
            aria-label={`Chart ${c.release_name || c.chart_installation_id}`}
          >
            <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
              <SelectField
                label="Chart"
                value={c.product_id}
                options={options}
                onChange={(v) => setChart(idx, { product_id: v, image_builds: {} })}
              />
              <div className="flex flex-col gap-1">
                <label htmlFor={versionId} className="text-xs font-medium">
                  Chart version
                </label>
                {/* D-76 (M62): the catalog's versions, then New chart version… */}
                <NativeSelect
                  id={versionId}
                  size="sm"
                  className={marks.has(versionPath) ? 'w-full font-mono ring-2 ring-warning' : 'w-full font-mono'}
                  value={c.chart_version}
                  disabled={!chartProduct}
                  onChange={(e) => {
                    marks.clear(versionPath)
                    if (e.target.value === NEW_OPTION)
                      newVersion.open(c.product_id, (v) => setChart(idx, { chart_version: v }))
                    else setChart(idx, { chart_version: e.target.value })
                  }}
                >
                  {!c.chart_version && (
                    <NativeSelectOption value="" disabled>
                      Pick a version
                    </NativeSelectOption>
                  )}
                  {c.chart_version && !known && (
                    <NativeSelectOption value={c.chart_version}>
                      {c.chart_version}
                      {chartProduct ? ' (not in the catalog)' : ''}
                    </NativeSelectOption>
                  )}
                  {versions.map((v) => (
                    <NativeSelectOption key={v.version} value={v.version}>
                      {v.version}
                    </NativeSelectOption>
                  ))}
                  <NativeSelectOption value={NEW_OPTION}>New chart version…</NativeSelectOption>
                </NativeSelect>
              </div>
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
              {showIds &&
                (savedChartIds.has(c.chart_installation_id) ? (
                  <SavedIds items={[{ id: c.chart_installation_id }]} className="self-end pb-2" />
                ) : (
                  <TextField
                    label="Chart installation ID"
                    value={c.chart_installation_id}
                    hint="Locked after the first save."
                    onChange={(v) => setChart(idx, { chart_installation_id: v })}
                  />
                ))}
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
                variant="ghost"
                className="text-error"
                onClick={() => update(setCharts.filter((_, n) => n !== idx))}
              >
                <Trash2Icon /> Remove chart
              </Button>
            </div>
            {!picked ? (
              <p className="text-xs text-text-muted">
                {c.chart_version.trim()
                  ? `${chartProduct?.display_name ?? 'This chart'} ${c.chart_version.trim()} is not a version in the catalog yet. Pick one, or add it with New chart version… or Discover components.`
                  : 'Pick a version: its images come from the catalog.'}
              </p>
            ) : picked.images.length === 0 ? (
              <p className="text-xs text-text-muted">
                The catalog records no images for {picked.version}. Use Discover components to add them.
              </p>
            ) : (
              <table className="w-full table-fixed text-sm" aria-label="Chart images">
                <thead className="text-left text-xs text-text-muted">
                  <tr>
                    <th className="w-[22%] py-1 font-medium">Name</th>
                    <th className="w-[28%] py-1 font-medium">Image</th>
                    <th className="w-[30%] py-1 font-medium">
                      <CellTip inline text={BUILD_HELP}>
                        Build
                      </CellTip>
                    </th>
                    <th className="py-1 font-medium">From</th>
                  </tr>
                </thead>
                <tbody>
                  {picked.images.map((image) => {
                    const own = c.image_builds?.[image.name]
                    const imageProduct = product(image.build.product_id)
                    // D-86: an override is a tag, or `tag@digest` for one copy of a repeated tag.
                    const mine = (catalogBuilds.data ?? []).filter((b) => b.product_id === image.build.product_id)
                    const fallback = findBuild(mine, image.build)
                    const ownBuild = own ? findBuild(mine, buildFromValue(image.build.product_id, own.tag)) : undefined
                    const path = `${ipath}[${c.chart_installation_id}].image_builds.${image.name}`
                    return (
                      <tr key={image.name} className="border-t">
                        <td className="truncate py-1 pr-2 font-mono text-xs">
                          <CellTip text={image.subchart ? `${image.name}, from subchart ${image.subchart}` : image.name}>
                            {image.name}
                            {image.subchart && <span className="text-text-muted"> from subchart {image.subchart}</span>}
                          </CellTip>
                        </td>
                        <td className="truncate py-1 pr-2 text-xs">
                          <CellTip text={imageProduct?.image_repository ?? image.build.product_id}>
                            {imageProduct?.display_name ?? image.build.product_id}
                          </CellTip>
                        </td>
                        <td className="py-1 pr-2">
                          <NativeSelect
                            size="sm"
                            aria-label={`Build of ${image.name}`}
                            className={marks.has(path) ? 'w-full font-mono text-xs ring-2 ring-warning' : 'w-full font-mono text-xs'}
                            value={own ? (ownBuild ? buildValue(refOf(ownBuild)) : own.tag) : ''}
                            onChange={(e) =>
                              e.target.value === NEW_OPTION
                                ? newBuild.open(image.build.product_id, (b) => setOwn(idx, image.name, buildValue(b)))
                                : setOwn(idx, image.name, e.target.value)
                            }
                          >
                            <NativeSelectOption value="">
                              Default ({fallback ? buildLabel(fallback) : image.build.tag})
                            </NativeSelectOption>
                            {own && !ownBuild && (
                              <NativeSelectOption value={own.tag}>{own.tag} (not in the catalog)</NativeSelectOption>
                            )}
                            {mine
                              .filter((b) => b !== fallback)
                              .map((b) => (
                                <NativeSelectOption key={buildValue(refOf(b))} value={buildValue(refOf(b))}>
                                  {buildLabel(b)}
                                </NativeSelectOption>
                              ))}
                            {imageProduct && <NativeSelectOption value={NEW_OPTION}>New build…</NativeSelectOption>}
                          </NativeSelect>
                        </td>
                        <td className="py-1">
                          <ProvenanceBadge provenance={own?.provenance ?? 'chart-default'} />
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            )}
          </div>
        )
      })}
      {newBuild.dialog}
      {newVersion.dialog}
      {discoveringChart && (
        <HelmDiscoveryDialog
          open
          onOpenChange={(o) => !o && setDiscovering(null)}
          draft={draft}
          profileId={profile.profile_id}
          chart={discoveringChart}
          onApplied={onAdopted}
        />
      )}
    </SetSection>
  )
}

const BUILD_HELP =
  "The catalog's chart version deploys the default build. Pick another only when your values override the image's tag."
