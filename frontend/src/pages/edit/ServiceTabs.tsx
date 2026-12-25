import { CopyIcon, PackageIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'

import { suggestId } from '@/api/queries'
import type { ComponentProfile, Platform, ServiceDraft, ServiceInstance } from '@/api/types'
import { ChartInstallations } from '@/components/inventory/ChartInstallations'
import { InstallationsEditor } from '@/components/inventory/InstallationsEditor'
import { SelectField, TextField } from '@/components/inventory/fields'
import type { ReviewMarks } from '@/components/inventory/marks'
import { Advanced } from '@/components/page/Advanced'
import { EmptyState } from '@/components/page/Page'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'

export interface ServiceEditorState {
  draft: ServiceDraft
  setDraft: (d: ServiceDraft | ((d: ServiceDraft) => ServiceDraft)) => void
  saved: ServiceDraft | null
  base: number
  dirty: boolean
  marks: ReviewMarks & { reset: (p: string[]) => void; any: (prefixes: string[]) => boolean }
  selected: number
  select: (idx: number) => void
  platforms: Platform[]
  onDuplicateInstance: (idx: number) => void
}

/** Instances: where each runs and in which environments; add, duplicate, remove. */
export function InstancesTab({
  state,
  onOpenSoftware,
}: {
  state: ServiceEditorState
  onOpenSoftware: (idx: number) => void
}) {
  const { draft, setDraft, saved, base, dirty, marks, platforms } = state
  const savedIds = useMemo(() => new Set(saved?.instances.map((i) => i.instance_id)), [saved])
  const setInstance = (idx: number, patch: Partial<ServiceInstance>) =>
    setDraft((d) => ({ ...d, instances: d.instances.map((i, n) => (n === idx ? { ...i, ...patch } : i)) }))
  const hostOptions = platforms.map((p) => ({ value: p.platform_id, label: p.display_name }))

  const addInstance = async () => {
    const name = `${draft.display_name || 'New'} instance ${draft.instances.length + 1}`
    const instance_id = await suggestId('instance', name).then(
      (r) => r.id,
      () => '',
    )
    let profiles = draft.component_profiles
    let profile_id = profiles[0]?.profile_id
    if (!profile_id) {
      profile_id = await suggestId('profile', `${draft.service_id || draft.display_name || 'service'} software`).then(
        (r) => r.id,
        () => 'software',
      )
      profiles = [{ profile_id, display_name: 'Default', installations: [] }]
    }
    const inst: ServiceInstance = {
      instance_id,
      display_name: name,
      hosting_platform_id: platforms[0]?.platform_id ?? '',
      component_profile_id: profile_id,
      environments: [],
      chart_installations: [],
    }
    setDraft((d) => ({ ...d, component_profiles: profiles, instances: [...d.instances, inst] }))
    state.select(draft.instances.length)
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-text-muted">
        Each instance is one running copy of the service on a platform. Instances can share a software set when they run
        the same versions.
      </p>
      {draft.instances.length === 0 ? (
        <EmptyState
          title="No instances yet"
          action={
            <Button size="sm" onClick={() => void addInstance()}>
              <PlusIcon /> Add instance
            </Button>
          }
        >
          Add one for each place the service runs.
        </EmptyState>
      ) : (
        <>
          <Table aria-label="Instances">
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Runs on</TableHead>
                <TableHead>Environments</TableHead>
                <TableHead>Software set</TableHead>
                <TableHead className="w-72" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {draft.instances.map((i, n) => {
                const options = hostOptions.some((o) => o.value === i.hosting_platform_id)
                  ? hostOptions
                  : [
                      { value: i.hosting_platform_id, label: i.hosting_platform_id || 'Choose a platform' },
                      ...hostOptions,
                    ]
                const profile = draft.component_profiles.find((p) => p.profile_id === i.component_profile_id)
                return (
                  <TableRow key={n}>
                    <TableCell>
                      <Input
                        aria-label={`Name of instance ${n + 1}`}
                        className={cn(
                          'h-8',
                          marks.has(`instances[${i.instance_id}].display_name`) && 'ring-2 ring-warning',
                        )}
                        value={i.display_name}
                        onChange={(e) => {
                          marks.clear(`instances[${i.instance_id}].display_name`)
                          setInstance(n, { display_name: e.target.value })
                        }}
                      />
                    </TableCell>
                    <TableCell>
                      <NativeSelect
                        size="sm"
                        aria-label={`Platform for ${i.display_name}`}
                        value={i.hosting_platform_id}
                        onChange={(e) => setInstance(n, { hosting_platform_id: e.target.value })}
                      >
                        {options.map((o) => (
                          <NativeSelectOption key={o.value} value={o.value}>
                            {o.label}
                          </NativeSelectOption>
                        ))}
                      </NativeSelect>
                    </TableCell>
                    <TableCell>
                      <Input
                        aria-label={`Environments for ${i.display_name}`}
                        className="h-8 w-40"
                        placeholder="prod, staging"
                        value={i.environments.join(', ')}
                        onChange={(e) =>
                          setInstance(n, {
                            environments: e.target.value
                              .split(',')
                              .map((s) => s.trim())
                              .filter(Boolean),
                          })
                        }
                      />
                    </TableCell>
                    <TableCell className="text-xs">{profile?.display_name ?? '—'}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">
                      <Button size="sm" variant="ghost" onClick={() => onOpenSoftware(n)}>
                        <PackageIcon /> Software
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        aria-label={`Duplicate ${i.display_name}`}
                        disabled={dirty || base === 0 || !savedIds.has(i.instance_id)}
                        title={dirty ? 'Save or discard your changes first' : undefined}
                        onClick={() => state.onDuplicateInstance(n)}
                      >
                        <CopyIcon /> Duplicate
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-error"
                        aria-label={`Remove ${i.display_name}`}
                        onClick={() => {
                          setDraft((d) => ({ ...d, instances: d.instances.filter((_, k) => k !== n) }))
                          state.select(0)
                        }}
                      >
                        <Trash2Icon />
                      </Button>
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
          <Button size="sm" variant="outline" onClick={() => void addInstance()}>
            <PlusIcon /> Add instance
          </Button>
        </>
      )}
      {draft.instances.length > 0 && (
        <Advanced defaultOpen={draft.instances.some((i) => marks.has(`instances[${i.instance_id}].instance_id`))}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {draft.instances.map((i, n) => (
              <TextField
                key={n}
                label={`ID of ${i.display_name || `instance ${n + 1}`}`}
                path={`instances[${i.instance_id}].instance_id`}
                marks={marks}
                value={i.instance_id}
                disabled={savedIds.has(i.instance_id)}
                hint={savedIds.has(i.instance_id) ? 'Locked after the first save.' : undefined}
                onChange={(v) => setInstance(n, { instance_id: v })}
              />
            ))}
          </div>
        </Advanced>
      )}
    </div>
  )
}

/** Software of one instance: its software set (shared or own) and Helm charts. */
export function SoftwareTab({ state }: { state: ServiceEditorState }) {
  const { draft, setDraft, saved, marks, selected } = state
  const [showIds, setShowIds] = useState(false)
  const savedProfileIds = useMemo(() => new Set(saved?.component_profiles.map((p) => p.profile_id)), [saved])
  const savedChartIds = useMemo(
    () => new Set(saved?.instances.flatMap((i) => i.chart_installations.map((c) => c.chart_installation_id))),
    [saved],
  )
  const instance = draft.instances[selected]
  if (!instance) {
    return (
      <EmptyState title="No instances yet">
        Add an instance on the Instances tab, then record the software it runs here.
      </EmptyState>
    )
  }
  const profileIdx = draft.component_profiles.findIndex((p) => p.profile_id === instance.component_profile_id)
  const profile: ComponentProfile | undefined = draft.component_profiles[profileIdx]
  const users = profile ? draft.instances.filter((i) => i.component_profile_id === profile.profile_id) : []
  const setProfile = (patch: Partial<ComponentProfile>) =>
    setDraft((d) => ({
      ...d,
      component_profiles: d.component_profiles.map((p, n) => (n === profileIdx ? { ...p, ...patch } : p)),
    }))
  const setInstanceProfile = (profile_id: string) =>
    setDraft((d) => ({
      ...d,
      instances: d.instances.map((i, n) => (n === selected ? { ...i, component_profile_id: profile_id } : i)),
    }))
  const newProfile = async () => {
    const profile_id = await suggestId('profile', `${instance.display_name} software`).then(
      (r) => r.id,
      () => `${instance.instance_id}-software`,
    )
    setDraft((d) => ({
      ...d,
      component_profiles: [
        ...d.component_profiles,
        { profile_id, display_name: `${instance.display_name} software`, installations: [] },
      ],
      instances: d.instances.map((i, n) => (n === selected ? { ...i, component_profile_id: profile_id } : i)),
    }))
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-3">
        <SelectField
          label="Instance"
          value={String(selected)}
          options={draft.instances.map((i, n) => ({ value: String(n), label: i.display_name || i.instance_id }))}
          onChange={(v) => state.select(Number(v))}
          className="w-64"
        />
        <span className="pb-2 text-xs text-text-muted">
          {instance.hosting_platform_id &&
            `Runs on ${state.platforms.find((p) => p.platform_id === instance.hosting_platform_id)?.display_name ?? instance.hosting_platform_id}`}
        </span>
      </div>

      <section aria-label="Software set" className="space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <SelectField
            label="Software set"
            value={instance.component_profile_id}
            options={draft.component_profiles.map((p) => ({ value: p.profile_id, label: p.display_name }))}
            onChange={setInstanceProfile}
            className="w-64"
          />
          {profile && (
            <TextField
              label="Software set name"
              value={profile.display_name}
              onChange={(v) => setProfile({ display_name: v })}
              className="w-56"
            />
          )}
          <Button size="sm" variant="ghost" onClick={() => void newProfile()}>
            <PlusIcon /> New software set
          </Button>
        </div>
        {users.length > 1 && (
          <p className="text-xs text-text-muted">
            Shared with{' '}
            {users
              .filter((u) => u !== instance)
              .map((u) => u.display_name)
              .join(', ')}
            . If you change it, you choose whether the change applies to all of them before saving.
          </p>
        )}
        {profile ? (
          <InstallationsEditor
            value={profile.installations.filter((i) => i.owner_chart_installation_id === null)}
            onChange={(independent) =>
              setProfile({
                installations: [
                  ...independent,
                  ...profile.installations.filter((i) => i.owner_chart_installation_id !== null),
                ],
              })
            }
            pathPrefix={`component_profiles[${profile.profile_id}].installations`}
            showIds={showIds}
          />
        ) : (
          <p className="text-sm text-text-muted">
            Choose or create a software set: the software this instance runs, which other instances can share.
          </p>
        )}
      </section>

      <ChartInstallations
        draft={draft}
        instance={instance}
        profile={profile}
        savedChartIds={savedChartIds}
        marks={marks}
        showIds={showIds}
        onChange={setDraft}
        onAdopted={(r) => {
          setDraft(r.draft)
          marks.reset(r.review_paths)
          for (const s of r.skipped) toast.info(s)
        }}
      />

      <Advanced
        defaultOpen={
          !!profile &&
          !savedProfileIds.has(profile.profile_id) &&
          marks.has(`component_profiles[${profile.profile_id}].profile_id`)
        }
      >
        <label className="flex items-center gap-2 text-sm">
          <Checkbox checked={showIds} onCheckedChange={(c) => setShowIds(c === true)} />
          Show installation and chart IDs
        </label>
        {profile && !savedProfileIds.has(profile.profile_id) && (
          <TextField
            label="Software set ID"
            path={`component_profiles[${profile.profile_id}].profile_id`}
            marks={marks}
            value={profile.profile_id}
            hint="Locked after the first save."
            onChange={(v) =>
              setDraft((d) => ({
                ...d,
                component_profiles: d.component_profiles.map((p, n) =>
                  n === profileIdx ? { ...p, profile_id: v } : p,
                ),
                instances: d.instances.map((i) =>
                  i.component_profile_id === profile.profile_id ? { ...i, component_profile_id: v } : i,
                ),
              }))
            }
            className="max-w-sm"
          />
        )}
      </Advanced>
    </div>
  )
}
