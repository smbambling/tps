import type { BuildBase, EvaluatedBaseImage, EvaluatedInstallation } from '@/api/types'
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
export function ImageTagCell({
  image,
  copy = false,
}: {
  image: Pick<
    EvaluatedBaseImage | BuildBase,
    | 'tag'
    | 'update_to'
    | 'tags_url'
    | 'newer_line_tag'
    | 'tag_provider'
    | 'currency_band'
    | 'currency_note'
    | 'image_source'
    | 'tags_not_checked'
    | 'rebuilt'
    | 'no_longer_rebuilt'
  > &
    Partial<Pick<EvaluatedBaseImage, 'update_basis' | 'chart_version' | 'provenance' | 'stale'>>
  copy?: boolean
}) {
  // M56 (D-73): a build a chart deploys compares with the chart's newest version (D-34).
  const chart = image.update_basis === 'chart'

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
          // D-73: a custom image's tags are the team's, never a registry's.
          currency_note: [
            image.currency_note,
            image.image_source === 'custom' ? null : chart ? TOOLTIPS.chartBuild.text : TOOLTIPS.imageTag.text,
          ]
            .filter(Boolean)
            .join('\n'),
          tags_not_checked: image.tags_not_checked,
          update_basis: image.update_basis ?? 'upstream',
          chart_version: image.chart_version ?? null,
          provenance: image.provenance ?? undefined,
          evidence_validity: image.stale ? 'stale-chart-context' : undefined,
        }}
      />
      {image.rebuilt && <RebuiltTag />}
      {image.no_longer_rebuilt && <NoLongerRebuiltTag />}
    </span>
  )
}

/** M55 (D-73): the base under a custom build (`python`, the full reference in its hover) with a
 * "base" tag; its Version cell carries the base's own newer tag or build. */
export function BuildBaseName({ base }: { base: BuildBase }) {
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <CellTip inline text={`${base.reference}. ${TOOLTIPS.buildBase.text}`} help={TOOLTIPS.buildBase.help}>
        <span>{base.image_name}</span>
      </CellTip>
      <span className="shrink-0 rounded-md border px-1.5 text-xs text-text-muted">base</span>
    </span>
  )
}

/** D-73: a build content's origin beside its name: from the base build, or added by the team;
 * the hover names the build that records it. */
export function BuildOriginTag({ inst }: { inst: Pick<EvaluatedInstallation, 'build_origin' | 'from_build'> }) {
  if (!inst.build_origin) return null
  const added = inst.build_origin === 'added'
  return (
    <CellTip
      inline
      className="ml-1"
      text={`${added ? 'Added in' : 'From'} ${inst.from_build ?? 'the build'}. ${TOOLTIPS.buildOrigin.text}`}
      help={TOOLTIPS.buildOrigin.help}
    >
      <span className="text-xs text-text-muted">{added ? 'added' : 'from the base'}</span>
    </CellTip>
  )
}

/** D-65: a build stage's tag (its findings count like the final stage's). */
export function BuildStageTag() {
  return <span className="shrink-0 rounded-md border px-1.5 text-xs text-text-muted">build stage</span>
}

/** The rollup's hover note on a reference row's Support ends. */
export const BASE_IMAGE_NOTE = TOOLTIPS.baseImage.text
