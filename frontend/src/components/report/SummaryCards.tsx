import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type { SummaryCard, SummaryStatus, UpdateLine } from '@/api/types'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

import { AbbrText } from './Abbr'
import { InfoIcon } from 'lucide-react'

import { StatusIcon, type StatusTone } from './Status'
import { TipBody } from './TipBody'
import { TOOLTIPS } from './tooltips'

// Presentation only: the backend counts every card (domain/report.py summary_cards).
const TONE: Record<SummaryStatus, StatusTone> = {
  red: 'error',
  amber: 'warning',
  update: 'neutral',
  gray: 'neutral',
  green: 'success', // no card; the filter only (D-53)
  open: 'open', // no card; Risk by criticality's filter only (D-79)
}
const BAR: Record<SummaryStatus, string> = {
  red: 'bg-error',
  amber: 'bg-warning',
  update: 'bg-primary',
  gray: 'bg-neutral',
  green: 'bg-success',
  open: 'bg-neutral',
}

export function UpdateIcon() {
  return (
    <svg viewBox="0 0 12 12" aria-hidden className="size-3 shrink-0 text-primary" data-shape="arrow">
      <path d="M1 6h8M6 2.5 9.5 6 6 9.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  )
}

function behind(card: SummaryCard): string {
  if (card.count === 0) return 'None'
  return card.names.join(', ') + (card.more > 0 ? ` +${card.more}` : '')
}

function CardBody({ card }: { card: SummaryCard }) {
  const { label } = useLabels()
  const share = card.total > 0 ? Math.round((card.count / card.total) * 100) : 0
  return (
    <>
      <span className="flex items-center gap-1.5 text-xs font-medium text-text-muted">
        {card.status === 'update' ? <UpdateIcon /> : <StatusIcon tone={TONE[card.status]} />}
        <AbbrText text={label('SummaryStatus', card.status)} />
      </span>
      <span className="font-mono text-[26px] leading-8 font-medium text-text">{card.count}</span>
      <span className="w-full truncate text-xs text-text-muted" title={behind(card)}>
        {behind(card)}
      </span>
      <span className="mt-1 block h-1 w-full overflow-hidden rounded-sm bg-neutral-subtle" aria-hidden>
        <span className={cn('block h-full', BAR[card.status])} style={{ width: `${share}%` }} />
      </span>
    </>
  )
}

const CARD =
  'flex min-w-0 flex-col gap-0.5 rounded-lg border bg-surface p-3 text-left transition-colors hover:border-border-strong'

const LINES: UpdateLine[] = ['same_line', 'newer_line']
/** D-80: the breakdown's words; the short form fits a narrow card. */
const LINE_WORDS: Record<UpdateLine, { long: string; short: string }> = {
  same_line: { long: 'same release line', short: 'same line' },
  newer_line: { long: 'newer release line', short: 'newer line' },
}

function lineCount(card: SummaryCard, line: UpdateLine): number {
  return (line === 'same_line' ? card.same_line_count : card.newer_line_count) ?? 0
}

/**
 * D-80: Updates available's one extra line, "8 same release line, 6 newer release line"
 * (the backend's overlapping counts); each part filters the table to it.
 */
function UpdateBreakdown({
  card,
  of,
  active,
  onSelect,
}: {
  card: SummaryCard
  of: string
  active: UpdateLine | null
  onSelect?: (line: UpdateLine | null) => void
}) {
  const tip = TOOLTIPS.updateLines
  return (
    <span className="@container flex w-full min-w-0 items-center gap-1 text-xs text-text-muted">
      <span className="min-w-0">
        {LINES.map((line, n) => {
          const count = lineCount(card, line)
          const words = LINE_WORDS[line]
          const text = (
            <>
              <span className="font-mono tabular-nums">{count}</span>{' '}
              <span className="@[16rem]:hidden">{words.short}</span>
              <span className="hidden @[16rem]:inline">{words.long}</span>
            </>
          )
          const on = active === line
          return (
            <span key={line}>
              {n > 0 && ', '}
              {onSelect ? (
                <button
                  type="button"
                  className={cn(
                    'rounded-sm underline decoration-dotted underline-offset-4 hover:text-primary',
                    on && 'font-medium text-primary',
                  )}
                  aria-pressed={on}
                  aria-label={`${count} ${of} with an update in the ${words.long}. ${on ? 'Clear filter' : 'Show only these'}`}
                  onClick={() => onSelect(on ? null : line)}
                >
                  {text}
                </button>
              ) : (
                text
              )}
            </span>
          )
        })}
      </span>
      <Tooltip>
        <TooltipTrigger
          render={<span />}
          tabIndex={0}
          className="inline-flex shrink-0 cursor-help"
          aria-label={tip.text}
        >
          <InfoIcon aria-hidden className="size-3 text-text-muted" />
        </TooltipTrigger>
        <TooltipContent className="max-w-sm">
          <TipBody text={tip.text} help={tip.help} />
        </TooltipContent>
      </Tooltip>
    </span>
  )
}

/**
 * One row of up to four cards (DESIGN.md §5). With `onSelect`, a card toggles the table
 * filter below; with `href`, it links to the filtered table. D-80: Updates available adds
 * its breakdown, each part toggling the Updates filter (`onSelectLine`).
 */
export function SummaryCards({
  cards,
  active,
  onSelect,
  href,
  of,
  activeLine = null,
  onSelectLine,
}: {
  cards: SummaryCard[]
  active?: SummaryStatus | null
  onSelect?: (status: SummaryStatus | null) => void
  href?: (card: SummaryCard) => string
  /** What the cards count, for accessible names ("platforms"). */
  of: string
  activeLine?: UpdateLine | null
  onSelectLine?: (line: UpdateLine | null) => void
}) {
  const { label } = useLabels()
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="Summary">
      {cards.map((card) => {
        const name = `${label('SummaryStatus', card.status)}: ${card.count} of ${card.total} ${of}`
        const breakdown =
          card.status === 'update' && card.same_line_count != null && card.newer_line_count != null ? (
            <UpdateBreakdown card={card} of={of} active={activeLine} onSelect={onSelectLine} />
          ) : null
        if (href)
          return breakdown ? (
            <div key={card.status} className={cn(CARD, 'gap-0 p-0')}>
              <Link to={href(card)} className="flex min-w-0 flex-col gap-0.5 p-3 pb-0.5" aria-label={name}>
                <CardBody card={card} />
              </Link>
              <span className="px-3 pb-3">{breakdown}</span>
            </div>
          ) : (
            <Link key={card.status} to={href(card)} className={CARD} aria-label={name}>
              <CardBody card={card} />
            </Link>
          )
        const on = active === card.status
        const button = (
          <button
            key={card.status}
            type="button"
            className={cn(
              'flex min-w-0 flex-col gap-0.5 text-left',
              breakdown ? 'rounded-t-lg p-3 pb-0.5' : cn(CARD, on && 'border-primary bg-primary-subtle hover:border-primary'),
            )}
            aria-pressed={on}
            aria-label={`${name}. ${on ? 'Clear filter' : 'Show only these'}`}
            onClick={() => onSelect?.(on ? null : card.status)}
          >
            <CardBody card={card} />
          </button>
        )
        if (!breakdown) return button
        // A div holds the card's button and the breakdown's own buttons side by side
        // (never a button inside a button).
        return (
          <div
            key={card.status}
            className={cn(CARD, 'gap-0 p-0', on && 'border-primary bg-primary-subtle hover:border-primary')}
          >
            {button}
            <span className="px-3 pb-3">{breakdown}</span>
          </div>
        )
      })}
    </div>
  )
}
