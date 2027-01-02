import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'

import { useEndoflifeSearch, useEvidenceProviders, useProducts } from '@/api/queries'
import type { ImageSource, PackageType, ProviderOption, SoftwareProduct, SoftwareProductDraft, SourceCandidate } from '@/api/types'
import { imageShortName } from '@/components/catalog/builds'
import { BuildsEditor } from '@/components/catalog/BuildsEditor'
import { ChartVersionsEditor } from '@/components/catalog/ChartVersionsEditor'
import { useCatalogOrder } from '@/components/catalog/catalogRows'
import { findDuplicates, REVIEW_STEP, useSessionDraft } from '@/components/create/stepState'
import { DuplicateNote, ReviewStep, StepBar, StepFooter } from '@/components/create/steps'
import { useSuggestedId } from '@/components/inventory/draft'
import { EditorShell } from '@/components/inventory/EditorShell'
import { RemoveDialog, SaveBar } from '@/components/inventory/editFlow'
import { stripMeta, useEditorNav } from '@/components/inventory/editorState'
import { ManualLifecycleTable, SourcePicker } from '@/components/inventory/EvidenceFields'
import { FindSources } from '@/components/inventory/FindSources'
import { NvdCpeField } from '@/components/inventory/NvdCpeField'
import { TextField } from '@/components/inventory/fields'
import { RecordPager } from '@/components/inventory/RecordPager'
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { Advanced } from '@/components/page/Advanced'
import { SavedIds } from '@/components/page/SavedIds'
import { LinkButton } from '@/components/page/LinkButton'
import { SkeletonBlock } from '@/components/page/States'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { preservedSearch } from '@/hooks/usePreservedViewState'
import { useEditorTab } from '@/hooks/useEditorTab'
import { useUnsavedGuard } from '@/hooks/useUnsavedGuard'
import { catalogEditHref, productHref } from '@/lib/routes'
import { applyCandidate, splitSource } from '@/lib/sources'
import { cn } from '@/lib/utils'
import { NotFoundPage } from '@/pages/ResultPage'
import { PACKAGE_TYPES } from '@/lib/kinds'

const BLANK: SoftwareProductDraft = {
  product_id: '',
  display_name: '',
  purpose: '',
  package_type: 'software',
  lifecycle_source: null,
  release_source: null,
  extended_support_purchased: false,
  old_lines_maintained: false,
  newest_line_only: false,
  newest_line_policy_url: null,
  orchestration: false,
  operating_system: false,
  manual_lifecycle: [],
  chart_repo_url: null,
  chart_name: null,
  image_repository: null,
  nvd_cpe: null,
  image_source: 'external',
  builds: [],
  chart_versions: [],
  candidate_product_ids: [],
}

const TYPE_LABELS: Record<PackageType, string> = {
  software: 'Software',
  'helm-chart': 'Helm chart',
  image: 'Container image',
}

const TABS = [
  { value: 'details', label: 'Details' },
  { value: 'sources', label: 'Sources' },
] as const
// D-73: a container image has no sources of its own; its second tab holds its builds.
const IMAGE_TABS = [
  { value: 'details', label: 'Details' },
  { value: 'builds', label: 'Builds' },
] as const
// Creating (D-30): What is it, Where facts come from, Review and save.
const STEPS = [
  { value: 'details', label: 'What is it' },
  { value: 'sources', label: 'Where facts come from' },
  { ...REVIEW_STEP, label: 'Review and save' },
]
// D-76 (M62): a Helm chart's versions sit beside its sources.
const CHART_TABS = [
  { value: 'details', label: 'Details' },
  { value: 'sources', label: 'Sources' },
  { value: 'versions', label: 'Versions' },
] as const
const CHART_STEPS = [
  { value: 'details', label: 'What is it' },
  { value: 'sources', label: 'Where facts come from' },
  { value: 'versions', label: 'Versions' },
  { ...REVIEW_STEP, label: 'Review and save' },
]
const IMAGE_STEPS = [
  { value: 'details', label: 'What is it' },
  { value: 'builds', label: 'Builds' },
  { ...REVIEW_STEP, label: 'Review and save' },
]
const SOURCE_LABELS: Record<ImageSource, { label: string; hint: string }> = {
  external: { label: 'External', hint: 'Pulled from Docker Hub, Quay or another registry. TPS checks there for newer tags.' },
  custom: { label: 'Custom', hint: 'Built by your team. Your team records each build; TPS never asks a registry.' },
}
// D-76: a chart's origin changes what is recorded and read.
const CHART_SOURCE_HINTS: Record<ImageSource, string> = {
  external:
    'Published on Artifact Hub or a chart repository. TPS checks there for newer versions and suggests each version’s images.',
  custom: 'Built by your team. Your team records each version and its images; its newest version here is the newest.',
}

/**
 * D-44: "Supported: newest release line only", lifecycle evidence entered by hand with a link
 * to the project's policy. Shown only with a release source and no support-dates source (D-35).
 */
function NewestLinePolicy({
  draft,
  set,
  isChart,
}: {
  draft: SoftwareProductDraft
  set: (patch: Partial<SoftwareProductDraft>) => void
  isChart: boolean
}) {
  return (
    <div role="group" aria-label="Support policy" className="space-y-3 rounded-lg border bg-surface p-4">
      <label className="flex items-start gap-2 text-sm">
        <Checkbox
          className="mt-0.5"
          checked={draft.newest_line_only}
          onCheckedChange={(c) => set({ newest_line_only: c === true })}
        />
        <span>
          <span className="font-medium">Supported: newest release line only</span>
          <span className="block text-xs text-text-muted">
            For projects that publish no support dates but support only their latest {isChart ? 'chart' : 'release'}{' '}
            line. Each line's support ends when the next line's first stable release ships.
          </span>
        </span>
      </label>
      {draft.newest_line_only && (
        <TextField
          label="Support policy link"
          value={draft.newest_line_policy_url}
          placeholder="https://…"
          hint="Required. Where the project says only its newest line is supported."
          onChange={(v) => set({ newest_line_policy_url: v.trim() ? v : null })}
          className="max-w-xl"
        />
      )}
    </div>
  )
}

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
  const [params] = useSearchParams()
  // `/catalog/new?type=image` starts a container image.
  // D-70: a build's "Add Go in the Catalog" opens `/catalog/new?name=Go&find=1`.
  const [blank] = useState<SoftwareProductDraft>(() => ({
    ...BLANK,
    ...(params.get('type') === 'image' ? { package_type: 'image' as const } : {}),
    ...(params.get('name') ? { display_name: params.get('name') as string } : {}),
    // D-85: a distro the image ships opens marked Operating system (`os=1`).
    ...(params.get('os') === '1' ? { operating_system: true } : {}),
    // D-71: the Dockerfile dialog's "Add it" opens `/catalog/new?type=image&image=python`.
    ...(params.get('type') === 'image' && params.get('image')
      ? { image_repository: params.get('image') as string, display_name: params.get('name') ?? (params.get('image') as string).split('/').pop() ?? '' }
      : {}),
  }))
  const initial = product ? (stripMeta(product) as SoftwareProductDraft) : blank
  const base = product?.meta.revision ?? 0
  const [draft, setDraft, clearDraft] = useSessionDraft(creating ? 'product' : null, initial)
  const imageTabs = draft.package_type === 'image'
  const chartTabs = draft.package_type === 'helm-chart'
  const steps = imageTabs ? IMAGE_STEPS : chartTabs ? CHART_STEPS : STEPS
  const tabList: readonly { value: string; label: string }[] = imageTabs ? IMAGE_TABS : chartTabs ? CHART_TABS : TABS
  const [tab, setTab] = useEditorTab(creating ? steps : tabList)
  const [removing, setRemoving] = useState(false)
  const dirty = !same(draft, initial)
  const guard = useUnsavedGuard(dirty && !creating)
  const set = (patch: Partial<SoftwareProductDraft>) => setDraft((d) => ({ ...d, ...patch }))
  const suggest = useSuggestedId({
    enabled: creating,
    kind: 'software_product',
    name: draft.display_name,
    packageType: draft.package_type,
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
      nav.open(
        catalogEditHref(r.target_id, tab === 'sources' || tab === 'builds' || tab === 'versions' ? tab : undefined),
        {},
        true,
      )
    },
  })

  const isChart = draft.package_type === 'helm-chart'
  const isImage = draft.package_type === 'image'
  const customChart = isChart && draft.image_source === 'custom'
  const providers = useEvidenceProviders().data ?? []
  const spec = (ref: string | null) => providers.find((p) => p.provider === splitSource(ref)[0])
  const lcProvider = splitSource(draft.lifecycle_source)[0]
  const manual = lcProvider === 'manual'
  // D-35: only the fields the chosen type and sources use.
  const fromArtifactHub = isChart && splitSource(draft.release_source)[0] === 'artifacthub'
  const fetchedLifecycle = !isChart && !!draft.lifecycle_source && !manual
  const sameAsSupport =
    !isChart && !!draft.lifecycle_source && !!spec(draft.lifecycle_source)?.also_release &&
    draft.release_source === draft.lifecycle_source
  const [changingRelease, setChangingRelease] = useState(false)
  const autoFind = params.get('find') === '1'
  const useCandidate = (c: SourceCandidate) => {
    setChangingRelease(false)
    set(applyCandidate(draft, c))
  }
  const setLifecycle = (v: string | null) => {
    // One source for both (D-35): endoflife.date's releases come with its support dates.
    const follows = !draft.release_source || draft.release_source === draft.lifecycle_source
    set({ lifecycle_source: v, ...(follows && v && spec(v)?.also_release ? { release_source: v } : {}) })
  }
  const software = (products.data ?? []).filter((p) => p.package_type === 'software')
  // Opened once, from the saved record, so editing overrides never collapses it.
  const [hasOverrides] = useState(
    () =>
      (splitSource(initial.lifecycle_source)[0] !== 'manual' && initial.manual_lifecycle.length > 0) ||
      initial.old_lines_maintained,
  )
  // D-65 note: a container image may share its name with software (PostgreSQL, the image
  // and the database inside it), so a name matches only products of the same type.
  const duplicates = creating
    ? findDuplicates(products.data, draft.display_name, draft.product_id, (p) => ({
        id: p.product_id,
        name: p.package_type === draft.package_type ? p.display_name : '',
      }))
    : []
  const missing = [!draft.display_name.trim() && 'Name', !draft.product_id.trim() && 'ID'].filter(
    (x): x is string => !!x,
  )
  const tabs = [
    {
      ...tabList[0],
      changed: !same(
        [draft.package_type, draft.display_name, draft.purpose, draft.product_id, draft.chart_repo_url, draft.chart_name, draft.orchestration, draft.image_repository, draft.operating_system, draft.image_source],
        [initial.package_type, initial.display_name, initial.purpose, initial.product_id, initial.chart_repo_url, initial.chart_name, initial.orchestration, initial.image_repository, initial.operating_system, initial.image_source],
      ),
    },
    {
      ...tabList[1],
      changed: imageTabs
        ? !same(draft.builds ?? [], initial.builds ?? [])
        : chartTabs
          ? !same({ ...draft, chart_versions: [] }, { ...initial, chart_versions: [] })
          : dirty,
    },
    ...(chartTabs ? [{ ...tabList[2], changed: !same(draft.chart_versions ?? [], initial.chart_versions ?? []) }] : []),
  ]
  const back = { to: `/catalog${preservedSearch('catalog')}`, label: 'Catalog' }

  return (
    <EditorShell
      title={product ? product.display_name : 'New product'}
      back={back}
      tabs={tabs}
      tab={tab}
      onTab={setTab}
      stepBar={creating ? <StepBar steps={steps} step={tab} onStep={setTab} /> : undefined}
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
            steps={steps}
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
              setTab(steps[0].value)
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
              {PACKAGE_TYPES.map((t) => (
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
                        // A source the new type can't use is dropped (D-35); saving lists it.
                        release_source: serves(spec(draft.release_source), t) ? draft.release_source : null,
                        // D-65: a container image has no sources of its own.
                        ...(t === 'image' ? { lifecycle_source: null, release_source: null } : {}),
                        // D-53, D-67: both flags describe software only.
                        ...(t !== 'software' ? { orchestration: false, operating_system: false } : {}),
                      })
                    }
                  />
                  {TYPE_LABELS[t]}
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
            {isChart && !fromArtifactHub && <ChartRepoFields draft={draft} set={set} />}
            {isImage && (
              <TextField
                label="Image"
                value={draft.image_repository ?? null}
                placeholder="postgres:16.4-bookworm"
                hint="The name you would docker pull, or its Docker Hub, Quay or GitHub package link. The preview shows the full repository saved, such as docker.io/library/postgres; tags are recorded where the image is used."
                onChange={(v) => set({ image_repository: v.trim() ? v : null })}
              />
            )}
          </div>
          {(isImage || isChart) && (
            <fieldset className="space-y-1" aria-label="Source">
              <legend className="text-sm font-medium">Where does it come from?</legend>
              <div className="inline-flex gap-0.5 rounded-lg bg-border p-0.5" role="radiogroup">
                {(['external', 'custom'] as const).map((src) => (
                  <label
                    key={src}
                    className={cn(
                      'cursor-pointer rounded-md px-3 py-1 text-sm transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-primary',
                      (draft.image_source ?? 'external') === src
                        ? 'bg-surface font-medium text-text shadow-raised'
                        : 'text-text-muted',
                    )}
                  >
                    <input
                      type="radio"
                      name="image-source"
                      className="sr-only"
                      checked={(draft.image_source ?? 'external') === src}
                      onChange={() => set({ image_source: src })}
                    />
                    {SOURCE_LABELS[src].label}
                  </label>
                ))}
              </div>
              <p className="text-xs text-text-muted">
                {isChart
                  ? CHART_SOURCE_HINTS[draft.image_source ?? 'external']
                  : SOURCE_LABELS[draft.image_source ?? 'external'].hint}
              </p>
            </fieldset>
          )}
          {isImage && (
            <p className="text-sm text-text-muted">
              An image has no support dates of its own: what is inside it carries them. Record each tag in use on the
              Builds tab.
            </p>
          )}
          {!isChart && !isImage && (
            <label className="flex items-start gap-2 text-sm">
              <Checkbox
                className="mt-0.5"
                checked={draft.orchestration}
                onCheckedChange={(c) => set({ orchestration: c === true })}
              />
              <span>
                <span className="font-medium">Orchestration</span>
                <span className="block text-xs text-text-muted">
                  Runs containers on a platform, such as OpenShift, Docker or K3s. The Support roadmap groups platforms by
                  it, as by their OS.
                </span>
              </span>
            </label>
          )}
          {!isChart && !isImage && (
            <label className="flex items-start gap-2 text-sm">
              <Checkbox
                className="mt-0.5"
                checked={draft.operating_system ?? false}
                onCheckedChange={(c) => set({ operating_system: c === true })}
              />
              <span>
                <span className="font-medium">Operating system</span>
                <span className="block text-xs text-text-muted">
                  An OS or distro, such as RHEL, Debian or Alpine. Offered first for a platform's Operating system and a
                  base image's distro.
                </span>
              </span>
            </label>
          )}
          {isChart && fromArtifactHub && <FromArtifactHub draft={draft} />}
          {creating && !isChart && !isImage && <EndoflifeMatch draft={draft} set={set} />}
          {creating && isChart && !customChart && !fromArtifactHub && (
            <FindSources title="Find it on Artifact Hub" draft={draft} auto onUse={useCandidate} />
          )}

          {base > 0 ? (
            <SavedIds items={[{ id: draft.product_id }]} />
          ) : (
            <Advanced>
              <TextField
                label="ID"
                value={draft.product_id}
                hint="Generated from the name. Locked after the first save."
                onChange={(v) => {
                  suggest.markTouched()
                  set({ product_id: v })
                }}
                className="max-w-sm"
              />
            </Advanced>
          )}
        </div>
      )}

      {tab === 'builds' && isImage && (
        <BuildsEditor
          productId={draft.product_id}
          repository={draft.image_repository ?? null}
          imageName={imageShortName(draft)}
          source={draft.image_source ?? 'external'}
          builds={draft.builds ?? []}
          onChange={(builds) => set({ builds })}
          versionVariables={draft.version_variables ?? {}}
          onVersionVariablesChange={(version_variables) => set({ version_variables })}
        />
      )}
      {tab === 'versions' && isChart && (
        <ChartVersionsEditor chart={draft} onChange={(chart_versions) => set({ chart_versions })} />
      )}
      {tab === 'sources' && customChart && (
        <div className="max-w-3xl space-y-3">
          <p className="text-sm text-text-muted">
            A custom chart has no release source: TPS never asks a repository. Services are compared with the newest
            version on the Versions tab, by version number, then release date.
          </p>
          {draft.release_source && (
            <p role="status" className="text-sm text-warning">
              Saving drops its release source ({draft.release_source}), which no longer applies.
            </p>
          )}
        </div>
      )}
      {tab === 'sources' && !isImage && !customChart && (
        <div className="max-w-3xl space-y-5">
          <p className="text-sm text-text-muted">
            {isChart
              ? 'TPS fetches chart versions when you refresh evidence. Prefer Artifact Hub when it lists the chart.'
              : 'TPS fetches these when you refresh evidence. Prefer endoflife.date when it lists the product, then release-monitoring.org.'}
          </p>
          <FindSources draft={draft} auto={autoFind} onUse={useCandidate} />
          {!isChart && (
            <SourcePicker
              title="Support dates"
              kind="lifecycle"
              draft={draft}
              value={draft.lifecycle_source}
              onChange={setLifecycle}
            />
          )}
          {!isChart && manual && (
            <ManualLifecycleTable value={draft.manual_lifecycle} onChange={(manual_lifecycle) => set({ manual_lifecycle })} />
          )}
          {sameAsSupport && !changingRelease ? (
            <div
              role="group"
              aria-label="New versions"
              className="flex flex-wrap items-center gap-3 rounded-lg border bg-surface p-4 text-sm"
            >
              <span className="font-medium">New versions</span>
              <span className="text-text-muted">Same as support dates ({spec(draft.lifecycle_source)?.label})</span>
              <Button size="sm" variant="outline" onClick={() => setChangingRelease(true)}>
                Change
              </Button>
            </div>
          ) : (
            <SourcePicker
              title={isChart ? 'Chart versions' : 'New versions'}
              kind="release"
              draft={draft}
              value={draft.release_source}
              onChange={(v) => set({ release_source: v })}
              onFills={(fills) => {
                if (Object.entries(fills).some(([k, v]) => draft[k as keyof SoftwareProductDraft] !== v)) set(fills)
              }}
            />
          )}

          {draft.release_source && !draft.lifecycle_source && (
            <NewestLinePolicy draft={draft} set={set} isChart={isChart} />
          )}

          {/* D-89: software only; an image's or chart's contents are looked up instead. */}
          {!isChart && <NvdCpeField draft={draft} set={set} />}

          <Advanced defaultOpen={hasOverrides}>
            {draft.release_source && (
              <label className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={draft.old_lines_maintained}
                  onCheckedChange={(c) => set({ old_lines_maintained: c === true })}
                />
                Old release lines stay maintained without regular releases
                <span className="text-xs text-text-muted">(no Quiet line or Likely unsupported marks)</span>
              </label>
            )}
            {lcProvider === 'endoflife' && (
              <label className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={draft.extended_support_purchased}
                  onCheckedChange={(c) => set({ extended_support_purchased: c === true })}
                />
                Extended support purchased
                <span className="text-xs text-text-muted">(counts endoflife.date extended support dates)</span>
              </label>
            )}
            {fromArtifactHub && (
              <div className="space-y-1">
                <div className="grid gap-3 sm:grid-cols-2">
                  <ChartRepoFields draft={draft} set={set} />
                </div>
                <p className="text-xs text-text-muted">
                  Override what Artifact Hub gives only when Discover must read the chart elsewhere.
                </p>
              </div>
            )}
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
            {fetchedLifecycle && (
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

const serves = (p: ProviderOption | undefined, type: SoftwareProductDraft['package_type']) =>
  !!p && p.package_types.includes(type)

function ChartRepoFields({
  draft,
  set,
}: {
  draft: SoftwareProductDraft
  set: (patch: Partial<SoftwareProductDraft>) => void
}) {
  return (
    <>
      <TextField
        label="Chart repository URL"
        value={draft.chart_repo_url}
        placeholder="https://charts.example.com"
        onChange={(v) => set({ chart_repo_url: v || null })}
      />
      <TextField label="Chart name" value={draft.chart_name} onChange={(v) => set({ chart_name: v || null })} />
    </>
  )
}

/** D-35: an Artifact Hub chart's repository and name come from its package, read-only. */
function FromArtifactHub({ draft }: { draft: SoftwareProductDraft }) {
  return (
    <div role="group" aria-label="From Artifact Hub" className="space-y-1 rounded-lg border bg-surface-muted px-3 py-2 text-sm">
      <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[max-content_1fr]">
        <dt className="text-text-muted">Chart repository</dt>
        <dd className="font-mono text-xs">{draft.chart_repo_url ?? 'Filled when the source is checked'}</dd>
        <dt className="text-text-muted">Chart name</dt>
        <dd className="font-mono text-xs">{draft.chart_name ?? 'Filled when the source is checked'}</dd>
      </dl>
      <p className="text-xs text-text-muted">From Artifact Hub. Discover reads the chart from here.</p>
    </div>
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
