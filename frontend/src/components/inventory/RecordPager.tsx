import { ChevronLeftIcon, ChevronRightIcon } from 'lucide-react'

import { LinkButton } from '@/components/page/LinkButton'
import { Button } from '@/components/ui/button'

/** Previous / Next between records of the same list, in the list's current order. */
export function RecordPager({ ids, current, href }: { ids: string[]; current: string; href: (id: string) => string }) {
  const at = ids.indexOf(current)
  if (at < 0 || ids.length < 2) return null
  const prev = at > 0 ? ids[at - 1] : null
  const next = at < ids.length - 1 ? ids[at + 1] : null
  return (
    <nav aria-label="Records" className="flex items-center gap-1">
      {prev ? (
        <LinkButton to={href(prev)} size="icon-sm" variant="outline" aria-label="Previous record">
          <ChevronLeftIcon />
        </LinkButton>
      ) : (
        <Button size="icon-sm" variant="outline" aria-label="Previous record" disabled>
          <ChevronLeftIcon />
        </Button>
      )}
      <span className="px-1 font-mono text-xs text-text-muted">
        {at + 1} of {ids.length}
      </span>
      {next ? (
        <LinkButton to={href(next)} size="icon-sm" variant="outline" aria-label="Next record">
          <ChevronRightIcon />
        </LinkButton>
      ) : (
        <Button size="icon-sm" variant="outline" aria-label="Next record" disabled>
          <ChevronRightIcon />
        </Button>
      )}
    </nav>
  )
}
