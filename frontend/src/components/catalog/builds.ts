import type { ChartVersion, DockerfileReference, ImageBuild, SoftwareProductDraft } from '@/api/types'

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


/** The value of the "New build…" / "New chart version…" option ending a select (D-76, M62). */
export const NEW_OPTION = '__new__'

/** The name builds are shown with: the repository's last part, else the product's name. */
export const imageShortName = (d: Pick<SoftwareProductDraft, 'image_repository' | 'display_name'>) =>
  d.image_repository?.trim().replace(/\/+$/, '').split('/').pop()?.split(':')[0] || d.display_name

export const BLANK_VERSION: ChartVersion = { version: '', images: [], release_date: null }
