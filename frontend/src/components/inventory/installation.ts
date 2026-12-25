import type { SoftwareInstallation } from '@/api/types'

import { EMPTY_ASSESSMENT } from './marks'

/** A blank manual installation of a product; its ID defaults to the product ID. */
export function newInstallation(productId: string): SoftwareInstallation {
  return {
    installation_id: productId,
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
