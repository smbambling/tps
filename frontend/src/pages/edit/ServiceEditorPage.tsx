import { CopyIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'

import { suggestId, usePlatforms, useService, useTeams } from '@/api/queries'
import type { ComponentProfile, ServiceDraft, ServiceInstance, SharedProfileChoice } from '@/api/types'
import { useReviewMarks, useSuggestedId } from '@/components/inventory/draft'
import { DuplicateDialog } from '@/components/inventory/DuplicateDialog'
import { ConflictBanner, EditActions, ErrorNote, RemoveDialog, ReviewPanel } from '@/components/inventory/editFlow'
import { useEditFlow } from '@/components/inventory/useEditFlow'
import { stripMeta, useEditorNav } from '@/components/inventory/editorState'
import { AssessmentFields, SelectField, TextField } from '@/components/inventory/fields'
import { EMPTY_ASSESSMENT } from '@/components/inventory/marks'
import { ChartInstallations } from '@/components/inventory/ChartInstallations'
import { InstallationsEditor } from '@/components/inventory/InstallationsEditor'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

const BLANK_SERVICE: ServiceDraft = {
  service_id: '',
  display_name: '',
  team_id: 'unassigned',
  jira_component: null,
  component_profiles: [],
  instances: [],
  assessment: { ...EMPTY_ASSESSMENT },
}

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
      <p role="alert" className="text-sm text-destructive">{record.error.message}</p>
    ) : (
      <p className="text-sm text-muted-foreground">Loading…</p>
    )
  }
  const saved = record.data ? (stripMeta(record.data) as ServiceDraft) : null
  const initial = dup
    ? { draft: dup.draft as ServiceDraft, base: dup.base_revision, review: dup.review_paths }
    : saved
      ? { draft: saved, base: record.data!.meta.revision, review: [] }
      : { draft: BLANK_SERVICE, base: 0, review: [] }
  return <ServiceForm initial={initial} saved={dup && isNew ? null : saved} reload={() => record.refetch()} />
}

function ServiceForm({
  initial,
  saved,
  reload,
}: {
  initial: { draft: ServiceDraft; base: number; review: string[] }
  saved: ServiceDraft | null
  reload: () => Promise<unknown>
}) {
  const nav = useEditorNav()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const teams = useTeams()
  const platforms = usePlatforms()
  const [draft, setDraft] = useState(initial.draft)
  const base = initial.base
  const marks = useReviewMarks(initial.review)
  const [choices, setChoices] = useState<SharedProfileChoice[]>([])
  const [removing, setRemoving] = useState(false)
  const [duplicating, setDuplicating] = useState<null | 'service' | 'instance'>(null)
  const [selected, setSelected] = useState(() =>
    Math.max(0, initial.draft.instances.findIndex((i) => i.instance_id === params.get('instance'))),
  )
  const set = (patch: Partial<ServiceDraft>) => setDraft((d) => ({ ...d, ...patch }))

  const idLocked = base > 0
  const suggest = useSuggestedId({
    enabled: !idLocked && initial.review.length === 0,
    kind: 'service',
    name: draft.display_name,
    onSuggest: (service_id) => set({ service_id }),
  })

  const savedInstanceIds = useMemo(() => new Set(saved?.instances.map((i) => i.instance_id)), [saved])
  const savedProfileIds = useMemo(() => new Set(saved?.component_profiles.map((p) => p.profile_id)), [saved])
  const savedChartIds = useMemo(
    () => new Set(saved?.instances.flatMap((i) => i.chart_installations.map((c) => c.chart_installation_id))),
    [saved],
  )
  const dirty = JSON.stringify(draft) !== JSON.stringify(initial.draft)

  const suggestJira = useSuggestedId({
    enabled: !idLocked && initial.review.length === 0,
    kind: 'jira_component',
    name: draft.display_name,
    onSuggest: (jira_component) => set({ jira_component }),
  })

  const flow = useEditFlow({
    targetType: 'service',
    targetId: draft.service_id,
    baseRevision: base,
    payload: draft,
    choices,
    onSaved: (r) => {
      const inst = draft.instances[selected]?.instance_id
      nav.open(`/edit/service/${encodeURIComponent(r.target_id)}${inst ? `?instance=${encodeURIComponent(inst)}` : ''}`, {}, true)
    },
  })

  const instance: ServiceInstance | undefined = draft.instances[selected]
  const profileIdx = instance ? draft.component_profiles.findIndex((p) => p.profile_id === instance.component_profile_id) : -1
  const profile: ComponentProfile | undefined = draft.component_profiles[profileIdx]
  const profileUsers = profile ? draft.instances.filter((i) => i.component_profile_id === profile.profile_id) : []
  const choice = profile ? choices.find((c) => c.profile_id === profile.profile_id) : undefined

  const select = (idx: number) => {
    setSelected(idx)
    const next = new URLSearchParams(params)
    const iid = draft.instances[idx]?.instance_id
    if (iid) next.set('instance', iid)
    else next.delete('instance')
    setParams(next, { replace: true })
  }
  const setInstance = (patch: Partial<ServiceInstance>) =>
    set({ instances: draft.instances.map((i, n) => (n === selected ? { ...i, ...patch } : i)) })
  const setProfile = (patch: Partial<ComponentProfile>) =>
    set({ component_profiles: draft.component_profiles.map((p, n) => (n === profileIdx ? { ...p, ...patch } : p)) })
  const setChoice = (scope: SharedProfileChoice['scope']) => {
    if (!profile || !instance) return
    setChoices((cs) => [
      ...cs.filter((c) => c.profile_id !== profile.profile_id),
      { profile_id: profile.profile_id, scope, instance_id: scope === 'this_instance' ? instance.instance_id : null },
    ])
  }

  const addInstance = async () => {
    const name = `${draft.display_name || 'New'} instance ${draft.instances.length + 1}`
    const instance_id = await suggestId('instance', name).then((r) => r.id, () => '')
    let profiles = draft.component_profiles
    let profile_id = profiles[0]?.profile_id
    if (!profile_id) {
      profile_id = await suggestId('profile', `${draft.service_id || draft.display_name || 'service'} profile`).then((r) => r.id, () => 'profile')
      profiles = [{ profile_id, display_name: 'Default', installations: [] }]
    }
    const inst: ServiceInstance = {
      instance_id,
      display_name: name,
      hosting_platform_id: platforms.data?.[0]?.platform_id ?? '',
      component_profile_id: profile_id,
      environments: [],
      chart_installations: [],
    }
    set({ component_profiles: profiles, instances: [...draft.instances, inst] })
    setSelected(draft.instances.length)
  }

  const newProfile = async () => {
    if (!instance) return
    const profile_id = await suggestId('profile', `${instance.display_name} profile`).then((r) => r.id, () => `${instance.instance_id}-profile`)
    set({
      component_profiles: [...draft.component_profiles, { profile_id, display_name: `${instance.display_name} profile`, installations: [] }],
      instances: draft.instances.map((i, n) => (n === selected ? { ...i, component_profile_id: profile_id } : i)),
    })
  }

  const teamOptions = [
    { value: 'unassigned', label: 'Unassigned' },
    ...(teams.data ?? []).map((t) => ({ value: t.team_id, label: t.display_name })),
  ]
  const hostOptions = (platforms.data ?? []).map((p) => ({ value: p.platform_id, label: p.display_name }))
  if (instance && !hostOptions.some((o) => o.value === instance.hosting_platform_id)) {
    hostOptions.unshift({ value: instance.hosting_platform_id, label: instance.hosting_platform_id || 'Choose a platform' })
  }
  const ipath = (field: string) => (instance ? `instances[${instance.instance_id}].${field}` : field)

  return (
    <div className="max-w-6xl space-y-4">
      <div className="flex items-center justify-between gap-4">
        <h2 className="text-base font-semibold">
          <Link to="/inventory" className="text-muted-foreground hover:underline">
            Inventory
          </Link>{' '}
          / {base === 0 ? 'New service' : (saved?.display_name ?? draft.display_name)}
        </h2>
        <EditActions
          flow={flow}
          canRemove={base > 0}
          onRemove={() => setRemoving(true)}
          onDuplicate={base > 0 ? () => setDuplicating('service') : undefined}
        />
      </div>
      {flow.conflict && (
        <ConflictBanner
          onReload={async () => {
            await reload()
            nav.open(`/edit/service/${encodeURIComponent(draft.service_id)}`, {}, true)
          }}
        />
      )}
      <ErrorNote error={flow.error} />

      <section className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <TextField label="Name" path="display_name" marks={marks} value={draft.display_name} onChange={(v) => set({ display_name: v })} className="col-span-2" />
        <TextField
          label="ID"
          path="service_id"
          marks={marks}
          value={draft.service_id}
          disabled={idLocked}
          hint={idLocked ? 'Locked after the first save.' : 'Generated from the name.'}
          onChange={(v) => {
            suggest.markTouched()
            set({ service_id: v })
          }}
        />
        <SelectField label="Accountable team" value={draft.team_id} options={teamOptions} onChange={(v) => set({ team_id: v })} />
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

      <section className="space-y-3 rounded-lg border p-3">
        <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Instances">
          {draft.instances.map((i, n) => (
            <button
              key={n}
              type="button"
              role="tab"
              aria-selected={n === selected}
              className={cn(
                'rounded-md border px-2 py-1 text-sm',
                n === selected ? 'border-foreground bg-muted font-medium' : 'text-muted-foreground',
                marks.has(`instances[${i.instance_id}].display_name`) && 'ring-2 ring-amber-400',
              )}
              onClick={() => select(n)}
            >
              {i.display_name || i.instance_id || 'Untitled'}
            </button>
          ))}
          <Button size="sm" variant="ghost" onClick={addInstance}>
            <PlusIcon /> Add instance
          </Button>
        </div>

        {!instance ? (
          <p className="text-sm text-muted-foreground">Add an instance to record its software.</p>
        ) : (
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
              <TextField label="Instance name" path={ipath('display_name')} marks={marks} value={instance.display_name} onChange={(v) => setInstance({ display_name: v })} className="col-span-2" />
              <TextField
                label="Instance ID"
                path={ipath('instance_id')}
                marks={marks}
                value={instance.instance_id}
                disabled={savedInstanceIds.has(instance.instance_id)}
                hint={savedInstanceIds.has(instance.instance_id) ? 'Locked after the first save.' : undefined}
                onChange={(v) => setInstance({ instance_id: v })}
                className="col-span-2"
              />
              <SelectField label="Hosting platform" value={instance.hosting_platform_id} options={hostOptions} onChange={(v) => setInstance({ hosting_platform_id: v })} />
              <TextField
                label="Environments"
                value={instance.environments.join(', ')}
                placeholder="prod, staging"
                onChange={(v) => setInstance({ environments: v.split(',').map((s) => s.trim()).filter(Boolean) })}
              />
            </div>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="ghost"
                disabled={dirty || base === 0 || !savedInstanceIds.has(instance.instance_id)}
                title={dirty ? 'Save or discard your changes first' : undefined}
                onClick={() => setDuplicating('instance')}
              >
                <CopyIcon /> Duplicate instance
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="text-destructive"
                onClick={() => {
                  set({ instances: draft.instances.filter((_, n) => n !== selected) })
                  setSelected(0)
                }}
              >
                <Trash2Icon /> Remove instance
              </Button>
            </div>

            <div className="space-y-2">
              <div className="flex flex-wrap items-end gap-3">
                <SelectField
                  label="Component profile"
                  value={instance.component_profile_id}
                  options={draft.component_profiles.map((p) => ({ value: p.profile_id, label: `${p.display_name} (${p.profile_id})` }))}
                  onChange={(v) => setInstance({ component_profile_id: v })}
                  className="w-72"
                />
                {profile && (
                  <TextField label="Profile name" value={profile.display_name} onChange={(v) => setProfile({ display_name: v })} className="w-56" />
                )}
                {profile && !savedProfileIds.has(profile.profile_id) && (
                  <TextField
                    label="Profile ID"
                    path={`component_profiles[${profile.profile_id}].profile_id`}
                    marks={marks}
                    value={profile.profile_id}
                    onChange={(v) =>
                      set({
                        component_profiles: draft.component_profiles.map((p, n) => (n === profileIdx ? { ...p, profile_id: v } : p)),
                        instances: draft.instances.map((i) => (i.component_profile_id === profile.profile_id ? { ...i, component_profile_id: v } : i)),
                      })
                    }
                    className="w-56"
                  />
                )}
                <Button size="sm" variant="ghost" onClick={newProfile}>
                  <PlusIcon /> New profile
                </Button>
              </div>

              {profile && profileUsers.length > 1 && (
                <fieldset className="rounded-md border border-amber-300 bg-amber-50/50 p-2 text-sm" aria-label="Shared profile">
                  <legend className="px-1 text-xs font-medium">
                    Profile shared by {profileUsers.map((i) => i.display_name).join(', ')}
                  </legend>
                  <label className="mr-4 inline-flex items-center gap-2">
                    <input type="radio" name="profile-scope" checked={choice?.scope === 'all_instances'} onChange={() => setChoice('all_instances')} />
                    Update all instances
                  </label>
                  <label className="inline-flex items-center gap-2">
                    <input type="radio" name="profile-scope" checked={choice?.scope === 'this_instance' && choice.instance_id === instance.instance_id} onChange={() => setChoice('this_instance')} />
                    Only this instance ({instance.display_name})
                  </label>
                </fieldset>
              )}

              {profile ? (
                <InstallationsEditor
                  value={profile.installations.filter((i) => i.owner_chart_installation_id === null)}
                  onChange={(independent) =>
                    setProfile({
                      installations: [...independent, ...profile.installations.filter((i) => i.owner_chart_installation_id !== null)],
                    })
                  }
                  pathPrefix={`component_profiles[${profile.profile_id}].installations`}
                />
              ) : (
                <p className="text-sm text-muted-foreground">Choose or create a component profile.</p>
              )}

              <ChartInstallations
                draft={draft}
                instance={instance}
                profile={profile}
                savedChartIds={savedChartIds}
                marks={marks}
                onChange={setDraft}
                onAdopted={(r) => {
                  setDraft(r.draft)
                  marks.reset(r.review_paths)
                  for (const s of r.skipped) toast.info(s)
                }}
              />
            </div>
          </div>
        )}
      </section>

      <section className="space-y-2">
        <h3 className="text-sm font-semibold">Service assessment</h3>
        <AssessmentFields value={draft.assessment} onChange={(assessment) => set({ assessment })} pathPrefix="assessment" />
      </section>

      {flow.preview && <ReviewPanel preview={flow.preview} />}

      {base > 0 && saved && (
        <>
          <RemoveDialog
            open={removing}
            onOpenChange={setRemoving}
            targetType="service"
            targetId={saved.service_id}
            baseRevision={base}
            name={saved.display_name}
            onRemoved={() => navigate('/inventory')}
          />
          <DuplicateDialog
            open={duplicating !== null}
            onOpenChange={(o) => !o && setDuplicating(null)}
            kind={duplicating ?? 'service'}
            sourceId={saved.service_id}
            instanceId={duplicating === 'instance' ? instance?.instance_id : undefined}
            name={duplicating === 'instance' ? (instance?.display_name ?? '') : saved.display_name}
            onReady={(d) => {
              const added = d.target_id === saved.service_id ? (d.draft as ServiceDraft).instances.at(-1)?.instance_id : undefined
              nav.open(
                d.target_id === saved.service_id
                  ? `/edit/service/${encodeURIComponent(saved.service_id)}?instance=${encodeURIComponent(added ?? '')}`
                  : '/edit/service/new',
                { duplicate: d },
              )
            }}
          />
        </>
      )}
    </div>
  )
}
