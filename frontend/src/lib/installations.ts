import type { EvaluatedInstallation } from '@/api/types'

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
