import type { EvaluatedBaseImage } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'

import { TOOLTIPS } from './tooltips'

/** D-65: a base image reference row's name: `python:3.12.16-slim`, a "build stage" tag on a
 * build stage and its stage name; the hover gives the full reference and the rollup rule. */
export function BaseImageName({ image }: { image: EvaluatedBaseImage }) {
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <CellTip inline text={image.full_reference} help={TOOLTIPS.baseImage.help}>
        <span className="font-mono text-xs">{image.reference}</span>
      </CellTip>
      {image.role === 'build' && <BuildStageTag />}
      {image.stage_name && <span className="font-mono text-xs text-text-muted">{image.stage_name}</span>}
    </span>
  )
}

/** D-65: a build stage's tag (its findings count like the final stage's). */
export function BuildStageTag() {
  return <span className="shrink-0 rounded-md border px-1.5 text-xs text-text-muted">build stage</span>
}

/** The rollup's hover note on a reference row's Support ends. */
export const BASE_IMAGE_NOTE = TOOLTIPS.baseImage.text
