import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type { SummaryCard, SummaryStatus } from '@/api/types'
import { cn } from '@/lib/utils'

import { AbbrText } from './Abbr'
import { StatusIcon, type StatusTone } from './Status'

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

/**
 * One row of up to four cards (DESIGN.md §5). With `onSelect`, a card toggles the table
 * filter below; with `href`, it links to the filtered table.
 */
export function SummaryCards({
  cards,
  active,
  onSelect,
  href,
  of,
}: {
  cards: SummaryCard[]
  active?: SummaryStatus | null
  onSelect?: (status: SummaryStatus | null) => void
  href?: (card: SummaryCard) => string
  /** What the cards count, for accessible names ("platforms"). */
  of: string
}) {
  const { label } = useLabels()
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="Summary">
      {cards.map((card) => {
        const name = `${label('SummaryStatus', card.status)}: ${card.count} of ${card.total} ${of}`
        if (href)
          return (
            <Link key={card.status} to={href(card)} className={CARD} aria-label={name}>
              <CardBody card={card} />
            </Link>
          )
        const on = active === card.status
        return (
          <button
            key={card.status}
            type="button"
            className={cn(CARD, on && 'border-primary bg-primary-subtle hover:border-primary')}
            aria-pressed={on}
            aria-label={`${name}. ${on ? 'Clear filter' : 'Show only these'}`}
            onClick={() => onSelect?.(on ? null : card.status)}
          >
            <CardBody card={card} />
          </button>
        )
      })}
    </div>
  )
}
