import { PlusIcon } from 'lucide-react'
import { useState } from 'react'

import { useProducts } from '@/api/queries'
import type { SoftwareProduct, SoftwareProductDraft } from '@/api/types'
import { useSuggestedId } from '@/components/inventory/draft'
import { ManualLifecycleTable, SourceField } from '@/components/inventory/EvidenceFields'
import { SelectField, TextField } from '@/components/inventory/fields'
import { RecordPanel } from '@/components/inventory/RecordPanel'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { cn } from '@/lib/utils'

const BLANK: SoftwareProductDraft = {
  product_id: '',
  display_name: '',
  purpose: '',
  package_type: 'software',
  comparison_scope: 'same-line',
  lifecycle_source: null,
  release_source: null,
  extended_support_purchased: false,
  manual_lifecycle: [],
  chart_repo_url: null,
  chart_name: null,
  candidate_product_ids: [],
}

export function CatalogPage() {
  const products = useProducts()
  const [selected, setSelected] = useState<string | null>(null)
  const [nonce, setNonce] = useState(0)
  const product = products.data?.find((p) => p.product_id === selected) ?? null
  const pick = (id: string | null) => (setSelected(id), setNonce((n) => n + 1))

  return (
    <div className="grid max-w-6xl gap-4 md:grid-cols-[16rem_1fr]">
      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Catalog</h2>
          <Button size="sm" variant="outline" onClick={() => pick(null)}>
            <PlusIcon /> New product
          </Button>
        </div>
        <ul className="space-y-0.5 text-sm">
          {(products.data ?? []).map((p) => (
            <li key={p.product_id}>
              <button
                type="button"
                className={cn('w-full rounded px-2 py-1 text-left hover:bg-muted', p.product_id === selected && 'bg-muted font-medium')}
                onClick={() => pick(p.product_id)}
              >
                {p.display_name}
              </button>
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted-foreground">Catalog edits show everywhere the product is used.</p>
      </section>
      <ProductForm
        key={`${selected ?? 'new'}:${nonce}:${product?.meta.revision ?? 0}`}
        product={product}
        onSaved={pick}
        onRemoved={() => pick(null)}
        onReload={async () => (await products.refetch(), setNonce((n) => n + 1))}
      />
    </div>
  )
}

function ProductForm({
  product,
  onSaved,
  onRemoved,
  onReload,
}: {
  product: SoftwareProduct | null
  onSaved: (id: string) => void
  onRemoved: () => void
  onReload: () => void
}) {
  const [draft, setDraft] = useState<SoftwareProductDraft>(() => {
    if (!product) return BLANK
    const { meta: _m, ...rest } = product
    void _m
    return rest
  })
  const base = product?.meta.revision ?? 0
  const set = (patch: Partial<SoftwareProductDraft>) => setDraft((d) => ({ ...d, ...patch }))
  const suggest = useSuggestedId({
    enabled: base === 0,
    kind: 'software_product',
    name: draft.display_name,
    onSuggest: (product_id) => set({ product_id }),
  })
  const isChart = draft.package_type === 'helm-chart'
  return (
    <RecordPanel
      title={product ? `Edit ${product.display_name}` : 'New product'}
      targetType="software_product"
      targetId={draft.product_id}
      baseRevision={base}
      draft={draft}
      name={product?.display_name ?? ''}
      onSaved={onSaved}
      onRemoved={onRemoved}
      onReload={onReload}
    >
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <TextField label="Name" value={draft.display_name} onChange={(v) => set({ display_name: v })} />
        <TextField
          label="ID"
          value={draft.product_id}
          disabled={base > 0}
          hint={base > 0 ? 'Locked after the first save.' : 'Generated from the name.'}
          onChange={(v) => {
            suggest.markTouched()
            set({ product_id: v })
          }}
        />
        <SelectField
          label="Package type"
          value={draft.package_type}
          options={[
            { value: 'software', label: 'Software' },
            { value: 'helm-chart', label: 'Helm chart' },
          ]}
          onChange={(v) => set({ package_type: v as SoftwareProductDraft['package_type'] })}
        />
        <SelectField
          label="Comparison scope"
          value={draft.comparison_scope}
          options={[
            { value: 'same-line', label: 'Same release line' },
            { value: 'latest-stable', label: 'Latest stable' },
          ]}
          onChange={(v) => set({ comparison_scope: v as SoftwareProductDraft['comparison_scope'] })}
        />
        <TextField label="Purpose" value={draft.purpose} onChange={(v) => set({ purpose: v })} className="col-span-2 lg:col-span-4" />
        <SourceField label="Lifecycle source" kind="lifecycle" value={draft.lifecycle_source} onChange={(v) => set({ lifecycle_source: v })} className="col-span-2" />
        <SourceField label="Release source" kind="release" value={draft.release_source} onChange={(v) => set({ release_source: v })} className="col-span-2" />
        <label className="col-span-2 flex items-center gap-2 text-sm lg:col-span-4">
          <Checkbox
            checked={draft.extended_support_purchased}
            onCheckedChange={(c) => set({ extended_support_purchased: c === true })}
          />
          Extended support purchased
          <span className="text-xs text-muted-foreground">(uses endoflife.date extended dates)</span>
        </label>
        {isChart && (
          <>
            <TextField label="Chart repository URL" value={draft.chart_repo_url} onChange={(v) => set({ chart_repo_url: v || null })} className="col-span-2" />
            <TextField label="Chart name" value={draft.chart_name} onChange={(v) => set({ chart_name: v || null })} className="col-span-2" />
          </>
        )}
        <div className="col-span-2 lg:col-span-4">
          <ManualLifecycleTable value={draft.manual_lifecycle} onChange={(manual_lifecycle) => set({ manual_lifecycle })} />
        </div>
      </div>
    </RecordPanel>
  )
}
