import type { EvaluatedBaseImage } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { imageName } from '@/lib/installations'

import { NoLongerRebuiltTag, RebuiltTag, VersionCell } from './badges'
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

/** A reference row's Version cell (D-72): the tag with the newest tag in its line as the
 * arrow (to the registry's tags page), the newest line in grey parentheses, "Tags not checked"
 * when the registry wasn't compared, "Rebuilt" when the recorded digest is out of date, and
 * "No longer rebuilt" when the official-images list dropped the tag (M51b). */
export function ImageTagCell({ image, copy = false }: { image: EvaluatedBaseImage; copy?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <VersionCell
        copy={copy}
        inst={{
          kind: 'base_image',
          recorded_version: image.tag,
          update_to: image.update_to,
          update_to_url: image.update_to ? image.tags_url : null,
          newer_line_release: image.newer_line_tag,
          release_provider: image.tag_provider,
          version_complete: true,
          currency_band: image.currency_band,
          currency_note: [image.currency_note, TOOLTIPS.imageTag.text].filter(Boolean).join('\n'),
          tags_not_checked: image.tags_not_checked,
        }}
      />
      {image.rebuilt && <RebuiltTag />}
      {image.no_longer_rebuilt && <NoLongerRebuiltTag />}
    </span>
  )
}

/** D-65: a build stage's tag (its findings count like the final stage's). */
export function BuildStageTag() {
  return <span className="shrink-0 rounded-md border px-1.5 text-xs text-text-muted">build stage</span>
}

/** The rollup's hover note on a reference row's Support ends. */
export const BASE_IMAGE_NOTE = TOOLTIPS.baseImage.text
