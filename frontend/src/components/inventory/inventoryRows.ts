import { useLabels, usePlatforms, useServices, useTeams } from '@/api/queries'
import { readStored } from '@/hooks/usePreservedViewState'

/**
 * The Inventory lists as filtered by its search (plain text match). Shared by the
 * Inventory page and the editors' Previous / Next, so both follow the same order.
 */
export function useInventoryRows(q?: string) {
  const platforms = usePlatforms()
  const services = useServices()
  const teams = useTeams()
  const { label } = useLabels()
  const search = (q ?? readStored('inventory').q ?? '').trim().toLowerCase()
  const teamName = (id: string) => teams.data?.find((t) => t.team_id === id)?.display_name ?? 'Unassigned'
  const match = (...values: string[]) => !search || values.some((v) => v.toLowerCase().includes(search))
  const platformRows = (platforms.data ?? []).filter((p) =>
    match(p.display_name, p.platform_id, teamName(p.team_id), label('PlatformCategory', p.category)),
  )
  const serviceRows = (services.data ?? []).filter((s) =>
    match(s.display_name, s.service_id, teamName(s.team_id), ...s.instances.map((i) => i.display_name)),
  )
  return { platforms, services, teamName, platformRows, serviceRows }
}
