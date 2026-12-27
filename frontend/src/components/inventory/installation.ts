import type { SoftwareInstallation } from '@/api/types'

import { EMPTY_ASSESSMENT } from './marks'

/** `base`, or `base-2`, `base-3`, … when another entry already uses it. */
export function freeId(base: string, taken: Iterable<string>): string {
  const used = new Set(taken)
  if (!used.has(base)) return base
  let n = 2
  while (used.has(`${base}-${n}`)) n++
  return `${base}-${n}`
}

/** True while an installation's ID is still the default made from its product. */
export function isDefaultId(installationId: string, productId: string): boolean {
  if (installationId === productId) return true
  const rest = installationId.startsWith(`${productId}-`) ? installationId.slice(productId.length + 1) : ''
  return /^\d+$/.test(rest)
}

/**
 * A blank manual installation; its ID defaults to the product ID. With no product yet
 * ('' = "Choose a product") the ID stays empty until one is chosen.
 */
export function newInstallation(productId: string, taken: Iterable<string> = []): SoftwareInstallation {
  return {
    installation_id: productId ? freeId(productId, taken) : '',
    product_id: productId,
    recorded_version: null,
    provenance: 'manual',
    evidence_validity: 'unverified',
    owner_chart_installation_id: null,
    is_os_layer: false,
    recorded_lifecycle_phase: null,
    runtime_dependencies: [],
    assessment: { ...EMPTY_ASSESSMENT },
  }
}
