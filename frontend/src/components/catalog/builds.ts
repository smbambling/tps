import type { DockerfileReference, ImageBuild } from '@/api/types'

export const BLANK_BUILD: ImageBuild = {
  tag: '',
  contents: [],
  base_build: null,
  added_software: [],
  build_stages: [],
  build_date: null,
  digest: null,
}

/** D-71 on a custom build: the final FROM line gives the base build, the others build stages. */
export function fromDockerfile(build: ImageBuild, picked: DockerfileReference[]): Partial<ImageBuild> {
  let base = build.base_build
  const stages = [...build.build_stages]
  for (const p of picked) {
    if (!p.product_id || !p.tag) continue
    const ref = { product_id: p.product_id, tag: p.tag }
    if (p.role === 'final') {
      base = ref
      continue
    }
    const at = p.existing_installation_id?.startsWith('stage-') ? Number(p.existing_installation_id.slice(6)) : -1
    if (at >= 0 && stages[at]) stages[at] = { build: ref, stage_name: p.stage_name }
    else stages.push({ build: ref, stage_name: p.stage_name })
  }
  return { base_build: base, build_stages: stages }
}

