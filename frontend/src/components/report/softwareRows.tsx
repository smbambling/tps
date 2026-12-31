import { Fragment } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type { ImageContent, PackageType } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { productHref } from '@/lib/routes'

import { BandBadge, LifecycleBadge } from './badges'
import { KIND_LABELS } from './listState'
import { TOOLTIPS } from './tooltips'

/** D-81: a Software section's heading row, with the backend's count for the filtered list. */
export function SectionHeading({ kind, count, colSpan }: { kind: PackageType; count: number; colSpan: number }) {
  const name = KIND_LABELS[kind]
  return (
    <tr data-slot="table-section">
      <th
        scope="rowgroup"
        colSpan={colSpan}
        className="h-14 border-b border-border-strong px-3 pt-6 pb-2 text-left align-bottom text-base font-semibold whitespace-nowrap"
      >
        <span className="inline-flex items-baseline gap-2">
          {name}
          <CellTip inline text={`${count} ${count === 1 ? 'product' : 'products'}. ${TOOLTIPS.softwareSection.text}`}>
            <span className="font-mono text-[13px] font-normal tabular-nums text-text-muted">{count}</span>
          </CellTip>
        </span>
      </th>
    </tr>
  )
}

function label(c: ImageContent) {
  return c.version ? `${c.name} ${c.version}` : c.name
}

/** D-81: what an image's build holds ("Python 3.12.16, Debian 13"), from the backend. Each
 *  name links to its product page; its Lifecycle and Support ends are in the hover. */
export function ImageContents({ contents }: { contents: ImageContent[] }) {
  const { label: word } = useLabels()
  return (
    <span className="min-w-0 truncate" aria-label={`Inside: ${contents.map(label).join(', ')}`}>
      {contents.map((c, n) => (
        <Fragment key={c.installation_id}>
          {n > 0 && ', '}
          <Tooltip>
            <TooltipTrigger
              render={<Link to={productHref(c.product_id)} />}
              className="underline-offset-2 hover:underline focus-visible:underline"
              aria-label={`${label(c)}${c.is_os_layer ? ' (distro)' : ''}: ${word('LifecycleStatus', c.lifecycle_status)}, support ends ${word('SupportEndsBand', c.support_ends_band)}`}
            >
              {label(c)}
            </TooltipTrigger>
            <TooltipContent className="flex items-center gap-2">
              <LifecycleBadge status={c.lifecycle_status} />
              <BandBadge band={c.support_ends_band} />
            </TooltipContent>
          </Tooltip>
        </Fragment>
      ))}
    </span>
  )
}

/** D-81: a product's usage inside an image names the image, the instances in its hover. */
export function InImageChip({ reference, names }: { reference: string; names: string }) {
  return (
    <CellTip
      inline
      text={`In ${reference} on ${names}. ${TOOLTIPS.inImage.text}`}
      help={TOOLTIPS.inImage.help}
      className="inline-flex min-w-0 shrink items-center rounded-sm border border-border-strong px-1.5 font-mono text-xs text-text-muted"
    >
      <span className="truncate">in {reference}</span>
    </CellTip>
  )
}

/** D-81: after an image row's Lifecycle or Support ends badge, the content that sets it. */
export function SupportFrom({ from }: { from?: string | null }) {
  if (!from) return null
  return (
    <CellTip
      inline
      text={`From ${from}. ${TOOLTIPS.supportFrom.text}`}
      help={TOOLTIPS.supportFrom.help}
      className="min-w-0 truncate text-xs text-text-muted group-data-[fit]/table:sr-only"
    >
      from {from}
    </CellTip>
  )
}
