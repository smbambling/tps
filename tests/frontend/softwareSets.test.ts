import { expect, test } from 'vitest'

import type { ChartInstallation, ServiceDraft, SoftwareInstallation } from '@/api/types'
import { mergeInstance, orphanedBy, setBlocks, splitInstance } from '@/components/inventory/softwareSets'

const inst = (installation_id: string, owner: string | null = null): SoftwareInstallation =>
  ({ installation_id, product_id: installation_id, owner_chart_installation_id: owner }) as SoftwareInstallation
const chart = (id: string): ChartInstallation =>
  ({ chart_installation_id: id, product_id: 'ingress-nginx', chart_version: '4.4.4' }) as ChartInstallation

const DRAFT = {
  service_id: 's',
  display_name: 'S',
  component_profiles: [
    {
      profile_id: 'shared',
      display_name: 'A, B software',
      installations: [inst('irrd'), inst('nginx', 'ing')],
      chart_installations: [chart('ing')],
    },
  ],
  instances: [
    { instance_id: 'a', display_name: 'A', component_profile_id: 'shared' },
    { instance_id: 'b', display_name: 'B', component_profile_id: 'shared' },
  ],
} as unknown as ServiceDraft

test('splitting copies the set’s software and Helm charts; copied charts get new IDs and keep their software', () => {
  const d = splitInstance(DRAFT, 0, 'shared')
  const [shared, own] = d.component_profiles
  expect(own.profile_id).toBe('shared-2')
  expect(own.display_name).toBe('A software')
  expect(own.chart_installations.map((c) => c.chart_installation_id)).toEqual(['ing-a'])
  expect(own.installations.map((i) => [i.installation_id, i.owner_chart_installation_id])).toEqual([
    ['irrd', null],
    ['nginx', 'ing-a'],
  ])
  // The original keeps its chart and software untouched.
  expect(shared.chart_installations.map((c) => c.chart_installation_id)).toEqual(['ing'])
  expect(shared.installations.map((i) => i.owner_chart_installation_id)).toEqual([null, 'ing'])
  expect(shared.display_name).toBe('B software')
  expect(setBlocks(d).map((b) => b.users.map((u) => u.instance.instance_id))).toEqual([['a'], ['b']])
})

test('merging back takes the target’s software and charts and drops the empty set', () => {
  const split = splitInstance(DRAFT, 0, 'shared')
  expect(orphanedBy(split, 0)?.profile_id).toBe('shared-2')
  expect(orphanedBy(DRAFT, 0)).toBeUndefined()
  const d = mergeInstance(split, 0, 'shared')
  expect(d.component_profiles.map((p) => p.profile_id)).toEqual(['shared'])
  expect(d.component_profiles[0].display_name).toBe('A, B software')
  expect(d.component_profiles[0].chart_installations.map((c) => c.chart_installation_id)).toEqual(['ing'])
})

test('a name typed by hand is kept', () => {
  const named = { ...DRAFT, component_profiles: [{ ...DRAFT.component_profiles[0], display_name: 'Edge stack' }] }
  expect(splitInstance(named, 0, 'x').component_profiles[0].display_name).toBe('Edge stack')
})

test('D-74: instances of one set group only when the backend gives them one software group', async () => {
  const { groupBySoftwareSet } = await import('@/lib/installations')
  const i = (instance_id: string, software_group: string) => ({ instance_id, component_profile_id: 'irrd', software_group })
  const groups = groupBySoftwareSet([i('iad', 'irrd|irrd=a:1'), i('sea', 'irrd|irrd=a:2'), i('lab', 'irrd|irrd=a:1')])
  expect(groups.map((g) => g.map((x) => x.instance_id))).toEqual([['iad', 'lab'], ['sea']])
})
