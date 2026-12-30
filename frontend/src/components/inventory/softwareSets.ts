import type { ComponentProfile, ServiceDraft, ServiceInstance } from '@/api/types'

import { freeId } from './installation'

/**
 * Software sets (component profiles) as the Software step shows them: one block per set,
 * listing the instances that use it. Instances that run the same software share a block;
 * "Runs different versions" splits one out with a copy, "Same software as" merges it back.
 * Plain draft reshaping only: no policy.
 */
export interface SetBlock {
  profile: ComponentProfile | undefined
  /** Index into draft.component_profiles, or -1 when the instance's set is missing. */
  profileIdx: number
  users: { instance: ServiceInstance; idx: number }[]
}

export function setBlocks(draft: ServiceDraft): SetBlock[] {
  const blocks: SetBlock[] = []
  draft.instances.forEach((instance, idx) => {
    const profileIdx = draft.component_profiles.findIndex((p) => p.profile_id === instance.component_profile_id)
    const block =
      profileIdx >= 0
        ? blocks.find((b) => b.profileIdx === profileIdx)
        : undefined
    if (block) block.users.push({ instance, idx })
    else
      blocks.push({ profile: draft.component_profiles[profileIdx], profileIdx, users: [{ instance, idx }] })
  })
  return blocks
}

const names = (users: ServiceInstance[]) => users.map((u) => u.display_name || u.instance_id).join(', ')

/** The name a set gets from the instances that use it. */
export const autoSetName = (users: ServiceInstance[]) => `${names(users)} software`

/** Block heading: "all instances" when one set covers every instance. */
export function blockTitle(block: SetBlock, total: number): string {
  if (block.users.length > 1 && block.users.length === total) return 'Software on all instances'
  return `Software on ${names(block.users.map((u) => u.instance))}`
}

const usersOf = (d: ServiceDraft, profileId: string) => d.instances.filter((i) => i.component_profile_id === profileId)

/**
 * Rename sets whose name is still automatic (or the first set's "Default") after their
 * instances change (added, renamed, split off or merged). A name typed by hand is kept.
 */
export function syncSetNames(before: ServiceDraft, after: ServiceDraft): ServiceDraft {
  return {
    ...after,
    component_profiles: after.component_profiles.map((p) => {
      const was = usersOf(before, p.profile_id)
      const auto = p.display_name === 'Default' || p.display_name === '' || (was.length > 0 && p.display_name === autoSetName(was))
      const now = usersOf(after, p.profile_id)
      return auto && now.length > 0 ? { ...p, display_name: autoSetName(now) } : p
    }),
  }
}

/**
 * Give instance `idx` its own set, starting as a copy of its current set: software and
 * Helm charts (D-42). Copied charts get new IDs (unique across the draft) and the copied
 * chart software points at them.
 */
export function splitInstance(draft: ServiceDraft, idx: number, suggestedId: string): ServiceDraft {
  const inst = draft.instances[idx]
  const from = draft.component_profiles.find((p) => p.profile_id === inst.component_profile_id)
  const profile_id = freeId(
    suggestedId,
    draft.component_profiles.map((p) => p.profile_id),
  )
  const takenCharts = draft.component_profiles.flatMap((p) => p.chart_installations.map((c) => c.chart_installation_id))
  const chartMap = new Map<string, string>()
  const charts = (from?.chart_installations ?? []).map((c) => {
    const id = freeId(`${c.chart_installation_id}-${inst.instance_id}`, [...takenCharts, ...chartMap.values()])
    chartMap.set(c.chart_installation_id, id)
    return { ...structuredClone(c), chart_installation_id: id }
  })
  const copy: ComponentProfile = {
    profile_id,
    display_name: autoSetName([inst]),
    installations: structuredClone(from?.installations ?? []).map((i) =>
      i.owner_chart_installation_id && chartMap.has(i.owner_chart_installation_id)
        ? { ...i, owner_chart_installation_id: chartMap.get(i.owner_chart_installation_id)! }
        : i,
    ),
    chart_installations: charts,
    // D-74: the copy runs the same containers and default builds.
    containers: structuredClone(from?.containers ?? []),
  }
  const next: ServiceDraft = {
    ...draft,
    component_profiles: [...draft.component_profiles, copy],
    instances: draft.instances.map((i, n) => (n === idx ? { ...i, component_profile_id: profile_id } : i)),
  }
  return syncSetNames(draft, next)
}

/** The set instance `idx` would leave behind with nobody using it (its content is dropped on merge). */
export function orphanedBy(draft: ServiceDraft, idx: number): ComponentProfile | undefined {
  const pid = draft.instances[idx]?.component_profile_id
  if (draft.instances.some((i, n) => n !== idx && i.component_profile_id === pid)) return undefined
  return draft.component_profiles.find((p) => p.profile_id === pid)
}

/**
 * Move instance `idx` onto another set ("Same software as"): it then runs that set's
 * software and Helm charts. A set nobody uses any more is removed.
 */
export function mergeInstance(draft: ServiceDraft, idx: number, targetProfileId: string): ServiceDraft {
  if (draft.instances[idx].component_profile_id === targetProfileId) return draft
  // D-74: its own builds are tags of its old set's containers' images: it keeps those for a
  // container of the same name and image in the new set, and drops the rest.
  const images = (pid: string) =>
    new Map(
      (draft.component_profiles.find((p) => p.profile_id === pid)?.containers ?? []).map((c) => [c.name, c.image.product_id]),
    )
  const was = images(draft.instances[idx].component_profile_id)
  const now = images(targetProfileId)
  const instances = draft.instances.map((i, n) =>
    n === idx
      ? {
          ...i,
          component_profile_id: targetProfileId,
          container_builds: Object.fromEntries(
            Object.entries(i.container_builds ?? {}).filter(([name]) => was.get(name) !== undefined && was.get(name) === now.get(name)),
          ),
        }
      : i,
  )
  const next: ServiceDraft = {
    ...draft,
    instances,
    component_profiles: draft.component_profiles.filter((p) =>
      instances.some((i) => i.component_profile_id === p.profile_id),
    ),
  }
  return syncSetNames(draft, next)
}
