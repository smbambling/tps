import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { useEndoflifeSearch, useProducts } from '@/api/queries'
import type { SoftwareProduct, SoftwareProductDraft } from '@/api/types'
import { useCatalogOrder } from '@/components/catalog/catalogRows'
import { findDuplicates, REVIEW_STEP, useSessionDraft } from '@/components/create/stepState'
import { DuplicateNote, ReviewStep, StepBar, StepFooter } from '@/components/create/steps'
import { useSuggestedId } from '@/components/inventory/draft'
import { EditorShell } from '@/components/inventory/EditorShell'
import { RemoveDialog, SaveBar } from '@/components/inventory/editFlow'
import { stripMeta, useEditorNav } from '@/components/inventory/editorState'
import { ManualLifecycleTable, SourcePicker } from '@/components/inventory/EvidenceFields'
import { SelectField, TextField } from '@/components/inventory/fields'
import { RecordPager } from '@/components/inventory/RecordPager'
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { Advanced } from '@/components/page/Advanced'
import { LinkButton } from '@/components/page/LinkButton'
import { SkeletonBlock } from '@/components/page/States'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { preservedSearch } from '@/hooks/usePreservedViewState'
import { useEditorTab } from '@/hooks/useEditorTab'
import { useUnsavedGuard } from '@/hooks/useUnsavedGuard'
import { catalogEditHref, productHref } from '@/lib/routes'
import { splitSource } from '@/lib/sources'
import { cn } from '@/lib/utils'
import { NotFoundPage } from '@/pages/ResultPage'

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

const TABS = [
  { value: 'details', label: 'Details' },
  { value: 'sources', label: 'Sources' },
] as const
// Creating (D-30): What is it, Where facts come from, Review and save.
const STEPS = [
  { value: 'details', label: 'What is it' },
  { value: 'sources', label: 'Where facts come from' },
  { ...REVIEW_STEP, label: 'Review and save' },
]

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

export function CatalogEditorPage() {
  const { key } = useEditorNav()
  return <CatalogEditor key={key} />
}

function CatalogEditor() {
  const { id = 'new' } = useParams()
  const products = useProducts()
  const isNew = id === 'new'
  if (!isNew && !products.data) {
    return products.error ? (
      <p role="alert" className="text-sm text-error">
        {products.error.message}
      </p>
    ) : (
      <SkeletonBlock lines={6} className="max-w-3xl" />
    )
  }
  const product = isNew ? null : (products.data?.find((p) => p.product_id === id) ?? null)
  if (!isNew && !product) return <NotFoundPage />
  return <ProductForm product={product} reload={() => products.refetch()} />
}

function ProductForm({ product, reload }: { product: SoftwareProduct | null; reload: () => Promise<unknown> }) {
  const nav = useEditorNav()
  const navigate = useNavigate()
  const products = useProducts()
  const order = useCatalogOrder()
  const creating = product === null
  const initial = product ? (stripMeta(product) as SoftwareProductDraft) : BLANK
  const base = product?.meta.revision ?? 0
  const [tab, setTab] = useEditorTab(creating ? STEPS : TABS)
  const [draft, setDraft, clearDraft] = useSessionDraft(creating ? 'product' : null, initial)
  const [removing, setRemoving] = useState(false)
  const dirty = !same(draft, initial)
  const guard = useUnsavedGuard(dirty && !creating)
  const set = (patch: Partial<SoftwareProductDraft>) => setDraft((d) => ({ ...d, ...patch }))
  const suggest = useSuggestedId({
    enabled: creating,
    kind: 'software_product',
    name: draft.display_name,
    onSuggest: (product_id) => set({ product_id }),
  })
  const flow = useEditFlow({
    targetType: 'software_product',
    targetId: draft.product_id,
    baseRevision: base,
    payload: draft,
    savedToast: creating
      ? {
          title: 'Product added',
          action: { label: 'Add to a service', onClick: () => navigate('/inventory') },
        }
      : undefined,
    onSaved: (r) => {
      guard.allowNext()
      clearDraft()
      nav.open(catalogEditHref(r.target_id, tab === 'sources' ? 'sources' : undefined), {}, true)
    },
  })

  const isChart = draft.package_type === 'helm-chart'
  const manual = splitSource(draft.lifecycle_source)[0] === 'manual'
  const software = (products.data ?? []).filter((p) => p.package_type === 'software')
  // Opened once, from the saved record, so editing overrides never collapses it.
  const [hasOverrides] = useState(
    () => splitSource(initial.lifecycle_source)[0] !== 'manual' && initial.manual_lifecycle.length > 0,
  )
  const duplicates = creating
    ? findDuplicates(products.data, draft.display_name, draft.product_id, (p) => ({
        id: p.product_id,
        name: p.display_name,
      }))
    : []
  const missing = [!draft.display_name.trim() && 'Name', !draft.product_id.trim() && 'ID'].filter(
    (x): x is string => !!x,
  )
  const tabs = [
    {
      ...TABS[0],
      changed: !same(
        [draft.package_type, draft.display_name, draft.purpose, draft.product_id, draft.chart_repo_url, draft.chart_name],
        [initial.package_type, initial.display_name, initial.purpose, initial.product_id, initial.chart_repo_url, initial.chart_name],
      ),
    },
    { ...TABS[1], changed: dirty },
  ]
  const back = { to: `/catalog${preservedSearch('catalog')}`, label: 'Catalog' }

  return (
    <EditorShell
      title={product ? product.display_name : 'New product'}
      back={back}
      tabs={tabs}
      tab={tab}
      onTab={setTab}
      stepBar={creating ? <StepBar steps={STEPS} step={tab} onStep={setTab} /> : undefined}
      actions={
        product ? (
          <>
            <RecordPager ids={order} current={product.product_id} href={(id) => catalogEditHref(id)} />
            <LinkButton to={productHref(product.product_id)} size="sm" variant="outline">
              View in report
            </LinkButton>
          </>
        ) : undefined
      }
      saveBar={
        creating ? (
          <StepFooter
            steps={STEPS}
            step={tab}
            onStep={setTab}
            flow={flow}
            dirty={dirty}
            missingHere={tab === 'details' ? missing : []}
            missingAll={missing}
            onDiscard={() => {
              setDraft(BLANK)
              clearDraft()
              flow.reset()
              setTab(STEPS[0].value)
            }}
            onReload={() => nav.open('/catalog/new', {}, true)}
          />
        ) : (
          <SaveBar
            flow={flow}
            dirty={dirty}
            onDiscard={() => {
              setDraft(initial)
              flow.reset()
            }}
            canRemove={base > 0}
            onRemove={() => setRemoving(true)}
            onReload={async () => {
              await reload()
              guard.allowNext()
              nav.open(catalogEditHref(initial.product_id), {}, true)
            }}
          />
        )
      }
    >
      {tab === 'review' && <ReviewStep flow={flow} />}

      {tab === 'details' && (
        <div className="max-w-3xl space-y-5">
          <DuplicateNote
            where="catalog"
            matches={duplicates.map((p) => ({ id: p.product_id, name: p.display_name, href: catalogEditHref(p.product_id) }))}
          />
          <fieldset className="space-y-1" aria-label="Type">
            <legend className="text-sm font-medium">What is it?</legend>
            <div className="inline-flex gap-0.5 rounded-lg bg-border p-0.5" role="radiogroup">
              {(['software', 'helm-chart'] as const).map((t) => (
                <label
                  key={t}
                  className={cn(
                    'cursor-pointer rounded-md px-3 py-1 text-sm transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-primary',
                    draft.package_type === t ? 'bg-surface font-medium text-text shadow-raised' : 'text-text-muted',
                  )}
                >
                  <input
                    type="radio"
                    name="package-type"
                    className="sr-only"
                    checked={draft.package_type === t}
                    onChange={() =>
                      set({
                        package_type: t,
                        release_source: t === 'helm-chart' && !draft.release_source ? 'helm' : draft.release_source,
                      })
                    }
                  />
                  {t === 'software' ? 'Software' : 'Helm chart'}
                </label>
              ))}
            </div>
          </fieldset>

          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label="Name" value={draft.display_name} onChange={(v) => set({ display_name: v })} />
            <TextField
              label="Purpose"
              value={draft.purpose}
              placeholder="e.g. Primary database"
              onChange={(v) => set({ purpose: v })}
            />
            {isChart && (
              <>
                <TextField
                  label="Chart repository URL"
                  value={draft.chart_repo_url}
                  placeholder="https://charts.example.com"
                  onChange={(v) => set({ chart_repo_url: v || null })}
                />
                <TextField label="Chart name" value={draft.chart_name} onChange={(v) => set({ chart_name: v || null })} />
              </>
            )}
          </div>
          {creating && !isChart && <EndoflifeMatch draft={draft} set={set} />}

          <Advanced>
            <TextField
              label="ID"
              value={draft.product_id}
              disabled={base > 0}
              hint={base > 0 ? 'Locked after the first save.' : 'Generated from the name.'}
              onChange={(v) => {
                suggest.markTouched()
                set({ product_id: v })
              }}
              className="max-w-sm"
            />
          </Advanced>
        </div>
      )}

      {tab === 'sources' && (
        <div className="max-w-3xl space-y-5">
          <p className="text-sm text-text-muted">
            TPS fetches these when you refresh evidence. Prefer endoflife.date when it lists the product.
          </p>
          <SourcePicker
            title="Support dates"
            kind="lifecycle"
            draft={draft}
            value={draft.lifecycle_source}
            onChange={(v) => set({ lifecycle_source: v })}
          />
          {manual && (
            <ManualLifecycleTable value={draft.manual_lifecycle} onChange={(manual_lifecycle) => set({ manual_lifecycle })} />
          )}
          <SourcePicker
            title="New versions"
            kind="release"
            draft={draft}
            value={draft.release_source}
            onChange={(v) => set({ release_source: v })}
          />

          <Advanced defaultOpen={hasOverrides}>
            <SelectField
              label="Update check"
              value={draft.comparison_scope}
              options={[
                { value: 'same-line', label: 'Same release line (15.2 → 15.20)' },
                { value: 'latest-stable', label: 'Newest stable (15.2 → 17.1)' },
              ]}
              hint="Which newer release counts as an available update."
              onChange={(v) => set({ comparison_scope: v as SoftwareProductDraft['comparison_scope'] })}
            />
            <label className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={draft.extended_support_purchased}
                onCheckedChange={(c) => set({ extended_support_purchased: c === true })}
              />
              Extended support purchased
              <span className="text-xs text-text-muted">(counts endoflife.date extended support dates)</span>
            </label>
            {isChart && (
              <Field label="Products this chart usually installs" hint="Preferred matches when discovering chart components.">
                <div className="flex flex-wrap gap-x-4 gap-y-1">
                  {software.map((p) => (
                    <label key={p.product_id} className="inline-flex items-center gap-1.5 text-sm">
                      <Checkbox
                        checked={draft.candidate_product_ids.includes(p.product_id)}
                        onCheckedChange={(c) =>
                          set({
                            candidate_product_ids: c
                              ? [...draft.candidate_product_ids, p.product_id]
                              : draft.candidate_product_ids.filter((x) => x !== p.product_id),
                          })
                        }
                      />
                      {p.display_name}
                    </label>
                  ))}
                </div>
              </Field>
            )}
            {!manual && (
              <div className="space-y-1">
                <ManualLifecycleTable
                  legend="Override dates for a version line"
                  value={draft.manual_lifecycle}
                  onChange={(manual_lifecycle) => set({ manual_lifecycle })}
                />
                <p className="text-xs text-text-muted">Overrides win over the fetched dates for that version line only.</p>
              </div>
            )}
          </Advanced>
        </div>
      )}

      {guard.dialog}
      {product && (
        <RemoveDialog
          open={removing}
          onOpenChange={setRemoving}
          targetType="software_product"
          targetId={product.product_id}
          baseRevision={base}
          name={product.display_name}
          onRemoved={() => {
            guard.allowNext()
            navigate(back.to)
          }}
        />
      )}
    </EditorShell>
  )
}

/** Step 1 looks up endoflife.date early: a listed product can be used as both sources. */
function EndoflifeMatch({
  draft,
  set,
}: {
  draft: SoftwareProductDraft
  set: (patch: Partial<SoftwareProductDraft>) => void
}) {
  const [debounced, setDebounced] = useState(draft.display_name)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(draft.display_name), 400)
    return () => clearTimeout(t)
  }, [draft.display_name])
  const search = useEndoflifeSearch(debounced)
  const match = search.data?.[0]
  if (!match) return null
  const ref = `endoflife:${match.name}`
  const used = draft.lifecycle_source === ref
  return (
    <div role="status" className="flex flex-wrap items-center gap-3 rounded-lg border bg-surface-muted px-3 py-2 text-sm">
      <span>
        endoflife.date lists <span className="font-medium">{match.label}</span>{' '}
        <span className="font-mono text-xs text-text-muted">{match.name}</span>
      </span>
      {used ? (
        <span className="text-xs text-success">Used for support dates and new versions</span>
      ) : (
        <Button
          size="sm"
          variant="outline"
          onClick={() => set({ lifecycle_source: ref, release_source: draft.release_source ?? ref })}
        >
          Use as source
        </Button>
      )}
    </div>
  )
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1">
      <p className="text-xs font-medium">{label}</p>
      {children}
      {hint && <p className="text-xs text-text-muted">{hint}</p>}
    </div>
  )
}
