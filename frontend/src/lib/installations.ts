import type { BuildBase, EvaluatedBaseImage, EvaluatedInstallation, EvaluatedInstance } from '@/api/types'

/**
 * Nesting depth of each row in a list the backend already ordered (M23): a chart's
 * components sit one level under the chart row before them, a runtime dependency one
 * level under its parent. Layout only; the order and every value stay the backend's.
 */
export function installationDepths(rows: EvaluatedInstallation[]): number[] {
  const charts = new Set<string>()
  const depthOf = new Map<string, number>()
  return rows.map((i) => {
    let d = 0
    if (i.kind === 'chart') charts.add(i.installation_id)
    else if (i.kind === 'runtime_dependency') d = (depthOf.get(i.parent_installation_id ?? '') ?? 0) + 1
    else if (i.owner_chart_installation_id && charts.has(i.owner_chart_installation_id)) d = 1
    if (i.kind !== 'runtime_dependency') depthOf.set(i.installation_id, d)
    return d
  })
}

/**
 * Instances grouped by the backend's `software_group` (D-74: one software set and the same
 * builds), in page order. Layout only: instances in one group have identical rows and
 * statuses, so one list stands for all of them.
 */
export function groupBySoftwareSet<T extends Pick<EvaluatedInstance, 'component_profile_id' | 'software_group'>>(
  instances: T[],
): T[][] {
  const groups = new Map<string, T[]>()
  for (const i of instances) {
    const key = i.software_group || i.component_profile_id
    const g = groups.get(key)
    if (g) g.push(i)
    else groups.set(key, [i])
  }
  return [...groups.values()]
}

export type InstallationEntry =
  | { type: 'base_image'; ref: EvaluatedBaseImage; depth: number }
  /** M55: a custom build's base, one level under the build's row and above its contents. */
  | { type: 'build_base'; base: BuildBase; ref: EvaluatedBaseImage; depth: number }
  | { type: 'installation'; inst: EvaluatedInstallation; depth: number }

/**
 * D-73: an instance's rows: the build's reference row (the backend's order) followed by its
 * contents one level under it, then the other software. Without builds the installations
 * are returned as they are. M56 (D-73): a build a chart deploys
 * sits in its chart, right after the chart's row and its plain components. Layout only.
 */
export function withBaseImages(
  installations: EvaluatedInstallation[],
  baseImages: EvaluatedBaseImage[] = [],
): InstallationEntry[] {
  const depths = installationDepths(installations)
  const rows = installations.map((inst, n) => ({ inst, depth: depths[n] }))
  const image = (ref: EvaluatedBaseImage, depth: number): InstallationEntry[] => [
    { type: 'base_image', ref, depth },
    ...(ref.base ? [{ type: 'build_base' as const, base: ref.base, ref, depth: depth + 1 }] : []),
    ...rows
      .filter((r) => r.inst.image_installation_id === ref.installation_id)
      .map((r) => ({ type: 'installation' as const, inst: r.inst, depth: depth + 1 })),
  ]
  const charted = new Map<string, EvaluatedBaseImage[]>()
  for (const ref of baseImages)
    if (ref.owner_chart_installation_id)
      charted.set(ref.owner_chart_installation_id, [...(charted.get(ref.owner_chart_installation_id) ?? []), ref])
  const out: InstallationEntry[] = []
  for (const ref of baseImages) if (!ref.owner_chart_installation_id) out.push(...image(ref, 0))
  const refs = new Set(baseImages.map((b) => b.installation_id))
  const loose = rows.filter((r) => !refs.has(r.inst.image_installation_id ?? ''))
  // A chart's builds follow the chart's own row and its plain components (with their runtimes).
  let current: string | null = null
  const flush = () => {
    if (current) for (const ref of charted.get(current) ?? []) out.push(...image(ref, 1))
    if (current) charted.delete(current)
  }
  for (const r of loose) {
    if (r.inst.kind === 'chart') {
      flush()
      current = r.inst.installation_id
    } else if (r.inst.kind !== 'runtime_dependency' && r.inst.owner_chart_installation_id !== current) {
      flush()
      current = null
    }
    out.push({ type: 'installation', ...r })
  }
  flush()
  for (const left of charted.values()) for (const ref of left) out.push(...image(ref, 0))
  return out
}

/** A base image's name without its tag (`python`), from the backend's `reference`. */
export function imageName(image: Pick<EvaluatedBaseImage, 'reference' | 'tag'>): string {
  const suffix = `:${image.tag}`
  return image.reference.endsWith(suffix) ? image.reference.slice(0, -suffix.length) : image.reference
}

/** M55: the image a content's "comes with the image" hover names: the build's base when the
 * backend says its update comes through the base, else the build itself. Selection only. */
export function contentImage(
  inst: Pick<EvaluatedInstallation, 'through_base'>,
  image: EvaluatedBaseImage | undefined,
): Pick<EvaluatedBaseImage, 'update_to' | 'tags_url' | 'reference' | 'tag'> | undefined {
  return inst.through_base && image?.base ? image.base : image
}
