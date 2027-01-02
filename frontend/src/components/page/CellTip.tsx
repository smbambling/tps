import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router'

import { TipBody } from '@/components/report/TipBody'
import type { HelpSection } from '@/components/report/tooltips'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

/**
 * Text whose full wording is a focusable tooltip (DESIGN §4: never a bare `title`).
 * By default a one-line cell that truncates; pass `inline` for a label or badge that
 * keeps its own layout.
 */
export function CellTip({
  text,
  children,
  className,
  inline = false,
  help,
}: {
  text: string
  /** D-49: the help page section with the rest, linked below the text. */
  help?: HelpSection
  children: ReactNode
  className?: string
  inline?: boolean
}) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<span tabIndex={0} />}
        className={cn(inline ? 'cursor-help' : 'block min-w-0 truncate', className)}
        aria-label={text}
      >
        {children}
      </TooltipTrigger>
      <TooltipContent className="max-w-sm [overflow-wrap:anywhere]">
        <TipBody text={text} help={help} />
      </TooltipContent>
    </Tooltip>
  )
}

/**
 * A record name that links to its page and truncates past `max-w-[32ch]` in a table
 * (DESIGN §4: long names truncated with a tooltip). The full name is the link's own
 * text, and a tooltip on hover or focus once it is cut.
 */
export function NameLink({
  to,
  children,
  className,
  hint,
}: {
  to: string
  children: string
  className?: string
  /** A short fact for the hover ("Criticality: High"), shown whether or not the name is cut. */
  hint?: string
}) {
  const ref = useRef<HTMLAnchorElement>(null)
  const [cut, setCut] = useState(false)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const check = () => setCut(el.scrollWidth > el.clientWidth + 1)
    check()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(check)
    ro.observe(el)
    return () => ro.disconnect()
  }, [children])
  const cls = cn('block max-w-[32ch] truncate hover:underline', className)
  if (!cut && !hint)
    return (
      <Link ref={ref} to={to} className={cls}>
        {children}
      </Link>
    )
  return (
    <Tooltip>
      <TooltipTrigger render={<Link ref={ref} to={to} />} className={cls}>
        {children}
      </TooltipTrigger>
      <TooltipContent className="max-w-sm [overflow-wrap:anywhere]">
        {hint ? (cut ? `${children}. ${hint}` : hint) : children}
      </TooltipContent>
    </Tooltip>
  )
}
