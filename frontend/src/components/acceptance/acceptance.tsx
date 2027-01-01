import { Link } from 'react-router'

import type { AcceptanceState, RowAcceptance } from '@/api/types'
import { StatusIcon } from '@/components/report/Status'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { rowAcceptanceHover, stateWord } from '@/lib/acceptances'
import { acceptanceHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

// Risk acceptance (D-96): every state, date, count and sentence here is the backend's
// (domain/acceptances.py); these only lay them out. An acceptance never changes a row.

/**
 * Where to focus (D-96): "Accepted until 2027-06-30", or "Acceptance ended 2027-06-30" in the
 * warning tone with the triangle (never colour alone). A link to the editor; the hover names it.
 */
export function AcceptanceChip({ acceptance: a }: { acceptance: RowAcceptance }) {
  const ended = a.state === 'ended'
  const hover = rowAcceptanceHover(a)
  return (
    <Tooltip>
      <TooltipTrigger
        render={<Link to={acceptanceHref(a.acceptance_id)} />}
        aria-label={`${a.text}. ${hover}`}
        className={cn(
          // Wraps between words in a narrow Support cell rather than being cut (M85 review, 1024).
          'inline-flex max-w-full items-start gap-1 rounded-[6px] border px-1.5 py-0.5 text-xs hover:bg-surface-muted',
          ended ? 'border-warning bg-warning-subtle font-medium text-warning' : 'border-border-strong text-text-muted',
        )}
      >
        {ended && <StatusIcon tone="warning" className="mt-0.5" />}
        <AcceptanceText text={a.text} />
      </TooltipTrigger>
      <TooltipContent className="max-w-sm [overflow-wrap:anywhere]">{hover}</TooltipContent>
    </Tooltip>
  )
}

/** The backend's "Accepted until 2027-06-30" with its date in mono. */
export function AcceptanceText({ text }: { text: string }) {
  const m = /^(.*?)(\d{4}-\d{2}-\d{2})$/.exec(text)
  if (!m) return <span>{text}</span>
  return (
    <span>
      {m[1]}
      <span className="font-mono whitespace-nowrap tabular-nums">{m[2]}</span>
    </span>
  )
}

/** The state word: Ended in the warning tone with the triangle; Active plain; Closed muted. */
export function AcceptanceStateText({ state }: { state: AcceptanceState }) {
  if (state === 'ended')
    return (
      <span className="inline-flex items-center gap-1 font-medium text-warning">
        <StatusIcon tone="warning" />
        Ended
      </span>
    )
  return <span className={state === 'closed' ? 'text-text-muted' : undefined}>{stateWord(state)}</span>
}
