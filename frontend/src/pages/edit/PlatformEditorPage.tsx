import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { useLabels, usePlatform, usePlatforms, useProducts, useTeams } from '@/api/queries'
import type { PlatformCategory, PlatformDraft, PlatformModel, SoftwareInstallation } from '@/api/types'
import { findDuplicates, REVIEW_STEP, useSessionDraft } from '@/components/create/stepState'
import { DuplicateNote, ReviewStep, StepBar, StepFooter } from '@/components/create/steps'
import { BaseImagesEditor } from '@/components/inventory/BaseImagesEditor'
import { useReviewMarks, useSuggestedId } from '@/components/inventory/draft'
import { DuplicateDialog } from '@/components/inventory/DuplicateDialog'
import { EditorShell } from '@/components/inventory/EditorShell'
import { RemoveDialog, SaveBar } from '@/components/inventory/editFlow'
import { stripMeta, useEditorNav } from '@/components/inventory/editorState'
import { AssessmentFields, SelectField, TextField } from '@/components/inventory/fields'
import { freeId, isDefaultId, newInstallation, splitImage } from '@/components/inventory/installation'
import { InstallationsEditor } from '@/components/inventory/InstallationsEditor'
import { ProductOptions } from '@/components/inventory/ProductOptions'
import { useInventoryRows } from '@/components/inventory/inventoryRows'
import { RecordPager } from '@/components/inventory/RecordPager'
import { EMPTY_ASSESSMENT } from '@/components/inventory/marks'
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { Advanced } from '@/components/page/Advanced'
import { LinkButton } from '@/components/page/LinkButton'
import { SkeletonBlock } from '@/components/page/States'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { useEditorTab } from '@/hooks/useEditorTab'
import { useUnsavedGuard } from '@/hooks/useUnsavedGuard'
import { TOOLTIPS } from '@/components/report/tooltips'
import { PLATFORM_CATEGORIES } from '@/lib/kinds'
import { platformEditHref, platformHref } from '@/lib/routes'
import { ErrorResult } from '@/pages/ResultPage'

const MODELS: PlatformModel[] = ['layered', 'integrated']

const BLANK_PLATFORM: PlatformDraft = {
  platform_id: '',
  display_name: '',
  category: 'vm',
  platform_model: 'layered',
  team_id: 'unassigned',
  jira_component: null,
  installations: [],
  assessment: { ...EMPTY_ASSESSMENT },
}

const TABS = [
  { value: 'details', label: 'Details' },
  { value: 'software', label: 'Software' },
  { value: 'assessment', label: 'Assessment' },
] as const
// Creating (D-30): Details, Software, Assessment (optional), Review.
const STEPS = [TABS[0], TABS[1], { ...TABS[2], optional: true }, REVIEW_STEP]

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

export function PlatformEditorPage() {
  const { key } = useEditorNav()
  return <PlatformEditor key={key} />
}

function PlatformEditor() {
  const { id = 'new' } = useParams()
  const nav = useEditorNav()
  const dup = nav.state.duplicate
  const isNew = id === 'new'
  const record = usePlatform(isNew ? undefined : id)

  if (!isNew && !record.data) {
    return record.error ? (
      <ErrorResult
        error={record.error}
        back={{ to: '/inventory', label: 'Back to Inventory' }}
        fallback={
          <p role="alert" className="text-sm text-error">
            {record.error.message}
          </p>
        }
      />
    ) : (
      <SkeletonBlock lines={6} className="max-w-3xl" />
    )
  }
  const initial = dup
    ? { draft: dup.draft as PlatformDraft, base: dup.base_revision, review: dup.review_paths }
    : record.data
      ? { draft: stripMeta(record.data) as PlatformDraft, base: record.data.meta.revision, review: [] }
      : { draft: BLANK_PLATFORM, base: 0, review: [] }
  return <PlatformForm initial={initial} reload={() => record.refetch()} fromDuplicate={!!dup} />
}

function PlatformForm({
  initial,
  reload,
  fromDuplicate,
}: {
  initial: { draft: PlatformDraft; base: number; review: string[] }
  reload: () => Promise<unknown>
  fromDuplicate: boolean
}) {
  const nav = useEditorNav()
  const navigate = useNavigate()
  const teams = useTeams()
  const { label } = useLabels()
  const base = initial.base
  const creating = base === 0
  const [tab, setTab] = useEditorTab(creating ? STEPS : TABS)
  // A new platform's draft is kept for the session; a duplicate starts from its copy.
  const [draft, setDraft, clearDraft] = useSessionDraft(creating && !fromDuplicate ? 'platform' : null, initial.draft)
  const marks = useReviewMarks(initial.review)
  const [removing, setRemoving] = useState(false)
  const [duplicating, setDuplicating] = useState(false)
  const [showIds, setShowIds] = useState(false)
  const set = (patch: Partial<PlatformDraft>) => setDraft((d) => ({ ...d, ...patch }))
  const dirty = !same(draft, initial.draft)
  const guard = useUnsavedGuard(dirty && !(creating && !fromDuplicate))
  const existing = usePlatforms()
  const { platformRows } = useInventoryRows()
  const duplicates = creating
    ? findDuplicates(existing.data, draft.display_name, draft.platform_id, (p) => ({
        id: p.platform_id,
        name: p.display_name,
      }))
    : []
  const missing = [!draft.display_name.trim() && 'Name', !draft.platform_id.trim() && 'ID'].filter(
    (x): x is string => !!x,
  )

  const idLocked = base > 0
  // A duplicate keeps its backend ID until renamed; then the ID follows the name again.
  const renamed = draft.display_name !== initial.draft.display_name
  const suggest = useSuggestedId({
    enabled: !idLocked && (initial.review.length === 0 || renamed),
    kind: 'platform',
    name: draft.display_name,
    category: draft.category,
    onSuggest: (platform_id) => set({ platform_id }),
  })
  const suggestJira = useSuggestedId({
    // A duplicate with a separate component starts empty; one sharing it keeps it.
    enabled: !idLocked && (initial.review.length === 0 || (renamed && !initial.draft.jira_component)),
    kind: 'jira_component',
    name: draft.display_name,
    onSuggest: (jira_component) => set({ jira_component }),
  })

  const flow = useEditFlow({
    targetType: 'platform',
    targetId: draft.platform_id,
    baseRevision: base,
    payload: draft,
    savedToast: creating
      ? { title: 'Platform created', action: { label: 'Add a service', onClick: () => navigate('/edit/service/new') } }
      : undefined,
    onSaved: (r) => {
      guard.allowNext()
      clearDraft()
      const keep = tab !== TABS[0].value && tab !== REVIEW_STEP.value
      nav.open(`${platformEditHref(r.target_id)}${keep ? `?tab=${tab}` : ''}`, {}, true)
    },
  })

  const teamOptions = [
    { value: 'unassigned', label: 'Unassigned' },
    ...(teams.data ?? []).map((t) => ({ value: t.team_id, label: t.display_name })),
  ]
  const layered = draft.platform_model === 'layered'
  const isImage = draft.category === 'image'
  const DETAIL_KEYS = [
    'display_name',
    'platform_id',
    'category',
    'platform_model',
    'team_id',
    'jira_component',
  ] as const
  const pick = (d: PlatformDraft) => DETAIL_KEYS.map((k) => d[k])
  const tabs = [
    {
      ...TABS[0],
      changed: !same(pick(draft), pick(initial.draft)) || marks.any(['display_name', 'platform_id', 'jira_component']),
    },
    { ...TABS[1], changed: !same(draft.installations, initial.draft.installations) || marks.any(['installations']) },
    { ...TABS[2], changed: !same(draft.assessment, initial.draft.assessment) || marks.any(['assessment']) },
  ]

  return (
    <EditorShell
      title={creating ? 'New platform' : initial.draft.display_name}
      description={creating ? undefined : label('PlatformCategory', draft.category)}
      back={{ to: '/inventory', label: 'Inventory' }}
      tabs={tabs}
      tab={tab}
      onTab={setTab}
      stepBar={creating ? <StepBar steps={STEPS} step={tab} onStep={setTab} /> : undefined}
      actions={
        creating ? undefined : (
          <>
            <RecordPager ids={platformRows.map((p) => p.platform_id)} current={initial.draft.platform_id} href={platformEditHref} />
            <LinkButton to={platformHref(initial.draft.platform_id)} size="sm" variant="outline">
              View in report
            </LinkButton>
          </>
        )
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
              setDraft(initial.draft)
              clearDraft()
              flow.reset()
              setTab(STEPS[0].value)
            }}
            onReload={() => nav.open('/edit/platform/new', {}, true)}
          />
        ) : (
        <SaveBar
          flow={flow}
          dirty={dirty}
          onDiscard={() => {
            setDraft(initial.draft)
            flow.reset()
          }}
          canRemove={base > 0}
          onRemove={() => setRemoving(true)}
          onDuplicate={base > 0 ? () => setDuplicating(true) : undefined}
          onReload={async () => {
            await reload()
            guard.allowNext()
            nav.open(`/edit/platform/${encodeURIComponent(draft.platform_id)}`, {}, true)
          }}
        />
        )
      }
    >
      {tab === 'review' && <ReviewStep flow={flow} />}
      {tab === 'details' && (
        <div className="max-w-3xl space-y-4">
          <DuplicateNote
            where="inventory"
            matches={duplicates.map((p) => ({ id: p.platform_id, name: p.display_name, href: platformEditHref(p.platform_id) }))}
          />
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField
              label="Name"
              path="display_name"
              marks={marks}
              value={draft.display_name}
              onChange={(v) => set({ display_name: v })}
            />
            <SelectField
              label="Accountable team"
              value={draft.team_id}
              options={teamOptions}
              onChange={(v) => set({ team_id: v })}
            />
            <SelectField
              label="Category"
              value={draft.category}
              options={PLATFORM_CATEGORIES.map((c) => ({ value: c, label: label('PlatformCategory', c) }))}
              hint={
                isImage
                  ? 'A container image the team builds, such as a tool image run on laptops and in pipelines.'
                  : draft.category === 'local_host'
                    ? TOOLTIPS.localHost.text
                    : undefined
              }
              // D-65: an image is layered (base images, then its tools).
              onChange={(v) => set(v === 'image' ? { category: v, platform_model: 'layered' } : { category: v as PlatformCategory })}
            />
            {!isImage && (
            <SelectField
              label="Model"
              value={draft.platform_model}
              options={MODELS.map((m) => ({ value: m, label: label('PlatformModel', m) }))}
              hint={
                layered
                  ? 'An operating system with software layers on it, each with its own support dates.'
                  : 'One product that bundles its own OS and components, such as OpenShift.'
              }
              onChange={(v) => set({ platform_model: v as PlatformModel })}
            />
            )}
            <TextField
              label="Jira component"
              path="jira_component"
              marks={marks}
              value={draft.jira_component}
              hint={
                !idLocked && !suggestJira.touched && initial.review.length === 0
                  ? 'Suggested from the name. Tickets with this component count toward this platform.'
                  : 'Tickets with this component count toward this platform.'
              }
              onChange={(v) => {
                suggestJira.markTouched()
                set({ jira_component: v || null })
              }}
            />
          </div>
          <Advanced defaultOpen={marks.has('platform_id')}>
            <TextField
              label="ID"
              path="platform_id"
              marks={marks}
              value={draft.platform_id}
              disabled={idLocked}
              hint={
                idLocked
                  ? 'Locked after the first save. Changing it never renames the Jira component.'
                  : suggest.touched
                    ? undefined
                    : 'Generated from the name and category.'
              }
              onChange={(v) => {
                suggest.markTouched()
                set({ platform_id: v })
              }}
              className="max-w-sm"
            />
          </Advanced>
        </div>
      )}

      {tab === 'software' && (
        <div className="space-y-5">
          {isImage ? (
            <ImageSoftware
              installations={draft.installations}
              onChange={(installations) => set({ installations })}
              showIds={showIds}
            />
          ) : layered ? (
            <>
              <OsLayerField
                installations={draft.installations}
                onChange={(installations) => set({ installations })}
                localHost={draft.category === 'local_host'}
              />
              <section aria-label="Software on this platform" className="space-y-2">
                <h3 className="text-sm font-semibold">Software on this platform</h3>
                <p className="text-xs text-text-muted">
                  Layers that run on the OS, such as K3s or Docker. Each keeps its own support dates. Services hosted
                  here keep their own software.
                </p>
                <InstallationsEditor
                  value={draft.installations.filter((i) => !i.is_os_layer)}
                  onChange={(rest) =>
                    set({ installations: [...draft.installations.filter((i) => i.is_os_layer), ...rest] })
                  }
                  pathPrefix="installations"
                  addLabel="Add layer"
                  emptyText="No other layers yet."
                  showIds={showIds}
                />
              </section>
            </>
          ) : (
            <section aria-label="Suite software" className="space-y-2">
              <h3 className="text-sm font-semibold">Suite software</h3>
              <p className="text-xs text-text-muted">
                Record the suite product (e.g. OpenShift) and its version here. An integrated suite shows as a single
                row on Platforms, with this version inline.
              </p>
              <InstallationsEditor
                value={draft.installations}
                onChange={(installations) => set({ installations })}
                pathPrefix="installations"
                addLabel="Add suite product"
                emptyText="No suite product yet. Add one to record its version."
                showIds={showIds}
              />
            </section>
          )}
          <Advanced>
            <label className="flex items-center gap-2 text-sm">
              <Checkbox checked={showIds} onCheckedChange={(c) => setShowIds(c === true)} />
              Show installation IDs
            </label>
          </Advanced>
        </div>
      )}

      {tab === 'assessment' && (
        <div className="max-w-3xl space-y-2">
          <p className="text-sm text-text-muted">
            The team's view of this platform. Risk from the services it hosts is never counted here.
          </p>
          <AssessmentFields
            value={draft.assessment}
            onChange={(assessment) => set({ assessment })}
            pathPrefix="assessment"
          />
        </div>
      )}

      {guard.dialog}
      {base > 0 && (
        <>
          <RemoveDialog
            open={removing}
            onOpenChange={setRemoving}
            targetType="platform"
            targetId={draft.platform_id}
            baseRevision={base}
            name={initial.draft.display_name}
            onRemoved={() => {
              guard.allowNext()
              navigate('/inventory')
            }}
          />
          <DuplicateDialog
            open={duplicating}
            onOpenChange={setDuplicating}
            kind="platform"
            sourceId={draft.platform_id}
            name={initial.draft.display_name}
            onReady={(d) => nav.open('/edit/platform/new', { duplicate: d })}
          />
        </>
      )}
    </EditorShell>
  )
}

/** D-65: an image platform's Software: Base images (stages and their contents), then its tools. */
function ImageSoftware({
  installations,
  onChange,
  showIds,
}: {
  installations: SoftwareInstallation[]
  onChange: (v: SoftwareInstallation[]) => void
  showIds: boolean
}) {
  const { tools } = splitImage(installations)
  const rest = installations.filter((i) => !tools.includes(i))
  return (
    <>
      <BaseImagesEditor installations={installations} onChange={onChange} pathPrefix="installations" showIds={showIds} />
      <section aria-label="Tools in this image" className="space-y-2">
        <h3 className="text-sm font-semibold">Tools in this image</h3>
        <p className="text-xs text-text-muted">
          What the image is for, installed on top of its base image, such as ansible-core, Molecule or age. Each keeps its
          own support dates.
        </p>
        <InstallationsEditor
          value={tools}
          onChange={(next) => onChange([...rest, ...next])}
          pathPrefix="installations"
          addLabel="Add tool"
          emptyText="No tools yet."
          showIds={showIds}
          takenIds={rest.map((i) => i.installation_id)}
        />
      </section>
    </>
  )
}

/** The OS layer of a layered platform: one product and version (sets `is_os_layer`). */
function OsLayerField({
  installations,
  onChange,
  localHost = false,
}: {
  installations: SoftwareInstallation[]
  onChange: (v: SoftwareInstallation[]) => void
  /** D-73: a Local host needs no operating system recorded. */
  localHost?: boolean
}) {
  const products = useProducts()
  const os = installations.find((i) => i.is_os_layer)
  const rest = installations.filter((i) => i !== os)
  const options = (products.data ?? []).filter((p) => p.package_type === 'software')
  const setOs = (next: SoftwareInstallation | null) => onChange(next ? [next, ...rest] : rest)
  return (
    <section aria-label="Operating system" className="space-y-2">
      <h3 className="text-sm font-semibold">Operating system</h3>
      {localHost && <p className="text-xs text-text-muted">Optional on a Local host: a workstation or CI runner needs none.</p>}
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor="os-product" className="text-xs font-medium">
            Product
          </label>
          <NativeSelect
            id="os-product"
            size="sm"
            aria-label="Operating system"
            value={os?.product_id ?? ''}
            onChange={(e) => {
              const pid = e.target.value
              if (!pid) return setOs(null)
              const others = rest.map((i) => i.installation_id)
              if (!os) return setOs({ ...newInstallation(pid, others), is_os_layer: true })
              setOs(
                isDefaultId(os.installation_id, os.product_id)
                  ? { ...os, product_id: pid, installation_id: freeId(pid, others) }
                  : { ...os, product_id: pid },
              )
            }}
          >
            <NativeSelectOption value="">None recorded</NativeSelectOption>
            <ProductOptions
              osFirst
              options={options.map((p) => ({ value: p.product_id, label: p.display_name, os: p.operating_system }))}
            />
          </NativeSelect>
        </div>
        {os && (
          <div className="flex flex-col gap-1">
            <label htmlFor="os-version" className="text-xs font-medium">
              Version
            </label>
            <Input
              id="os-version"
              aria-label="OS version"
              className="h-8 w-40 font-mono text-xs tabular-nums"
              placeholder="e.g. 9.4"
              value={os.recorded_version ?? ''}
              onChange={(e) => setOs({ ...os, recorded_version: e.target.value || null })}
            />
          </div>
        )}
      </div>
      {installations.filter((i) => i.is_os_layer).length > 1 && (
        <p role="status" className="text-xs text-warning">
          More than one OS layer is recorded; only the first is shown here.
        </p>
      )}
    </section>
  )
}
