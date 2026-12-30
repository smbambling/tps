import { PlusIcon, Trash2Icon } from 'lucide-react'
import type { ReactNode } from 'react'

import { useLabels, useProducts } from '@/api/queries'
import type { RuntimeDependency, SoftwareInstallation } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { ColumnHeader } from '@/components/report/badges'
import type { Tip } from '@/components/report/tooltips'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'

import { AssessmentFields } from './fields'
import { ProvenanceBadge } from './HelmDiscoveryDialog'
import { freeId, isDefaultId, newInstallation } from './installation'
import { ProductOptions } from './ProductOptions'

/**
 * Installations of one owner (platform or component profile). Installation IDs default
 * to the product ID (`-2`, `-3` when the product is listed twice) and follow the product
 * while they are still that default; the preview reports any duplicates left. K3s/RKE2 completeness is flagged by
 * the preview's advisory warning, not computed here.
 */
export function InstallationsEditor({
  value,
  onChange,
  pathPrefix,
  showOsLayer,
  addLabel = 'Add software',
  emptyText = 'No software recorded yet.',
  showIds = false,
  takenIds = [],
  osLayerLabel = 'OS layer',
  osLayerTip,
  showAdd = true,
}: {
  value: SoftwareInstallation[]
  onChange: (v: SoftwareInstallation[]) => void
  pathPrefix: string
  showOsLayer?: boolean
  addLabel?: string
  emptyText?: ReactNode
  /** Installation and dependency IDs (Advanced, D-29). */
  showIds?: boolean
  /** IDs used by the owner's other rows (a set's chart rows). */
  takenIds?: string[]
  /** The `is_os_layer` column's name ("Distro" inside a base image, D-65). */
  osLayerLabel?: string
  /** A tooltip on that column's header (the Distro column, D-65). */
  osLayerTip?: Tip
  /** False when the owner puts Add in its own heading (a set's Installed directly, D-77). */
  showAdd?: boolean
}) {
  const products = useProducts()
  const { options } = useLabels()
  // D-44: Helm charts are added under Helm charts, never as software or a runtime dependency;
  // D-73: a container image is the build a set runs, picked in its own section. A stored one
  // still shows its product (the preview blocks it), so the row keeps its value.
  const allOptions = (products.data ?? []).map((p) => ({
    value: p.product_id,
    label: p.display_name,
    chart: p.package_type === 'helm-chart' || p.package_type === 'image',
    os: p.operating_system,
  }))
  const productOptions = allOptions.filter((o) => !o.chart)
  const optionsFor = (current: string) => {
    const stored = allOptions.find((o) => o.value === current && o.chart)
    return stored ? [stored, ...productOptions] : productOptions
  }
  const productName = (id: string) => products.data?.find((p) => p.product_id === id)?.display_name ?? id
  const phaseOptions = [{ value: '', label: 'From evidence' }, ...options('LifecycleStatus')]

  const set = (idx: number, patch: Partial<SoftwareInstallation>) =>
    onChange(value.map((inst, i) => (i === idx ? { ...inst, ...patch } : inst)))
  const setDep = (idx: number, d: number, patch: Partial<RuntimeDependency>) =>
    set(idx, {
      runtime_dependencies: value[idx].runtime_dependencies.map((dep, j) => (j === d ? { ...dep, ...patch } : dep)),
    })

  return (
    <div className="space-y-2">
      {value.length === 0 && <p className="text-sm text-text-muted">{emptyText}</p>}
      {products.isSuccess && productOptions.length === 0 && (
        <p role="status" className="text-sm text-warning">
          The catalog is empty. Add the product (e.g. OpenShift) in the{' '}
          <a href="/catalog" target="_blank" rel="noreferrer" className="underline">
            Catalog
          </a>{' '}
          (opens a new tab so this draft is kept), then come back here.
        </p>
      )}
      {value.length > 0 && (
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-text-muted">
            <tr>
              <th className="py-1 font-medium">Product</th>
              {showIds && <th className="py-1 font-medium">Installation ID</th>}
              <th className="py-1 font-medium">Version</th>
              <th className="py-1 font-medium">
                <CellTip inline text="Support status if not tracked: used only when no lifecycle source tracks this product">
                  Support status if not tracked
                </CellTip>
              </th>
              {showOsLayer && (
                <th className="py-1 font-medium">
                  {osLayerTip ? <ColumnHeader tip={osLayerTip}>{osLayerLabel}</ColumnHeader> : osLayerLabel}
                </th>
              )}
              <th />
            </tr>
          </thead>
          <tbody>
            {value.map((inst, idx) => (
              <InstallationRow key={idx}>
                <tr className="border-t align-top">
                  <td className="py-1 pr-2">
                    <NativeSelect
                      size="sm"
                      aria-label="Product"
                      value={inst.product_id}
                      onChange={(e) => {
                        const product_id = e.target.value
                        const others = [...takenIds, ...value.filter((_, i) => i !== idx).map((v) => v.installation_id)]
                        const manual = inst.provenance === 'image-tag' ? { provenance: 'manual' } : {}
                        set(
                          idx,
                          isDefaultId(inst.installation_id, inst.product_id)
                            ? { product_id, installation_id: freeId(product_id, others), ...manual }
                            : { product_id, ...manual },
                        )
                      }}
                    >
                      {!inst.product_id && (
                        <NativeSelectOption value="" disabled>
                          Choose a product
                        </NativeSelectOption>
                      )}
                      <ProductOptions options={optionsFor(inst.product_id)} osFirst={showOsLayer} />
                    </NativeSelect>
                  </td>
                  {showIds && (
                    <td className="py-1 pr-2">
                      <Input
                        aria-label="Installation ID"
                        className="h-7 font-mono text-xs"
                        value={inst.installation_id}
                        onChange={(e) => set(idx, { installation_id: e.target.value })}
                      />
                    </td>
                  )}
                  <td className="py-1 pr-2">
                    <span className="flex items-center gap-1">
                      <Input
                        aria-label="Version"
                        className="h-7 min-w-0 font-mono text-xs tabular-nums"
                        value={inst.recorded_version ?? ''}
                        onChange={(e) =>
                          // D-70: a version typed over one read from an image tag is entered by hand.
                          set(idx, {
                            recorded_version: e.target.value || null,
                            ...(inst.provenance === 'image-tag' ? { provenance: 'manual' } : {}),
                          })
                        }
                      />
                      {inst.provenance === 'image-tag' && <ProvenanceBadge provenance="image-tag" />}
                    </span>
                  </td>
                  <td className="py-1 pr-2">
                    <NativeSelect
                      size="sm"
                      aria-label="Support status if not tracked"
                      value={inst.recorded_lifecycle_phase ?? ''}
                      onChange={(e) =>
                        set(idx, {
                          recorded_lifecycle_phase: (e.target.value ||
                            null) as SoftwareInstallation['recorded_lifecycle_phase'],
                        })
                      }
                    >
                      {phaseOptions.map((o) => (
                        <NativeSelectOption key={o.value} value={o.value}>
                          {o.label}
                        </NativeSelectOption>
                      ))}
                    </NativeSelect>
                  </td>
                  {showOsLayer && (
                    <td className="py-1 pr-2">
                      <Checkbox
                        aria-label={osLayerLabel}
                        checked={inst.is_os_layer}
                        onCheckedChange={(c) => set(idx, { is_os_layer: c === true })}
                      />
                    </td>
                  )}
                  <td className="py-1 text-right">
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      aria-label={inst.product_id ? `Remove ${productName(inst.product_id)} (${inst.installation_id})` : 'Remove this row'}
                      onClick={() => onChange(value.filter((_, i) => i !== idx))}
                    >
                      <Trash2Icon />
                    </Button>
                  </td>
                </tr>
                <tr>
                  <td colSpan={4 + (showOsLayer ? 1 : 0) + (showIds ? 1 : 0)} className="pb-2">
                    <details className="text-xs">
                      <summary className="cursor-pointer text-text-muted">
                        Runtime dependencies ({inst.runtime_dependencies.length}) and assessment
                      </summary>
                      <div className="mt-2 space-y-2 pl-4">
                        {inst.runtime_dependencies.map((dep, d) => (
                          <div key={d} className="flex items-center gap-2">
                            <NativeSelect
                              size="sm"
                              aria-label="Runtime product"
                              value={dep.product_id}
                              onChange={(e) => {
                                const product_id = e.target.value
                                const others = inst.runtime_dependencies
                                  .filter((_, j) => j !== d)
                                  .map((o) => o.dependency_id)
                                setDep(
                                  idx,
                                  d,
                                  isDefaultId(dep.dependency_id, dep.product_id)
                                    ? { product_id, dependency_id: freeId(product_id, others) }
                                    : { product_id },
                                )
                              }}
                            >
                              {optionsFor(dep.product_id).map((o) => (
                                <NativeSelectOption key={o.value} value={o.value}>
                                  {o.label}
                                </NativeSelectOption>
                              ))}
                            </NativeSelect>
                            {showIds && (
                              <Input
                                aria-label="Runtime dependency ID"
                                className="h-7 w-40 font-mono text-xs"
                                value={dep.dependency_id}
                                onChange={(e) => setDep(idx, d, { dependency_id: e.target.value })}
                              />
                            )}
                            <Input
                              aria-label="Runtime version"
                              className="h-7 w-32 font-mono text-xs tabular-nums"
                              value={dep.recorded_version ?? ''}
                              onChange={(e) => setDep(idx, d, { recorded_version: e.target.value || null })}
                            />
                            <Button
                              size="icon-sm"
                              variant="ghost"
                              aria-label={`Remove ${dep.dependency_id}`}
                              onClick={() =>
                                set(idx, {
                                  runtime_dependencies: inst.runtime_dependencies.filter((_, j) => j !== d),
                                })
                              }
                            >
                              <Trash2Icon />
                            </Button>
                          </div>
                        ))}
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={productOptions.length === 0}
                          onClick={() => {
                            const pid = productOptions[0].value
                            set(idx, {
                              runtime_dependencies: [
                                ...inst.runtime_dependencies,
                                {
                                  dependency_id: freeId(
                                    pid,
                                    inst.runtime_dependencies.map((o) => o.dependency_id),
                                  ),
                                  product_id: pid,
                                  recorded_version: null,
                                  provenance: 'manual',
                                  recorded_lifecycle_phase: null,
                                },
                              ],
                            })
                          }}
                        >
                          <PlusIcon /> Runtime dependency
                        </Button>
                        <AssessmentFields
                          value={inst.assessment}
                          onChange={(a) => set(idx, { assessment: a })}
                          pathPrefix={`${pathPrefix}[${inst.installation_id}].assessment`}
                        />
                      </div>
                    </details>
                  </td>
                </tr>
              </InstallationRow>
            ))}
          </tbody>
        </table>
      )}
      {showAdd && (
        <Button
          size="sm"
          variant="outline"
          disabled={productOptions.length === 0}
          onClick={() =>
            onChange([...value, newInstallation('', [...takenIds, ...value.map((v) => v.installation_id)])])
          }
        >
          <PlusIcon /> {addLabel}
        </Button>
      )}
    </div>
  )
}

function InstallationRow({ children }: { children: React.ReactNode }) {
  return <>{children}</>
}
