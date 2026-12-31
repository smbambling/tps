import { HashIcon } from 'lucide-react'

import type { BuildBase, EvaluatedBaseImage } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { imageName } from '@/lib/installations'

import { NoLongerRebuiltTag, RebuiltTag, VersionCell } from './badges'
import { TOOLTIPS } from './tooltips'

/** D-73: a build's reference row name (`python`; its tag sits in the Version column); the hover
 * gives the full reference. D-74: a set's container is named first (`irrd`), its image after it
 * in muted text. */
export function BaseImageName({ image }: { image: EvaluatedBaseImage }) {
  // D-76 (M62): a chart's image is named as in its chart version (`nginx`), the image after it.
  const named = image.container ?? image.chart_image ?? null
  const text = image.container
    ? `Container ${image.container} runs ${image.full_reference}`
    : image.chart_image
      ? `The chart's ${image.chart_image} runs ${image.full_reference}`
      : image.full_reference
  // The image's name once when the container or chart key repeats it (`nginx`, not `nginx nginx`).
  const short = imageName(image)
  const extra = named && short.split('/').pop() !== named ? short : null
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <CellTip inline text={text} help={TOOLTIPS.baseImage.help}>
        {named ? (
          <span>
            <span className="font-mono">{named}</span>
            {extra && <span className="text-text-muted"> {extra}</span>}
          </span>
        ) : (
          <span>{short}</span>
        )}
        {/* Its kind beside the name, as a chart row's "chart". */}
        <span className="ml-1 text-xs text-text-muted group-data-[fit]/table:sr-only">image</span>
      </CellTip>
      {image.chart_override && (
        <CellTip inline text={TOOLTIPS.chartOwnBuild.text} help={TOOLTIPS.chartOwnBuild.help}>
          <span className="shrink-0 rounded-md border px-1.5 text-xs text-text-muted">own build</span>
        </CellTip>
      )}
    </span>
  )
}

/** A reference row's Version cell (D-72): the tag with the newest tag in its line as the
 * arrow (to the registry's tags page), the newest line in grey parentheses, "Tags not checked"
 * when the registry wasn't compared, "Rebuilt" when the recorded digest is out of date, and
 * "No longer rebuilt" when the official-images list dropped the tag (M51b). D-86: a copy of a
 * repeated tag adds its short digest (`@ sha256:aaa1…`) from the backend's `build_label`. */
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
    | 'newer_line_update'
  > &
    Partial<Pick<EvaluatedBaseImage | BuildBase, 'ships' | 'distro_note' | 'distro_note_hover'>> &
    Partial<
      Pick<
        EvaluatedBaseImage,
        'update_basis' | 'chart_version' | 'provenance' | 'stale' | 'owner_chart_installation_id' | 'build_label'
      >
    >
  copy?: boolean
}) {
  // M56 (D-73): a build a chart deploys compares with the chart's newest version (D-34).
  const chart = image.update_basis === 'chart'
  // D-78: a custom chart's image compares with its own registry tags, as a container's does.
  const customChart = !chart && !!image.owner_chart_installation_id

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
          newer_line_update: image.newer_line_update,
          release_provider: image.tag_provider,
          version_complete: true,
          currency_band: image.currency_band,
          // D-73: a custom image's tags are the team's, never a registry's.
          currency_note: [
            image.currency_note,
            image.image_source === 'custom'
              ? null
              : chart
                ? TOOLTIPS.chartBuild.text
                : customChart
                  ? TOOLTIPS.customChartImage.text
                  : TOOLTIPS.imageTag.text,
          ]
            .filter(Boolean)
            .join('\n'),
          tags_not_checked: image.tags_not_checked,
          ships: image.ships ?? null,
          distro_note: image.distro_note ?? null,
          distro_note_hover: image.distro_note_hover ?? null,
          update_basis: image.update_basis ?? 'upstream',
          chart_version: image.chart_version ?? null,
          provenance: image.provenance ?? undefined,
          evidence_validity: image.stale ? 'stale-chart-context' : undefined,
        }}
      />
      {/* D-86: one copy of a tag the image records more than once, by its digest. */}
      {image.build_label && (
        <CellTip inline text={`${image.build_label}. ${TOOLTIPS.buildCopy.text}`} help={TOOLTIPS.buildCopy.help}>
          <span className="inline-flex shrink-0 items-center font-mono text-xs text-text-muted">
            {/* Fit step 3: a digest icon in place of the short digest, which stays in the hover. */}
            <HashIcon aria-hidden className="hidden size-3 group-data-[fit-icons]/table:inline" />
            <span className="group-data-[fit-icons]/table:sr-only">
              {image.build_label.slice(image.tag.length).trim()}
            </span>
          </span>
        </CellTip>
      )}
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

/** The rollup's hover note on a reference row's Support ends. */
export const BASE_IMAGE_NOTE = TOOLTIPS.baseImage.text
