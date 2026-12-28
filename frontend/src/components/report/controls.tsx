import { ChevronDownIcon, ChevronRightIcon, InfoIcon, LayersIcon } from 'lucide-react'
import { Link } from 'react-router'

import type { Page, SnapshotTeam } from '@/api/types'
import { Button } from '@/components/ui/button'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { CellTip } from '@/components/page/CellTip'
import { prioritiesHref } from '@/lib/routes'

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

/** "×N" for one row standing for N instances that share a software set (M24). */
export function SharedSetTag({ count, text }: { count: number; text: string }) {
  return (
    <CellTip
      inline
      text={text}
      help={TOOLTIPS.sharedProfile.help}
      className="inline-flex shrink-0 items-center gap-1 rounded-sm border border-border-strong px-1.5 font-mono text-xs text-text-muted"
    >
      <LayersIcon className="size-3" aria-hidden />×{count}
    </CellTip>
  )
}

/**
 * D-47, D-51, D-53: a list page's way to Where to focus on Priorities, with the records
 * the backend counted (any Where to focus rule, D-58) for the same team. Hidden when 0.
 */
export function FocusCounts({ focus, team_id }: { focus: number; team_id: string }) {
  if (focus === 0) return null
  return (
    <p className="flex items-center gap-1 text-xs">
      <Link className="hover:underline" to={prioritiesHref(team_id)}>
        <span className="font-mono tabular-nums">{focus}</span> {focus === 1 ? 'record' : 'records'} to focus on
      </Link>
      <Tooltip>
        <TooltipTrigger
          render={<span />}
          className="inline-flex cursor-help"
          aria-label={`About these counts: ${TOOLTIPS.focusCounts.text}`}
          tabIndex={0}
        >
          <InfoIcon aria-hidden className="size-3 text-text-muted" />
        </TooltipTrigger>
        <TooltipContent className="max-w-sm">{TOOLTIPS.focusCounts.text}</TooltipContent>
      </Tooltip>
    </p>
  )
}
