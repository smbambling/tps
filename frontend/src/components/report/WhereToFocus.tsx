import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type { FocusItem, Page } from '@/api/types'
import { Checkbox } from '@/components/ui/checkbox'
import { itemHref } from '@/lib/routes'

import { ColumnHeader, FindingText } from './badges'
import { Pager } from './controls'
import { TOOLTIPS } from './tooltips'

/**
 * Renders one page of the backend's "Where to focus" suggestions (D-18, D-41). The rules,
 * their facts, their order, the "Show other rules" filter and the paging all come from
 * domain/; this only draws them. Overview is the only page with it (D-41, D-46: five records a page,
 * each suggestion with its findings).
 */
export function WhereToFocus({
  items,
  count,
  page,
  onPage,
  showAll,
  onShowAll,
}: {
  items: FocusItem[]
  /** Suggestions on view across every page. */
  count: number
  page: Page
  onPage: (n: number) => void
  showAll: boolean
  onShowAll: (v: boolean) => void
}) {
  const { label } = useLabels()
  return (
    <section aria-labelledby="where-to-focus" className="rounded-lg border bg-surface p-4">
      <div className="mb-2 flex items-center gap-3">
        <h2 id="where-to-focus" className="text-base font-semibold">
          <ColumnHeader tip={TOOLTIPS.whereToFocus}>Where to focus</ColumnHeader>
          <span className="ml-2 text-xs font-normal text-text-muted">
            <span className="font-mono tabular-nums">{count}</span> {count === 1 ? 'suggestion' : 'suggestions'}
          </span>
        </h2>
        <label className="ml-auto inline-flex items-center gap-1.5 text-xs">
          <Checkbox
            aria-label="Show other rules"
            checked={showAll}
            onCheckedChange={(c) => onShowAll(c === true)}
          />
          Show other rules
        </label>
      </div>
      {items.length === 0 ? (
        <p className="text-xs text-text-muted">Nothing to focus on.</p>
      ) : (
        <ul className="space-y-2 text-sm">
          {items.map((item) => (
            <li key={`${item.item_type}:${item.item_id}`}>
              <Link className="font-medium hover:underline" to={itemHref(item.item_type, item.item_id)}>
                {item.display_name}
              </Link>
              <ul className="ml-3 space-y-0.5">
                {item.suggestions.map((s) => (
                  <li key={s.rule} className="flex flex-wrap items-center gap-x-3 text-xs">
                    <span className="font-medium">{label('FocusRule', s.rule)}</span>
                    {s.facts.map((f) => (
                      <span key={f.code} className="text-text-muted">
                        {label('FocusFactCode', f.code)}: <span className="text-foreground">{f.value}</span>
                      </span>
                    ))}
                    {s.findings.map((f) => (
                      <FindingText key={f.installation_id} finding={f} />
                    ))}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      <Pager page={page} onPage={onPage} />
    </section>
  )
}
