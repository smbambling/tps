import { useLabels, usePlatforms, useServices, useTeams } from '@/api/queries'
import { readStored } from '@/hooks/usePreservedViewState'

export type InventoryView = {
  q: string
  /** Platform category filter ('' = any). */
  category: string
}

export const INVENTORY_VIEW: InventoryView = { q: '', category: '' }

/**
 * The Inventory lists as filtered by its search (plain text match) and platform category.
 * Shared by the Inventory page and the editors' Previous / Next, so both follow the same order.
 */
export function useInventoryRows(view?: InventoryView) {
  const platforms = usePlatforms()
  const services = useServices()
  const teams = useTeams()
  const { label } = useLabels()
  const stored = view ?? { ...INVENTORY_VIEW, ...(readStored('inventory') as Partial<InventoryView>) }
  const search = (stored.q ?? '').trim().toLowerCase()
  const teamName = (id: string) => teams.data?.find((t) => t.team_id === id)?.display_name ?? 'Unassigned'
  const match = (...values: string[]) => !search || values.some((v) => v.toLowerCase().includes(search))
  const searchedPlatforms = (platforms.data ?? []).filter((p) =>
    match(p.display_name, p.platform_id, teamName(p.team_id), label('PlatformCategory', p.category)),
  )
  const platformRows = searchedPlatforms.filter((p) => !stored.category || p.category === stored.category)
  const serviceRows = (services.data ?? []).filter((s) =>
    match(s.display_name, s.service_id, teamName(s.team_id), ...s.instances.map((i) => i.display_name)),
  )
  return { platforms, services, teamName, searchedPlatforms, platformRows, serviceRows }
}
