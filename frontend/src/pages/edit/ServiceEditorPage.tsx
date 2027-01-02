import { useMemo, useState } from 'react'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { duplicateDraft, useLabels, usePlatforms, useService, useServices, useTeams } from '@/api/queries'
import type { CustomerFacing, ServiceDraft, SharedProfileChoice } from '@/api/types'
import { findDuplicates, REVIEW_STEP, useSessionDraft } from '@/components/create/stepState'
import { DuplicateNote, ReviewStep, StepBar, StepFooter } from '@/components/create/steps'
import { useReviewMarks, useSuggestedId } from '@/components/inventory/draft'
import { DuplicateDialog } from '@/components/inventory/DuplicateDialog'
import { EditorShell } from '@/components/inventory/EditorShell'
import { RemoveDialog, SaveBar } from '@/components/inventory/editFlow'
import { stripMeta, useEditorNav } from '@/components/inventory/editorState'
import { AssessmentFields, SelectField, TextField } from '@/components/inventory/fields'
import { useInventoryRows } from '@/components/inventory/inventoryRows'
import { EMPTY_ASSESSMENT } from '@/components/inventory/marks'
import { RecordPager } from '@/components/inventory/RecordPager'
import { SharedSetChoice } from '@/components/inventory/SharedSetChoice'
import { syncSetNames } from '@/components/inventory/softwareSets'
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { Advanced } from '@/components/page/Advanced'
import { SavedIds } from '@/components/page/SavedIds'
import { LinkButton } from '@/components/page/LinkButton'
import { SkeletonBlock } from '@/components/page/States'
import { useEditorTab } from '@/hooks/useEditorTab'
import { useUnsavedGuard } from '@/hooks/useUnsavedGuard'
import { serviceEditHref, serviceHref } from '@/lib/routes'
import { ErrorResult } from '@/pages/ResultPage'

import { InstancesTab, SoftwareTab, type ServiceEditorState } from './ServiceTabs'

const BLANK_SERVICE: ServiceDraft = {
  service_id: '',
  display_name: '',
  team_id: 'unassigned',
  jira_component: null,
  customer_facing: 'not_assessed',
  component_profiles: [],
  instances: [],
  assessment: { ...EMPTY_ASSESSMENT },
}

const TABS = [
  { value: 'details', label: 'Details' },
  { value: 'instances', label: 'Instances' },
  { value: 'software', label: 'Software' },
  { value: 'assessment', label: 'Assessment' },
] as const
// Creating (D-30): Details, Instances, Software, Assessment (optional), Review.
const STEPS = [TABS[0], TABS[1], TABS[2], { ...TABS[3], optional: true }, REVIEW_STEP]

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

export function ServiceEditorPage() {
  const { key } = useEditorNav()
  return <ServiceEditor key={key} />
}

function ServiceEditor() {
  const { id = 'new' } = useParams()
  const nav = useEditorNav()
  const dup = nav.state.duplicate
  const isNew = id === 'new'
  // An instance duplicate targets this saved service, so it still loads the record.
  const record = useService(isNew ? undefined : id)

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
  const saved = record.data ? (stripMeta(record.data) as ServiceDraft) : null
  const initial = dup
    ? { draft: dup.draft as ServiceDraft, base: dup.base_revision, review: dup.review_paths }
    : saved
      ? { draft: saved, base: record.data!.meta.revision, review: [] }
      : { draft: BLANK_SERVICE, base: 0, review: [] }
  return (
    <ServiceForm
      initial={initial}
      saved={dup && isNew ? null : saved}
      reload={() => record.refetch()}
      fromDuplicate={!!dup}
    />
  )
}

function ServiceForm({
  initial,
  saved,
  reload,
  fromDuplicate,
}: {
  initial: { draft: ServiceDraft; base: number; review: string[] }
  saved: ServiceDraft | null
  reload: () => Promise<unknown>
  fromDuplicate: boolean
}) {
  const nav = useEditorNav()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const base = initial.base
  const creating = base === 0
  const sessionDraft = creating && !fromDuplicate
  const [tab, setTab] = useEditorTab(creating ? STEPS : TABS)
  const teams = useTeams()
  const { options } = useLabels()
  const platforms = usePlatforms()
  const existing = useServices()
  const { serviceRows } = useInventoryRows()
  const [draft, setDraft, clearDraft] = useSessionDraft(sessionDraft ? 'service' : null, initial.draft)
  const marks = useReviewMarks(initial.review)
  const [choices, setChoices] = useState<SharedProfileChoice[]>([])
  const [removing, setRemoving] = useState(false)
  const [duplicating, setDuplicating] = useState(false)
  const [selected, setSelected] = useState(() =>
    Math.max(
      0,
      initial.draft.instances.findIndex((i) => i.instance_id === params.get('instance')),
    ),
  )
  const set = (patch: Partial<ServiceDraft>) => setDraft((d) => ({ ...d, ...patch }))
  const dirty = !same(draft, initial.draft)
  const guard = useUnsavedGuard(dirty && !sessionDraft)
  const duplicates = creating
    ? findDuplicates(existing.data, draft.display_name, draft.service_id, (x) => ({
        id: x.service_id,
        name: x.display_name,
      }))
    : []
  const missing = [!draft.display_name.trim() && 'Name', !draft.service_id.trim() && 'ID'].filter(
    (x): x is string => !!x,
  )

  const idLocked = base > 0
  // A duplicate keeps its backend ID until renamed; then the ID follows the name again.
  const renamed = draft.display_name !== initial.draft.display_name
  const suggest = useSuggestedId({
    enabled: !idLocked && (initial.review.length === 0 || renamed),
    kind: 'service',
    name: draft.display_name,
    onSuggest: (service_id) => set({ service_id }),
  })
  const suggestJira = useSuggestedId({
    // A duplicate with a separate component starts empty; one sharing it keeps it.
    enabled: !idLocked && (initial.review.length === 0 || (renamed && !initial.draft.jira_component)),
    kind: 'jira_component',
    name: draft.display_name,
    onSuggest: (jira_component) => set({ jira_component }),
  })

  // Shared software sets that changed: only these need the all/only-one choice.
  const sharedChanged = useMemo(
    () =>
      draft.component_profiles
        .map((p) => ({
          profile: p,
          users: draft.instances.filter((i) => i.component_profile_id === p.profile_id),
          before: saved?.component_profiles.find((x) => x.profile_id === p.profile_id),
        }))
        .filter((x) => x.users.length > 1 && x.before && !same(x.before, x.profile)),
    [draft, saved],
  )
  // Memoized: a new array each render would change the request each render, and the
  // Review step re-previews whenever the request changes.
  const activeChoices = useMemo(
    () => choices.filter((c) => sharedChanged.some((x) => x.profile.profile_id === c.profile_id)),
    [choices, sharedChanged],
  )

  const flow = useEditFlow({
    targetType: 'service',
    targetId: draft.service_id,
    baseRevision: base,
    payload: draft,
    choices: activeChoices,
    savedToast: creating
      ? {
          title: 'Service created',
          action: draft.instances.length === 0
            ? { label: 'Add an instance', onClick: () => navigate(`${serviceEditHref(draft.service_id)}?tab=instances`) }
            : undefined,
        }
      : undefined,
    onSaved: (r) => {
      guard.allowNext()
      clearDraft()
      const inst = draft.instances[selected]?.instance_id
      const q = new URLSearchParams()
      if (tab !== TABS[0].value && tab !== REVIEW_STEP.value) q.set('tab', tab)
      if (inst) q.set('instance', inst)
      nav.open(`/edit/service/${encodeURIComponent(r.target_id)}${q.size ? `?${q}` : ''}`, {}, true)
    },
  })

  /** Select an instance, optionally switching tab in the same URL update (two separate
   *  updates would each start from the old params and the second would undo the first). */
  const select = (idx: number, toTab?: string, iid = draft.instances[idx]?.instance_id) => {
    setSelected(idx)
    const next = new URLSearchParams(params)
    if (iid) next.set('instance', iid)
    else next.delete('instance')
    if (toTab) next.set('tab', toTab)
    setParams(next, { replace: true, state: location.state })
  }

  const state: ServiceEditorState = {
    draft,
    setDraft,
    saved,
    base,
    dirty,
    marks,
    selected,
    select,
    platforms: platforms.data ?? [],
    // D-24: the backend copies the instance from this draft (saved or not); the copy
    // joins the draft unsaved, sharing the source's software set.
    onDuplicateInstance: (idx) => {
      const source = draft.instances[idx]
      if (!source) return
      duplicateDraft({
        kind: 'instance',
        source_id: draft.service_id,
        instance_id: source.instance_id,
        jira_component: 'shared',
        draft,
      }).then(
        (d) => {
          const next = syncSetNames(draft, d.draft as ServiceDraft)
          setDraft(next)
          marks.reset(d.review_paths)
          // The new instance isn't in `draft` yet, so pass its ID.
          select(next.instances.length - 1, undefined, next.instances.at(-1)?.instance_id)
        },
        (e: unknown) =>
          toast.error(`Couldn't duplicate ${source.display_name}: ${e instanceof Error ? e.message : String(e)}`),
      )
    },
  }

  const teamOptions = [
    { value: 'unassigned', label: 'Unassigned' },
    ...(teams.data ?? []).map((t) => ({ value: t.team_id, label: t.display_name })),
  ]
  const pick = <K extends keyof ServiceDraft>(d: ServiceDraft, keys: K[]) => keys.map((k) => d[k])
  const DETAIL_KEYS: (keyof ServiceDraft)[] = ['display_name', 'service_id', 'team_id', 'jira_component', 'customer_facing']
  // Which set an instance uses is software (the Software step changes it), not instance details.
  const instanceShape = (d: ServiceDraft) => d.instances.map(({ component_profile_id: _p, ...rest }) => rest)
  const softwareShape = (d: ServiceDraft) => [d.component_profiles, d.instances.map((i) => i.component_profile_id)]
  const tabs = [
    {
      ...TABS[0],
      changed:
        !same(pick(draft, DETAIL_KEYS), pick(initial.draft, DETAIL_KEYS)) ||
        marks.any(['display_name', 'service_id', 'jira_component']),
    },
    { ...TABS[1], changed: !same(instanceShape(draft), instanceShape(initial.draft)) },
    {
      ...TABS[2],
      changed:
        !same(softwareShape(draft), softwareShape(initial.draft)) ||
        marks.any(['component_profiles[']),
    },
    { ...TABS[3], changed: !same(draft.assessment, initial.draft.assessment) || marks.any(['assessment']) },
  ]

  const title = creating ? 'New service' : (saved?.display_name ?? draft.display_name)
  const sharedChoices = sharedChanged.map((x) => (
    <SharedSetChoice
      key={x.profile.profile_id}
      profile={x.profile}
      users={x.users}
      choice={choices.find((c) => c.profile_id === x.profile.profile_id)}
      onChoose={(c) => setChoices((cs) => [...cs.filter((o) => o.profile_id !== c.profile_id), c])}
    />
  ))

  return (
    <EditorShell
      title={title}
      back={{ to: '/inventory', label: 'Inventory' }}
      tabs={tabs}
      tab={tab}
      onTab={setTab}
      stepBar={creating ? <StepBar steps={STEPS} step={tab} onStep={setTab} /> : undefined}
      actions={
        creating || !saved ? undefined : (
          <>
            <RecordPager ids={serviceRows.map((x) => x.service_id)} current={saved.service_id} href={serviceEditHref} />
            <LinkButton to={serviceHref(saved.service_id)} size="sm" variant="outline">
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
            extra={sharedChoices}
            onDiscard={() => {
              setDraft(initial.draft)
              clearDraft()
              setChoices([])
              flow.reset()
              setTab(STEPS[0].value)
            }}
            onReload={() => nav.open('/edit/service/new', {}, true)}
          />
        ) : (
        <SaveBar
          flow={flow}
          dirty={dirty}
          onDiscard={() => {
            setDraft(initial.draft)
            setChoices([])
            flow.reset()
          }}
          canRemove={base > 0}
          onRemove={() => setRemoving(true)}
          onDuplicate={base > 0 ? () => setDuplicating(true) : undefined}
          onReload={async () => {
            await reload()
            guard.allowNext()
            nav.open(`/edit/service/${encodeURIComponent(draft.service_id)}`, {}, true)
          }}
          extra={sharedChoices}
        />
        )
      }
    >
      {tab === 'review' && <ReviewStep flow={flow} />}
      {tab === 'details' && (
        <div className="max-w-3xl space-y-4">
          <DuplicateNote
            where="inventory"
            matches={duplicates.map((x) => ({ id: x.service_id, name: x.display_name, href: serviceEditHref(x.service_id) }))}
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
            <TextField
              label="Jira component"
              path="jira_component"
              marks={marks}
              value={draft.jira_component}
              hint={
                !idLocked && !suggestJira.touched && initial.review.length === 0
                  ? 'Suggested from the name. Tickets with this component count toward this service.'
                  : 'Tickets with this component count toward this service.'
              }
              onChange={(v) => {
                suggestJira.markTouched()
                set({ jira_component: v || null })
              }}
            />
            <SelectField
              label="Customer-facing"
              path="customer_facing"
              marks={marks}
              value={draft.customer_facing}
              options={options('CustomerFacing')}
              hint="Used directly by customers. Summary's Customer-facing exposure lists the services marked Yes."
              onChange={(v) => set({ customer_facing: v as CustomerFacing })}
            />
          </div>
          {idLocked ? (
            <SavedIds items={[{ id: draft.service_id }]} />
          ) : (
            <Advanced defaultOpen={marks.has('service_id')}>
              <TextField
                label="ID"
                path="service_id"
                marks={marks}
                value={draft.service_id}
                hint="Generated from the name. Locked after the first save."
                onChange={(v) => {
                  suggest.markTouched()
                  set({ service_id: v })
                }}
                className="max-w-sm"
              />
            </Advanced>
          )}
        </div>
      )}
      {tab === 'instances' && (
        <InstancesTab state={state} onOpenSoftware={(idx) => select(idx, 'software')} />
      )}
      {tab === 'software' && <SoftwareTab state={state} />}
      {tab === 'assessment' && (
        <div className="max-w-3xl space-y-2">
          <p className="text-sm text-text-muted">
            The team's view of how critical, observable and well understood this service is. Leave a dimension Not
            assessed rather than guessing.
          </p>
          <AssessmentFields
            value={draft.assessment}
            onChange={(assessment) => set({ assessment })}
            pathPrefix="assessment"
          />
        </div>
      )}

      {guard.dialog}
      {base > 0 && saved && (
        <>
          <RemoveDialog
            open={removing}
            onOpenChange={setRemoving}
            targetType="service"
            targetId={saved.service_id}
            baseRevision={base}
            name={saved.display_name}
            onRemoved={() => {
              guard.allowNext()
              navigate('/inventory')
            }}
          />
          <DuplicateDialog
            open={duplicating}
            onOpenChange={setDuplicating}
            kind="service"
            sourceId={saved.service_id}
            name={saved.display_name}
            onReady={(d) => nav.open('/edit/service/new', { duplicate: d })}
          />
        </>
      )}
    </EditorShell>
  )
}
