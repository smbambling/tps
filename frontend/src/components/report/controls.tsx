import { ChevronDownIcon, ChevronRightIcon, InfoIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type { AttentionItem, Page, RecordKind, SnapshotTeam } from '@/api/types'
import { Button } from '@/components/ui/button'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { homeHref, itemHref } from '@/lib/routes'

import { ColumnHeader, BandIcon } from './badges'
import { TOOLTIPS } from './tooltips'

export function TeamFilter({
  teams,
  value,
  onChange,
}: {
  teams: SnapshotTeam[]
  value: string
  onChange: (team_id: string) => void
}) {
  return (
    <NativeSelect size="sm" aria-label="Team" value={value} onChange={(e) => onChange(e.target.value)}>
      <NativeSelectOption value="">All teams</NativeSelectOption>
      {teams.map((t) => (
        <NativeSelectOption key={t.team_id} value={t.team_id}>
          {t.display_name}
        </NativeSelectOption>
      ))}
    </NativeSelect>
  )
}

export function Pager({ page, onPage }: { page: Page; onPage: (n: number) => void }) {
  const pages = Math.max(1, Math.ceil(page.total / page.page_size))
  if (pages <= 1) return null
  return (
    <nav className="flex items-center justify-end gap-2 text-xs" aria-label="Pagination">
      <Button size="sm" variant="outline" disabled={page.page <= 1} onClick={() => onPage(page.page - 1)}>
        Previous
      </Button>
      <span>
        Page {page.page} of {pages}
      </span>
      <Button size="sm" variant="outline" disabled={page.page >= pages} onClick={() => onPage(page.page + 1)}>
        Next
      </Button>
    </nav>
  )
}

export function ExpandButton({ open, onToggle, label }: { open: boolean; onToggle: () => void; label: string }) {
  return (
    <button
      type="button"
      className="inline-flex size-5 items-center justify-center rounded hover:bg-surface-muted"
      aria-expanded={open}
      aria-label={`${open ? 'Collapse' : 'Expand'} ${label}`}
      onClick={onToggle}
    >
      {open ? <ChevronDownIcon className="size-4" /> : <ChevronRightIcon className="size-4" />}
    </button>
  )
}

/** Renders the backend's de-duplicated findings; never re-derives them. */
const ATTENTION_PAGE = 10

export function NeedsAttention({ items, count }: { items: AttentionItem[]; count: number }) {
  const { label } = useLabels()
  const [pageNo, setPageNo] = useState(1)
  const page = Math.min(pageNo, Math.max(1, Math.ceil(items.length / ATTENTION_PAGE)))
  const shown = items.slice((page - 1) * ATTENTION_PAGE, page * ATTENTION_PAGE)
  return (
    <section aria-labelledby="needs-attention" className="rounded-lg border p-3">
      <h2 id="needs-attention" className="mb-2 text-sm font-semibold">
        <ColumnHeader tip={TOOLTIPS.needsAttention}>Needs attention</ColumnHeader>
        <span className="ml-2 font-mono text-xs font-normal text-text-muted tabular-nums">{count}</span>
      </h2>
      {items.length === 0 ? (
        <p className="text-xs text-text-muted">Nothing needs attention.</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {shown.map((item) => (
            <li key={`${item.item_type}:${item.item_id}`} className="flex flex-wrap gap-x-3">
              <Link className="font-medium hover:underline" to={itemHref(item.item_type, item.item_id)}>
                {item.display_name}
              </Link>
              {item.findings.map((f) => (
                <span key={f.installation_id} className="inline-flex items-center gap-1 text-xs">
                  <BandIcon band={f.support_ends_band} />
                  {f.product_display_name} {f.recorded_version}: {label('FindingCode', f.code)}
                  {f.support_end_date && (
                    <span className="tabular-nums text-text-muted">({f.support_end_date})</span>
                  )}
                  {f.instance_ids.length > 0 && (
                    <span className="text-text-muted">· {f.instance_ids.join(', ')}</span>
                  )}
                  {f.installation_count > 1 && (
                    <span className="text-text-muted">· {f.installation_count} installations</span>
                  )}
                </span>
              ))}
            </li>
          ))}
        </ul>
      )}
      <Pager page={{ page, page_size: ATTENTION_PAGE, total: items.length }} onPage={setPageNo} />
    </section>
  )
}

/**
 * D-41: Overview's way back to Home's lists, with the counts the backend computed for
 * the same team and kind. Hidden when both are 0.
 */
export function HomeCounts({
  findings,
  focus,
  team_id,
  kind,
}: {
  findings: number
  focus: number
  team_id: string
  kind: RecordKind | ''
}) {
  if (findings === 0 && focus === 0) return null
  return (
    <p className="flex items-center gap-1 text-xs">
      <Link className="hover:underline" to={homeHref(team_id, kind)}>
        <span className="font-mono tabular-nums">{findings}</span> {findings === 1 ? 'finding' : 'findings'},{' '}
        <span className="font-mono tabular-nums">{focus}</span> {focus === 1 ? 'focus suggestion' : 'focus suggestions'} on
        Home
      </Link>
      <Tooltip>
        <TooltipTrigger
          render={<span />}
          className="inline-flex cursor-help"
          aria-label={`About these counts: ${TOOLTIPS.homeCounts}`}
          tabIndex={0}
        >
          <InfoIcon aria-hidden className="size-3 text-text-muted" />
        </TooltipTrigger>
        <TooltipContent className="max-w-sm">{TOOLTIPS.homeCounts}</TooltipContent>
      </Tooltip>
    </p>
  )
}
