import type { ReactNode } from 'react'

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
}: {
  text: string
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
      <TooltipContent className="max-w-sm [overflow-wrap:anywhere]">{text}</TooltipContent>
    </Tooltip>
  )
}
