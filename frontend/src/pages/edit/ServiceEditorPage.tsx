import { useMemo, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'

import { usePlatforms, useService, useServices, useTeams } from '@/api/queries'
import type { ServiceDraft, SharedProfileChoice } from '@/api/types'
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
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { Advanced } from '@/components/page/Advanced'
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
  const base = initial.base
  const creating = base === 0
  const sessionDraft = creating && !fromDuplicate
  const [tab, setTab] = useEditorTab(creating ? STEPS : TABS)
  const teams = useTeams()
  const platforms = usePlatforms()
  const existing = useServices()
  const { serviceRows } = useInventoryRows()
  const [draft, setDraft, clearDraft] = useSessionDraft(sessionDraft ? 'service' : null, initial.draft)
  const marks = useReviewMarks(initial.review)
  const [choices, setChoices] = useState<SharedProfileChoice[]>([])
  const [removing, setRemoving] = useState(false)
  const [duplicating, setDuplicating] = useState<null | 'service' | 'instance'>(null)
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
  const suggest = useSuggestedId({
    enabled: !idLocked && initial.review.length === 0,
    kind: 'service',
    name: draft.display_name,
    onSuggest: (service_id) => set({ service_id }),
  })
  const suggestJira = useSuggestedId({
    enabled: !idLocked && initial.review.length === 0,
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
  const activeChoices = choices.filter((c) => sharedChanged.some((x) => x.profile.profile_id === c.profile_id))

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

  const select = (idx: number) => {
    setSelected(idx)
    const next = new URLSearchParams(params)
    const iid = draft.instances[idx]?.instance_id
    if (iid) next.set('instance', iid)
    else next.delete('instance')
    setParams(next, { replace: true })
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
    onDuplicateInstance: (idx) => {
      select(idx)
      setDuplicating('instance')
    },
  }

  const teamOptions = [
    { value: 'unassigned', label: 'Unassigned' },
    ...(teams.data ?? []).map((t) => ({ value: t.team_id, label: t.display_name })),
  ]
  const pick = <K extends keyof ServiceDraft>(d: ServiceDraft, keys: K[]) => keys.map((k) => d[k])
  const DETAIL_KEYS: (keyof ServiceDraft)[] = ['display_name', 'service_id', 'team_id', 'jira_component']
  const instanceShape = (d: ServiceDraft) => d.instances.map(({ chart_installations: _c, ...rest }) => rest)
  const softwareShape = (d: ServiceDraft) => [d.component_profiles, d.instances.map((i) => i.chart_installations)]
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
        marks.any(['component_profiles[']) ||
        draft.instances.some((i) => marks.any([`instances[${i.instance_id}].chart_installations`])),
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
          onDuplicate={base > 0 ? () => setDuplicating('service') : undefined}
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
          </div>
          <Advanced defaultOpen={marks.has('service_id')}>
            <TextField
              label="ID"
              path="service_id"
              marks={marks}
              value={draft.service_id}
              disabled={idLocked}
              hint={
                idLocked
                  ? 'Locked after the first save. Changing it never renames the Jira component.'
                  : 'Generated from the name.'
              }
              onChange={(v) => {
                suggest.markTouched()
                set({ service_id: v })
              }}
              className="max-w-sm"
            />
          </Advanced>
        </div>
      )}
      {tab === 'instances' && (
        <InstancesTab state={state} onOpenSoftware={(idx) => (select(idx), setTab('software'))} />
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
            open={duplicating !== null}
            onOpenChange={(o) => !o && setDuplicating(null)}
            kind={duplicating ?? 'service'}
            sourceId={saved.service_id}
            instanceId={duplicating === 'instance' ? draft.instances[selected]?.instance_id : undefined}
            name={duplicating === 'instance' ? (draft.instances[selected]?.display_name ?? '') : saved.display_name}
            onReady={(d) => {
              const added =
                d.target_id === saved.service_id ? (d.draft as ServiceDraft).instances.at(-1)?.instance_id : undefined
              nav.open(
                d.target_id === saved.service_id
                  ? `/edit/service/${encodeURIComponent(saved.service_id)}?tab=instances&instance=${encodeURIComponent(added ?? '')}`
                  : '/edit/service/new',
                { duplicate: d },
              )
            }}
          />
        </>
      )}
    </EditorShell>
  )
}
