import type { EvaluatedBaseImage } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { imageName } from '@/lib/installations'

import { VersionCell } from './badges'
import { TOOLTIPS } from './tooltips'

/** D-65: a base image reference row's name (`python`; its tag sits in the Version column), a
 * "build stage" tag on a build stage and its stage name; the hover gives the full reference. */
export function BaseImageName({ image }: { image: EvaluatedBaseImage }) {
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <CellTip inline text={image.full_reference} help={TOOLTIPS.baseImage.help}>
        <span>{imageName(image)}</span>
      </CellTip>
      {image.role === 'build' && <BuildStageTag />}
      {image.stage_name && <span className="font-mono text-xs text-text-muted">{image.stage_name}</span>}
    </span>
  )
}

/** A reference row's Version cell: the tag, with no update of its own (its contents have them). */
export function ImageTagCell({ image }: { image: EvaluatedBaseImage }) {
  return (
    <VersionCell
      inst={{ recorded_version: image.tag, update_to: null, version_complete: true, currency_note: TOOLTIPS.imageTag.text }}
    />
  )
}

/** D-65: a build stage's tag (its findings count like the final stage's). */
export function BuildStageTag() {
  return <span className="shrink-0 rounded-md border px-1.5 text-xs text-text-muted">build stage</span>
}

/** The rollup's hover note on a reference row's Support ends. */
export const BASE_IMAGE_NOTE = TOOLTIPS.baseImage.text
