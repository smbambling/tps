import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { usePlatform, useTeams } from '@/api/queries'
import type { PlatformCategory, PlatformDraft, PlatformModel } from '@/api/types'
import { useReviewMarks, useSuggestedId } from '@/components/inventory/draft'
import { DuplicateDialog } from '@/components/inventory/DuplicateDialog'
import { ConflictBanner, EditActions, ErrorNote, RemoveDialog, ReviewPanel } from '@/components/inventory/editFlow'
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { stripMeta, useEditorNav } from '@/components/inventory/editorState'
import { AssessmentFields, SelectField, TextField } from '@/components/inventory/fields'
import { EMPTY_ASSESSMENT } from '@/components/inventory/marks'
import { InstallationsEditor } from '@/components/inventory/InstallationsEditor'

const CATEGORIES: { value: PlatformCategory; label: string }[] = [
  { value: 'vm', label: 'VM' },
  { value: 'physical', label: 'Physical' },
  { value: 'cluster', label: 'Cluster' },
  { value: 'managed', label: 'Managed' },
  { value: 'appliance', label: 'Appliance' },
  { value: 'other', label: 'Other' },
]
const MODELS: { value: PlatformModel; label: string }[] = [
  { value: 'layered', label: 'Layered (OS + software layers)' },
  { value: 'integrated', label: 'Integrated suite' },
]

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
      <p role="alert" className="text-sm text-destructive">{record.error.message}</p>
    ) : (
      <p className="text-sm text-muted-foreground">Loading…</p>
    )
  }
  const initial = dup
    ? { draft: dup.draft as PlatformDraft, base: dup.base_revision, review: dup.review_paths }
    : record.data
      ? { draft: stripMeta(record.data) as PlatformDraft, base: record.data.meta.revision, review: [] }
      : { draft: BLANK_PLATFORM, base: 0, review: [] }
  return <PlatformForm initial={initial} reload={() => record.refetch()} />
}

function PlatformForm({
  initial,
  reload,
}: {
  initial: { draft: PlatformDraft; base: number; review: string[] }
  reload: () => Promise<unknown>
}) {
  const nav = useEditorNav()
  const navigate = useNavigate()
  const teams = useTeams()
  const [draft, setDraft] = useState(initial.draft)
  const base = initial.base
  const marks = useReviewMarks(initial.review)
  const [removing, setRemoving] = useState(false)
  const [duplicating, setDuplicating] = useState(false)
  const set = (patch: Partial<PlatformDraft>) => setDraft((d) => ({ ...d, ...patch }))

  const idLocked = base > 0
  const suggest = useSuggestedId({
    enabled: !idLocked && initial.review.length === 0,
    kind: 'platform',
    name: draft.display_name,
    category: draft.category,
    onSuggest: (platform_id) => set({ platform_id }),
  })

  const suggestJira = useSuggestedId({
    enabled: !idLocked && initial.review.length === 0,
    kind: 'jira_component',
    name: draft.display_name,
    onSuggest: (jira_component) => set({ jira_component }),
  })

  const flow = useEditFlow({
    targetType: 'platform',
    targetId: draft.platform_id,
    baseRevision: base,
    payload: draft,
    onSaved: (r) => nav.open(`/edit/platform/${encodeURIComponent(r.target_id)}`, {}, true),
  })

  const teamOptions = [
    { value: 'unassigned', label: 'Unassigned' },
    ...(teams.data ?? []).map((t) => ({ value: t.team_id, label: t.display_name })),
  ]

  return (
    <div className="max-w-6xl space-y-4">
      <div className="flex items-center justify-between gap-4">
        <h2 className="text-base font-semibold">
          <Link to="/inventory" className="text-muted-foreground hover:underline">
            Inventory
          </Link>{' '}
          / {base === 0 ? 'New platform' : initial.draft.display_name}
        </h2>
        <EditActions
          flow={flow}
          canRemove={base > 0}
          onRemove={() => setRemoving(true)}
          onDuplicate={base > 0 ? () => setDuplicating(true) : undefined}
        />
      </div>
      {flow.conflict && (
        <ConflictBanner
          onReload={async () => {
            await reload()
            nav.open(`/edit/platform/${encodeURIComponent(draft.platform_id)}`, {}, true)
          }}
        />
      )}
      <ErrorNote error={flow.error} />

      <section className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <TextField label="Name" path="display_name" marks={marks} value={draft.display_name} onChange={(v) => set({ display_name: v })} className="col-span-2" />
        <TextField
          label="ID"
          path="platform_id"
          marks={marks}
          value={draft.platform_id}
          disabled={idLocked}
          hint={idLocked ? 'Locked after the first save.' : suggest.touched ? undefined : 'Generated from the name.'}
          onChange={(v) => {
            suggest.markTouched()
            set({ platform_id: v })
          }}
          className="col-span-2"
        />
        <SelectField label="Category" value={draft.category} options={CATEGORIES} onChange={(v) => set({ category: v as PlatformCategory })} />
        <SelectField label="Model" value={draft.platform_model} options={MODELS} onChange={(v) => set({ platform_model: v as PlatformModel })} />
        <SelectField label="Accountable team" value={draft.team_id} options={teamOptions} onChange={(v) => set({ team_id: v })} className="col-span-2" />
        <TextField
          label="Jira component"
          path="jira_component"
          marks={marks}
          value={draft.jira_component}
          hint={
            !idLocked && !suggestJira.touched && initial.review.length === 0
              ? 'Suggested from the name. Changing the ID never renames the Jira component.'
              : 'Changing the ID never renames the Jira component.'
          }
          onChange={(v) => {
            suggestJira.markTouched()
            set({ jira_component: v || null })
          }}
          className="col-span-2"
        />
      </section>

      <section className="space-y-2">
        <h3 className="text-sm font-semibold">{draft.platform_model === 'integrated' ? 'Suite software' : 'Layers'}</h3>
        <p className="text-xs text-muted-foreground">
          {draft.platform_model === 'integrated'
            ? 'Record the suite product (e.g. OpenShift) and its version here. An integrated suite shows as a single row in the Overview, with this version inline.'
            : 'Record each layer with its own version: the OS (tick "OS layer") and the software on it, such as K3s or Docker. Each layer keeps its own lifecycle evidence.'}
        </p>
        <InstallationsEditor
          value={draft.installations}
          onChange={(installations) => set({ installations })}
          pathPrefix="installations"
          showOsLayer={draft.platform_model === 'layered'}
          addLabel={draft.platform_model === 'integrated' ? 'Add suite product' : 'Add layer'}
          emptyText={
            draft.platform_model === 'integrated'
              ? 'No suite product yet. Add one to record its version.'
              : 'No layers yet. Add the OS and the software on it to record their versions.'
          }
        />
      </section>

      <section className="space-y-2">
        <h3 className="text-sm font-semibold">Platform assessment</h3>
        <AssessmentFields value={draft.assessment} onChange={(assessment) => set({ assessment })} pathPrefix="assessment" />
      </section>

      {flow.preview && <ReviewPanel preview={flow.preview} />}

      {base > 0 && (
        <>
          <RemoveDialog
            open={removing}
            onOpenChange={setRemoving}
            targetType="platform"
            targetId={draft.platform_id}
            baseRevision={base}
            name={initial.draft.display_name}
            onRemoved={() => navigate('/inventory')}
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
    </div>
  )
}
