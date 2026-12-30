import { suggestId } from '@/api/queries'
import type { CatalogBuild, ChartInstallation, ServiceDraft, ServiceInstance, SetContainer } from '@/api/types'

// New rows for a software set's sections (D-77: shared by each section's Add and the empty set's chooser).

/** A new container on the first catalog build, named after its image (M59). */
export function firstContainer(builds: CatalogBuild[]): SetContainer | null {
  const first = builds[0]
  return first ? { name: first.image_name, image: { product_id: first.product_id, tag: first.tag } } : null
}

/**
 * D-74 (M60): ticked compose services add a container or update the one of that name; a
 * container moved to another image drops the instances' own builds for it.
 */
export function composeInto(
  containers: SetContainer[],
  instances: { instance: ServiceInstance; idx: number }[],
  read: SetContainer[],
): { containers: SetContainer[]; builds: Map<number, Record<string, string>> } {
  let next = [...containers]
  const changed = new Map<number, Record<string, string>>()
  for (const r of read) {
    const at = next.findIndex((c) => c.name === r.name)
    if (at < 0) {
      next = [...next, r]
      continue
    }
    if (next[at].image.product_id !== r.image.product_id) {
      for (const { instance, idx } of instances) {
        const own = changed.get(idx) ?? instance.container_builds ?? {}
        if (!(r.name in own)) continue
        const { [r.name]: _drop, ...rest } = own
        changed.set(idx, rest)
      }
    }
    next = next.map((c, i) => (i === at ? r : c))
  }
  return { containers: next, builds: changed }
}

/** A new chart release on the catalog's first chart, its ID suggested from the service (M61). */
export async function newChartInstallation(
  draft: ServiceDraft,
  charts: { product_id: string; chart_name?: string | null }[],
): Promise<ChartInstallation> {
  const first = charts[0]
  const base = `${draft.service_id || draft.display_name} ${first?.chart_name ?? 'chart'}`
  const id = await suggestId('chart_installation', base).then(
    (r) => r.id,
    () => '',
  )
  return {
    chart_installation_id: id,
    product_id: first?.product_id ?? '',
    chart_version: '',
    release_name: first?.chart_name ?? '',
    namespace: '',
    repo_url_override: null,
    image_builds: {},
  }
}

