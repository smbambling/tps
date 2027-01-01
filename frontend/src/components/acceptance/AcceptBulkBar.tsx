import { ShieldCheckIcon } from 'lucide-react'
import { useNavigate } from 'react-router'

import { BulkBar } from '@/components/table/toolkit'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { newAcceptanceHref } from '@/lib/routes'

import { MAX_RECORDS, type useRecordSelection } from './useRecordSelection'

/**
 * The Platforms and Services lists' selection bar (D-96, M85b): Accept risk… opens the create
 * steps on the selected records; with the list filtered to one Software, only its findings start
 * ticked. Which findings each record can accept is the backend's.
 */
export function AcceptBulkBar({
  selection,
  matching,
  kind,
  product,
}: {
  selection: ReturnType<typeof useRecordSelection>
  matching: number
  kind: 'platform' | 'service'
  product?: string
}) {
  const navigate = useNavigate()
  const n = selection.picked.size
  const tooMany = n > MAX_RECORDS
  return (
    <BulkBar selected={n} matching={matching} onSelectAll={() => void selection.selectAll()} onClear={selection.clear}>
      {tooMany && <span className="text-xs text-warning">At most {MAX_RECORDS} records in one acceptance</span>}
      <Button
        size="sm"
        variant="outline"
        disabled={tooMany || selection.loading}
        onClick={() => navigate(newAcceptanceHref([...selection.picked].map((id) => ({ kind, id })), product))}
      >
        <ShieldCheckIcon /> Accept risk…
      </Button>
    </BulkBar>
  )
}

/** The header checkbox: selects or clears the rows on this page (the bar offers every match). */
export function PageCheckbox({
  ids,
  selection,
  noun,
}: {
  ids: string[]
  selection: ReturnType<typeof useRecordSelection>
  noun: string
}) {
  const on = ids.filter((id) => selection.picked.has(id)).length
  return (
    <Checkbox
      aria-label={`Select all shown ${noun}`}
      checked={ids.length > 0 && on === ids.length}
      indeterminate={on > 0 && on < ids.length}
      onCheckedChange={(c) => selection.setMany(ids, c === true)}
    />
  )
}
