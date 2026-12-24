import { useState } from 'react'

import { useLabels } from '@/api/queries'
import type { FocusItem } from '@/api/types'
import { Checkbox } from '@/components/ui/checkbox'

import { ColumnHeader, Dot } from './badges'
import { Pager } from './controls'
import { TOOLTIPS } from './tooltips'

const FOCUS_PAGE = 10

/**
 * Renders the backend's "Where to focus" suggestions (D-18, D-28). The rules, their
 * facts and their order all come from domain/focus.py; "Show other rules" only filters
 * on the backend's `default_visible` flag.
 */
export function WhereToFocus({
  items,
  showAll,
  onShowAll,
}: {
  items: FocusItem[]
  showAll: boolean
  onShowAll: (v: boolean) => void
}) {
  const { label } = useLabels()
  const [pageNo, setPageNo] = useState(1)
  const visible = items
    .map((item) => ({
      ...item,
      suggestions: item.suggestions.filter((s) => showAll || s.default_visible),
    }))
    .filter((item) => item.suggestions.length > 0)
  const page = Math.min(pageNo, Math.max(1, Math.ceil(visible.length / FOCUS_PAGE)))
  const shown = visible.slice((page - 1) * FOCUS_PAGE, page * FOCUS_PAGE)
  return (
    <section aria-labelledby="where-to-focus" className="rounded-lg border p-3">
      <div className="mb-2 flex items-center gap-3">
        <h2 id="where-to-focus" className="text-sm font-semibold">
          <ColumnHeader tip={TOOLTIPS.whereToFocus}>Where to focus</ColumnHeader>
          <span className="ml-2 text-xs font-normal text-muted-foreground">{visible.length}</span>
        </h2>
        <label className="ml-auto inline-flex items-center gap-1.5 text-xs">
          <Checkbox
            aria-label="Show other rules"
            checked={showAll}
            onCheckedChange={(c) => {
              setPageNo(1)
              onShowAll(c === true)
            }}
          />
          Show other rules
        </label>
      </div>
      {visible.length === 0 ? (
        <p className="text-xs text-muted-foreground">Nothing to focus on.</p>
      ) : (
        <ul className="space-y-2 text-sm">
          {shown.map((item) => (
            <li key={`${item.item_type}:${item.item_id}`}>
              <span className="font-medium">{item.display_name}</span>
              <ul className="ml-3 space-y-0.5">
                {item.suggestions.map((s) => (
                  <li key={s.rule} className="flex flex-wrap items-center gap-x-3 text-xs">
                    <span className="font-medium">{label('FocusRule', s.rule)}</span>
                    {s.facts.map((f) => (
                      <span key={f.code} className="text-muted-foreground">
                        {label('FocusFactCode', f.code)}: <span className="text-foreground">{f.value}</span>
                      </span>
                    ))}
                    {s.findings.map((f) => (
                      <span key={f.installation_id} className="inline-flex items-center gap-1">
                        <Dot band={f.support_ends_band} />
                        {f.product_display_name} {f.recorded_version}: {label('FindingCode', f.code)}
                        {f.support_end_date && (
                          <span className="tabular-nums text-muted-foreground">({f.support_end_date})</span>
                        )}
                        {f.instance_ids.length > 0 && (
                          <span className="text-muted-foreground">· {f.instance_ids.join(', ')}</span>
                        )}
                      </span>
                    ))}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      <Pager page={{ page, page_size: FOCUS_PAGE, total: visible.length }} onPage={setPageNo} />
    </section>
  )
}
