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
 * Instances grouped by software set, in page order. Layout only: the backend evaluates
 * each instance from its set alone, so instances sharing a set have identical rows and
 * statuses, and one list stands for all of them.
 */
export function groupBySoftwareSet<T extends Pick<EvaluatedInstance, 'component_profile_id'>>(instances: T[]): T[][] {
  const groups = new Map<string, T[]>()
  for (const i of instances) {
    const g = groups.get(i.component_profile_id)
    if (g) g.push(i)
    else groups.set(i.component_profile_id, [i])
  }
  return [...groups.values()]
}

export type InstallationEntry =
  | { type: 'base_image'; ref: EvaluatedBaseImage; depth: 0 }
  /** M55: a custom build's base, one level under the build's row and above its contents. */
  | { type: 'build_base'; base: BuildBase; ref: EvaluatedBaseImage; depth: 1 }
  | { type: 'installation'; inst: EvaluatedInstallation; depth: number }

/**
 * D-65: an image platform's rows: each base image reference row (the backend's order, final
 * stage first) followed by its contents one level under it, then the tools. Without base
 * images the installations are returned as they are. Layout only.
 */
export function withBaseImages(
  installations: EvaluatedInstallation[],
  baseImages: EvaluatedBaseImage[] = [],
): InstallationEntry[] {
  const depths = installationDepths(installations)
  const rows = installations.map((inst, n) => ({ inst, depth: depths[n] }))
  const out: InstallationEntry[] = []
  for (const ref of baseImages) {
    out.push({ type: 'base_image', ref, depth: 0 })
    if (ref.base) out.push({ type: 'build_base', base: ref.base, ref, depth: 1 })
    for (const r of rows)
      if (r.inst.image_installation_id === ref.installation_id)
        out.push({ type: 'installation', inst: r.inst, depth: r.depth + 1 })
  }
  const refs = new Set(baseImages.map((b) => b.installation_id))
  for (const r of rows)
    if (!refs.has(r.inst.image_installation_id ?? '')) out.push({ type: 'installation', ...r })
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
