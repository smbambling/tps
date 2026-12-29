import { CopyIcon, PackageIcon, PlusIcon, SplitIcon, Trash2Icon } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { suggestId, useEnvironments } from '@/api/queries'
import type { ComponentProfile, Platform, ServiceDraft, ServiceInstance, SoftwareInstallation } from '@/api/types'
import { BaseImagesEditor } from '@/components/inventory/BaseImagesEditor'
import { ChartInstallations } from '@/components/inventory/ChartInstallations'
import { InstallationsEditor } from '@/components/inventory/InstallationsEditor'
import { SetImageBuild } from '@/components/inventory/SetImageBuild'
import { freeId, splitImage } from '@/components/inventory/installation'
import { TextField } from '@/components/inventory/fields'
import type { ReviewMarks } from '@/components/inventory/marks'
import {
  autoSetName,
  blockTitle,
  mergeInstance,
  orphanedBy,
  setBlocks,
  splitInstance,
  syncSetNames,
} from '@/components/inventory/softwareSets'
import { Advanced } from '@/components/page/Advanced'
import { EmptyState } from '@/components/page/Page'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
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

/** Instances: where each runs and in which environment; add, duplicate, remove. */
export function InstancesTab({
  state,
  onOpenSoftware,
}: {
  state: ServiceEditorState
  onOpenSoftware: (idx: number) => void
}) {
  const { draft, setDraft, saved, marks, platforms } = state
  const savedIds = useMemo(() => new Set(saved?.instances.map((i) => i.instance_id)), [saved])
  const setInstance = (idx: number, patch: Partial<ServiceInstance>) =>
    setDraft((d) =>
      syncSetNames(d, { ...d, instances: d.instances.map((i, n) => (n === idx ? { ...i, ...patch } : i)) }),
    )

  // An unsaved instance's ID follows its name (the backend suggests it) until the ID is
  // typed by hand under Advanced; saved IDs are locked.
  const typedIds = useRef(new Set<string>())
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>())
  const rename = (idx: number, display_name: string) => {
    setInstance(idx, { display_name })
    const id = draft.instances[idx]?.instance_id ?? ''
    if (savedIds.has(id) || typedIds.current.has(id) || !display_name.trim()) return
    clearTimeout(timers.current.get(idx))
    timers.current.set(
      idx,
      setTimeout(() => {
        suggestId('instance', display_name).then(
          (r) =>
            setDraft((d) => {
              if (d.instances[idx]?.instance_id !== id) return d
              const others = d.instances.filter((_, n) => n !== idx).map((i) => i.instance_id)
              return {
                ...d,
                instances: d.instances.map((i, n) => (n === idx ? { ...i, instance_id: freeId(r.id, others) } : i)),
              }
            }),
          () => {},
        )
      }, 250),
    )
  }
  const hostOptions = platforms.map((p) => ({ value: p.platform_id, label: p.display_name }))
  const envValues = useEnvironments().data?.values ?? []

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
      profiles = [{ profile_id, display_name: 'Default', installations: [], chart_installations: [] }]
    }
    const inst: ServiceInstance = {
      instance_id,
      display_name: name,
      hosting_platform_id: platforms[0]?.platform_id ?? '',
      component_profile_id: profile_id,
      environment: null,
    }
    setDraft((d) => syncSetNames(d, { ...d, component_profiles: profiles, instances: [...d.instances, inst] }))
    state.select(draft.instances.length)
  }

  return (
    <div className="space-y-4">
      <p className="max-w-3xl text-sm text-text-muted">
        Each instance is one place the service runs. You record their software on the next step, once for all
        instances that run the same versions. Each instance's environment comes from{' '}
        <Link to="/settings#environments" className="text-primary hover:underline">
          the Environments list in Settings
        </Link>
        .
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
                <TableHead>Environment</TableHead>
                <TableHead>
                  <span className="sr-only">Actions</span>
                </TableHead>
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
                return (
                  <TableRow key={n}>
                    <TableCell>
                      <Input
                        aria-label={`Name of instance ${n + 1}`}
                        className={cn(
                          'h-8 min-w-24',
                          marks.has(`instances[${i.instance_id}].display_name`) && 'ring-2 ring-warning',
                        )}
                        value={i.display_name}
                        onChange={(e) => {
                          marks.clear(`instances[${i.instance_id}].display_name`)
                          rename(n, e.target.value)
                        }}
                      />
                    </TableCell>
                    <TableCell>
                      {/* min-w-28: a percentage-width select adds nothing to the cell's minimum, so it collapsed. */}
                      <NativeSelect
                        size="sm"
                        className="w-full min-w-28"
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
                      <NativeSelect
                        size="sm"
                        className="w-full min-w-28"
                        aria-label={`Environment for ${i.display_name}`}
                        value={i.environment ?? ''}
                        onChange={(e) => setInstance(n, { environment: e.target.value || null })}
                      >
                        <NativeSelectOption value="">Not set</NativeSelectOption>
                        {envValues.map((v) => (
                          <NativeSelectOption key={v} value={v}>
                            {v}
                          </NativeSelectOption>
                        ))}
                        {i.environment && !envValues.includes(i.environment) && (
                          <NativeSelectOption value={i.environment}>{i.environment} (not on the list)</NativeSelectOption>
                        )}
                      </NativeSelect>
                    </TableCell>
                    <TableCell className="text-right whitespace-nowrap">
                      {/* Fit to width step 3: the words hide; they stay in the hover and the accessible name. */}
                      <Tooltip>
                        <TooltipTrigger render={<Button size="sm" variant="ghost" onClick={() => onOpenSoftware(n)} />}>
                          <PackageIcon /> <span className="group-data-[fit-icons]/table:sr-only">Software</span>
                        </TooltipTrigger>
                        <TooltipContent>Software for {i.display_name}</TooltipContent>
                      </Tooltip>
                      <Tooltip>
                        <TooltipTrigger
                          render={
                            <Button
                              size="sm"
                              variant="ghost"
                              aria-label={`Duplicate ${i.display_name}`}
                              onClick={() => state.onDuplicateInstance(n)}
                            />
                          }
                        >
                          <CopyIcon /> <span className="group-data-[fit-icons]/table:sr-only">Duplicate</span>
                        </TooltipTrigger>
                        <TooltipContent>Duplicate {i.display_name}</TooltipContent>
                      </Tooltip>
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
                onChange={(v) => {
                  typedIds.current.add(v)
                  setInstance(n, { instance_id: v })
                }}
              />
            ))}
          </div>
        </Advanced>
      )}
    </div>
  )
}

/**
 * Software, one block per software set: instances that run the same software share a block,
 * so it is recorded once. "Runs different versions" gives an instance its own copy; "Same
 * software as" puts it back. Set names and IDs are automatic and live under Advanced.
 */
export function SoftwareTab({ state }: { state: ServiceEditorState }) {
  const { draft, setDraft, saved, marks, selected } = state
  const [showIds, setShowIds] = useState(false)
  const savedProfileIds = useMemo(() => new Set(saved?.component_profiles.map((p) => p.profile_id)), [saved])
  const savedChartIds = useMemo(
    () =>
      new Set(saved?.component_profiles.flatMap((p) => p.chart_installations.map((c) => c.chart_installation_id))),
    [saved],
  )
  const blocks = setBlocks(draft)
  const total = draft.instances.length
  // "Same software as" asks first when it would drop software or charts nobody else uses.
  const [pendingMerge, setPendingMerge] = useState<{ idx: number; target: string } | null>(null)
  const merge = (idx: number, target: string) => {
    const left = orphanedBy(draft, idx)
    if (left && (left.installations.length > 0 || left.chart_installations.length > 0))
      setPendingMerge({ idx, target })
    else setDraft((d) => mergeInstance(d, idx, target))
  }

  // Opened from an instance's Software button: bring its block into view.
  const selectedProfile = draft.instances[selected]?.component_profile_id
  const scrolled = useRef(false)
  useEffect(() => {
    if (scrolled.current || blocks.length < 2 || !selectedProfile) return
    scrolled.current = true
    document.getElementById(`set-${selectedProfile}`)?.scrollIntoView?.({ block: 'start' })
  }, [blocks.length, selectedProfile])

  if (total === 0) {
    return (
      <EmptyState title="No instances yet">
        Add an instance on the Instances step, then record the software it runs here.
      </EmptyState>
    )
  }

  const setProfile = (profileIdx: number, patch: Partial<ComponentProfile>) =>
    setDraft((d) => ({
      ...d,
      component_profiles: d.component_profiles.map((p, n) => (n === profileIdx ? { ...p, ...patch } : p)),
    }))
  const split = async (idx: number) => {
    const inst = draft.instances[idx]
    const suggested = await suggestId('profile', autoSetName([inst])).then(
      (r) => r.id,
      () => `${inst.instance_id}-software`,
    )
    setDraft((d) => splitInstance(d, idx, suggested))
  }
  /** An instance whose set is missing gets a new empty one. */
  const startSet = async (idx: number) => {
    const inst = draft.instances[idx]
    const suggested = await suggestId('profile', autoSetName([inst])).then(
      (r) => r.id,
      () => `${inst.instance_id}-software`,
    )
    setDraft((d) => {
      const profile_id = freeId(
        suggested,
        d.component_profiles.map((p) => p.profile_id),
      )
      return {
        ...d,
        component_profiles: [
          ...d.component_profiles,
          { profile_id, display_name: autoSetName([inst]), installations: [], chart_installations: [] },
        ],
        instances: d.instances.map((i, n) => (n === idx ? { ...i, component_profile_id: profile_id } : i)),
      }
    })
  }

  return (
    <div className="space-y-6">
      <p className="max-w-3xl text-sm text-text-muted">
        {blocks.length === 1 && total > 1
          ? 'All instances run the same software, so you record it once. If one runs different versions, split it off: it starts as a copy and you change what differs.'
          : 'Instances that run the same software share one list. Split an instance off when its versions differ, or put it back with Same software as.'}
      </p>

      {blocks.map((block) => {
        const { profile, profileIdx, users } = block
        const title = blockTitle(block, total)
        const others = blocks.filter((b) => b !== block && b.profile)
        const sharedSaved = !!profile && users.length > 1 && savedProfileIds.has(profile.profile_id)
        return (
          <section
            key={profile?.profile_id ?? `missing-${users[0].idx}`}
            id={profile ? `set-${profile.profile_id}` : undefined}
            aria-label={title}
            className="space-y-3 rounded-lg border p-4"
          >
            <div className="space-y-2">
              <h3 className="text-sm font-semibold">{title}</h3>
              <ul aria-label={`Instances in ${title}`} className="flex flex-wrap gap-x-4 gap-y-2">
                {users.map(({ instance, idx }) => (
                  <li key={idx} className="flex items-center gap-1 text-sm">
                    <span className="rounded-md border px-2 py-0.5">{instance.display_name || instance.instance_id}</span>
                    {users.length > 1 && profile && (
                      <Button
                        size="sm"
                        variant="outline"
                        aria-label={`${instance.display_name} runs different versions`}
                        onClick={() => void split(idx)}
                      >
                        <SplitIcon /> Runs different versions
                      </Button>
                    )}
                    {others.length > 0 && (
                      <NativeSelect
                        size="sm"
                        aria-label={`Same software as (${instance.display_name})`}
                        value=""
                        onChange={(e) => merge(idx, e.target.value)}
                      >
                        <NativeSelectOption value="" disabled>
                          Same software as…
                        </NativeSelectOption>
                        {others.map((b) => (
                          <NativeSelectOption key={b.profile!.profile_id} value={b.profile!.profile_id}>
                            {b.users.map((u) => u.instance.display_name || u.instance.instance_id).join(', ')}
                          </NativeSelectOption>
                        ))}
                      </NativeSelect>
                    )}
                  </li>
                ))}
              </ul>
              {sharedSaved && (
                <p className="text-xs text-text-muted">
                  A change here applies to all {users.length}. Before saving you can choose to apply it to only one of
                  them instead.
                </p>
              )}
            </div>

            {profile && (
              <SetImageBuild
                image={profile.image ?? null}
                instances={users}
                onImage={(image) =>
                  setDraft((d) => ({
                    ...d,
                    component_profiles: d.component_profiles.map((p, n) => (n === profileIdx ? { ...p, image } : p)),
                    // Own builds are tags of the old image: another image (or none) clears them.
                    instances:
                      image?.product_id === profile.image?.product_id
                        ? d.instances
                        : d.instances.map((i) =>
                            i.component_profile_id === profile.profile_id ? { ...i, build_tag: null } : i,
                          ),
                  }))
                }
                onInstanceBuild={(idx, build_tag) =>
                  setDraft((d) => ({ ...d, instances: d.instances.map((i, n) => (n === idx ? { ...i, build_tag } : i)) }))
                }
              />
            )}

            {profile ? (
              <SetSoftware
                installations={profile.installations}
                onChange={(installations) => setProfile(profileIdx, { installations })}
                pathPrefix={`component_profiles[${profile.profile_id}].installations`}
                showIds={showIds}
              />
            ) : (
              <Button size="sm" variant="outline" onClick={() => void startSet(users[0].idx)}>
                <PlusIcon /> Record software
              </Button>
            )}

            {profile && (
              <ChartInstallations
                draft={draft}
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
            )}
          </section>
        )
      })}

      {pendingMerge && (
        <MergeDialog
          draft={draft}
          {...pendingMerge}
          onClose={() => setPendingMerge(null)}
          onMerge={() => {
            const { idx, target } = pendingMerge
            setDraft((d) => mergeInstance(d, idx, target))
            setPendingMerge(null)
          }}
        />
      )}

      <Advanced
        defaultOpen={draft.component_profiles.some(
          (p) => !savedProfileIds.has(p.profile_id) && marks.has(`component_profiles[${p.profile_id}].profile_id`),
        )}
      >
        <label className="flex items-center gap-2 text-sm">
          <Checkbox checked={showIds} onCheckedChange={(c) => setShowIds(c === true)} />
          Show installation and chart IDs
        </label>
        <p className="text-xs text-text-muted">
          Each list above is a software set. Its name and ID come from the instances that use it.
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          {blocks.map(({ profile, profileIdx, users }) =>
            profile ? (
              <div key={profile.profile_id} className="contents">
                <TextField
                  label={`Set name (${users.map((u) => u.instance.display_name).join(', ')})`}
                  value={profile.display_name}
                  onChange={(v) => setProfile(profileIdx, { display_name: v })}
                />
                <TextField
                  label={`Set ID (${users.map((u) => u.instance.display_name).join(', ')})`}
                  path={`component_profiles[${profile.profile_id}].profile_id`}
                  marks={marks}
                  value={profile.profile_id}
                  disabled={savedProfileIds.has(profile.profile_id)}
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
                />
              </div>
            ) : null,
          )}
        </div>
      </Advanced>
    </div>
  )
}

/** "Same software as" when the instance's own list (nobody else uses it) has content: it is replaced. */
function MergeDialog({
  draft,
  idx,
  target,
  onClose,
  onMerge,
}: {
  draft: ServiceDraft
  idx: number
  target: string
  onClose: () => void
  onMerge: () => void
}) {
  const inst = draft.instances[idx]
  const name = inst.display_name || inst.instance_id
  const others = draft.instances
    .filter((i) => i.component_profile_id === target)
    .map((i) => i.display_name || i.instance_id)
    .join(', ')
  const left = orphanedBy(draft, idx)
  const software = left?.installations.filter((i) => i.owner_chart_installation_id === null).length ?? 0
  const charts = left?.chart_installations.map((c) => c.release_name || c.product_id || c.chart_installation_id) ?? []
  const parts = [
    software > 0 && `${software} software ${software === 1 ? 'entry' : 'entries'}`,
    charts.length > 0 && `${charts.length === 1 ? 'a Helm chart' : `${charts.length} Helm charts`} (${charts.join(', ')})`,
  ].filter(Boolean)
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Same software as {others}</DialogTitle>
          <DialogDescription>
            {name} will run what {others} {others.includes(',') ? 'run' : 'runs'}, including Helm charts. Its own list,
            with {parts.join(' and ')}, is removed.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={onMerge}>Use the same software</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/**
 * A software set's own rows: its software (not under a chart), then (D-68) the container
 * images it runs, each owning its contents. Chart-owned rows stay as they are.
 */
function SetSoftware({
  installations,
  onChange,
  pathPrefix,
  showIds,
}: {
  installations: SoftwareInstallation[]
  onChange: (v: SoftwareInstallation[]) => void
  pathPrefix: string
  showIds: boolean
}) {
  const charted = installations.filter((i) => i.owner_chart_installation_id !== null)
  const independent = installations.filter((i) => i.owner_chart_installation_id === null)
  const { tools } = splitImage(independent)
  const imageRows = independent.filter((i) => !tools.includes(i))
  return (
    <>
      <InstallationsEditor
        value={tools}
        onChange={(next) => onChange([...next, ...imageRows, ...charted])}
        pathPrefix={pathPrefix}
        showIds={showIds}
        takenIds={[...imageRows, ...charted].map((i) => i.installation_id)}
      />
      <BaseImagesEditor
        variant="service"
        installations={imageRows}
        onChange={(next) => onChange([...tools, ...next, ...charted])}
        pathPrefix={pathPrefix}
        showIds={showIds}
      />
    </>
  )
}
