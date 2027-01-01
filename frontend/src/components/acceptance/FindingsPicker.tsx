import type { FindingKey, SupportEndsBand } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { BandIcon, ColumnHeader, DiamondIcon } from '@/components/report/badges'
import { TOOLTIPS } from '@/components/report/tooltips'
import { FilterChip } from '@/components/table/toolkit'
import { Checkbox } from '@/components/ui/checkbox'
import { keyId } from '@/lib/acceptances'
import { plural } from '@/lib/format'
import { cn } from '@/lib/utils'

/** One finding to tick: a covered one (Findings tab) or one the records can accept. */
export interface PickRow {
  key: FindingKey
  /** "CentOS 7.9". */
  label: string
  record_name: string
  /** The backend's sentence, as the chips' hover reads it. */
  text: string
  band: SupportEndsBand | null
  likely: boolean
  /** False: No longer needed (the finding is gone). */
  present: boolean
  /** "Also accepted by …", "accepted while Ends soon"; the backend's words. */
  note: string | null
}

/**
 * The findings an acceptance covers, with checkboxes (D-96): one or several, on one record or
 * across records; Select all ticks every row (a folded row's members' finding). The rows, their
 * order and their words are the backend's.
 */
export function FindingsPicker({
  rows,
  ticked,
  onChange,
  caption,
}: {
  rows: PickRow[]
  ticked: FindingKey[]
  onChange: (keys: FindingKey[]) => void
  caption: string
}) {
  const on = new Set(ticked.map(keyId))
  const count = rows.filter((r) => on.has(keyId(r.key))).length
  const toggle = (r: PickRow, value: boolean) => {
    const id = keyId(r.key)
    // Keep the rows' order, so the payload and its preview read as the table does.
    onChange(rows.filter((x) => (keyId(x.key) === id ? value : on.has(keyId(x.key)))).map((x) => x.key))
  }
  // M85b: one chip per product and release line ticks only its findings ("every CentOS 7 platform").
  const groups = new Map<string, { label: string; rows: PickRow[] }>()
  for (const r of rows) {
    const g = `${r.key.finding_type}:${r.key.product_id}:${r.key.line}`
    if (!groups.has(g)) groups.set(g, { label: r.label, rows: [] })
    groups.get(g)!.rows.push(r)
  }
  const only = (g: PickRow[]) => count === g.length && g.every((r) => on.has(keyId(r.key)))
  return (
    <div className="@container space-y-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <p className="text-xs text-text-muted">
          <ColumnHeader tip={TOOLTIPS.acceptanceFindings}>
            <span className="font-mono tabular-nums">{count}</span> of {plural(rows.length, 'finding')} ticked
          </ColumnHeader>
        </p>
        {groups.size > 1 && (
          <span role="group" aria-label="Tick only" className="inline-flex flex-wrap items-center gap-2">
            <span className="text-xs text-text-muted">Tick only</span>
            {[...groups.values()].map((g) => (
              <FilterChip key={keyId(g.rows[0].key)} active={only(g.rows)} count={g.rows.length} onClick={() => onChange(g.rows.map((r) => r.key))}>
                <span className="font-mono text-xs">{g.label}</span>
              </FilterChip>
            ))}
          </span>
        )}
      </div>
      <table className="w-full table-fixed text-[13px]" aria-label={caption}>
        <colgroup>
          <col className="w-10" />
          <col className="w-[22%] @max-2xl:w-[34%]" />
          <col className="w-[22%] @max-2xl:w-[30%]" />
          <col />
        </colgroup>
        <thead>
          <tr>
            <th scope="col" className={TH}>
              <Checkbox
                aria-label="Select all findings"
                checked={rows.length > 0 && count === rows.length}
                indeterminate={count > 0 && count < rows.length}
                onCheckedChange={(c) => onChange(c === true ? rows.map((r) => r.key) : [])}
              />
            </th>
            <th scope="col" className={TH}>
              Finding
            </th>
            <th scope="col" className={TH}>
              Record
            </th>
            <th scope="col" className={TH}>
              Reads
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const id = keyId(r.key)
            const name = `${r.label} on ${r.record_name}`
            return (
              <tr key={id} className="hover:bg-surface-muted">
                <td className={TD}>
                  <Checkbox aria-label={`Accept ${name}`} checked={on.has(id)} onCheckedChange={(c) => toggle(r, c === true)} />
                </td>
                <th scope="row" className={cn(TD, 'text-left font-normal')}>
                  <span className="flex min-w-0 items-center gap-1.5">
                    {r.likely ? (
                      <span className="shrink-0 text-warning">
                        <DiamondIcon />
                      </span>
                    ) : (
                      r.band && <BandIcon band={r.band} />
                    )}
                    <CellTip text={r.label} className={cn('font-mono tabular-nums', !r.present && 'text-text-muted')}>
                      {r.label}
                    </CellTip>
                  </span>
                </th>
                <td className={TD}>
                  <CellTip text={r.record_name}>{r.record_name}</CellTip>
                </td>
                <td className={TD}>
                  <CellTip text={r.text} className={cn(!r.present && 'text-text-muted')}>
                    {r.text}
                  </CellTip>
                  {r.note && <span className="block truncate text-xs text-text-muted">{r.note}</span>}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-2 text-left text-xs font-medium text-text-muted'
const TD = 'border-t px-2 py-2 align-top'
