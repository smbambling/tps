import { useEffect, useRef, useState } from 'react'

import { useAcceptances } from '@/api/queries'
import type { AcceptanceState, AcceptanceSummary } from '@/api/types'
import { AcceptanceStateText } from '@/components/acceptance/acceptance'
import { ACCEPTANCE_STATES, renewedText, stateWord } from '@/lib/acceptances'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { ColumnHeader } from '@/components/report/badges'
import { TOOLTIPS } from '@/components/report/tooltips'
import { ActiveFilters, AddFilter, FilterChip, type ActiveFilter } from '@/components/table/toolkit'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate, formatDateTime, plural } from '@/lib/format'
import { acceptanceHref, acceptedRiskHref } from '@/lib/routes'

const DEFAULTS = { q: '', state: '', team_id: '' }

/**
 * Risk acceptances (D-96, Manage): every acceptance, searched, filtered by State (Active, Ended,
 * Closed) and team (those covering any of its records). States, counts and order are the backend's
 * (`GET /acceptances`); each row opens its editor.
 */
export function AcceptancesPage() {
  const [state, update] = usePreservedViewState('acceptances', DEFAULTS)
  const [search, setSearch] = useState(state.q)
  const sent = useRef(state.q)
  useEffect(() => {
    if (state.q !== sent.current) {
      sent.current = state.q
      setSearch(state.q)
    }
  }, [state.q])
  useEffect(() => {
    if (search === state.q) return
    const t = setTimeout(() => {
      sent.current = search
      update({ q: search })
    }, 250)
    return () => clearTimeout(t)
  }, [search, state.q, update])
  const picked = ACCEPTANCE_STATES.includes(state.state as AcceptanceState) ? (state.state as AcceptanceState) : undefined
  const q = useAcceptances({ q: state.q || undefined, state: picked, team_id: state.team_id || undefined })
  const data = q.data
  const teams = data?.meta.teams ?? []
  const teamName = (id: string) => teams.find((t) => t.team_id === id)?.display_name ?? id

  const active: ActiveFilter[] = []
  if (state.q)
    active.push({
      key: 'q',
      label: `Search: ${state.q}`,
      onRemove: () => {
        setSearch('')
        update({ q: '' })
      },
    })
  if (picked) active.push({ key: 'state', label: `State: ${stateWord(picked)}`, onRemove: () => update({ state: '' }) })
  if (state.team_id) active.push({ key: 'team', label: `Team: ${teamName(state.team_id)}`, onRemove: () => update({ team_id: '' }) })
  const clear = () => {
    setSearch('')
    update({ q: '', state: '', team_id: '' })
  }
  const count = (s: AcceptanceState) => data?.states.find((x) => x.state === s)?.count ?? 0

  return (
    <div className="space-y-4">
      <PageHeader title="Risk acceptances" />
      <Toolbar>
        <SearchInput label="Search risk acceptances" placeholder="Search by name, reason, record or finding" value={search} onChange={setSearch} className="w-80" />
        <span role="group" aria-label="State" className="inline-flex items-center gap-2">
          <span className="text-xs text-text-muted">
            <ColumnHeader tip={TOOLTIPS.acceptanceState}>State</ColumnHeader>
          </span>
          {ACCEPTANCE_STATES.map((s) => (
            <FilterChip key={s} active={picked === s} count={data ? count(s) : undefined} onClick={() => update({ state: picked === s ? '' : s })}>
              {stateWord(s)}
            </FilterChip>
          ))}
        </span>
        <AddFilter
          groups={[
            {
              key: 'team',
              label: 'Team',
              value: state.team_id,
              onChange: (v) => update({ team_id: v }),
              options: [{ value: '', label: 'All teams' }, ...teams.map((t) => ({ value: t.team_id, label: t.display_name }))],
            },
          ]}
        />
        <ActiveFilters filters={active} onClearAll={clear} />
      </Toolbar>
      {!data ? (
        q.error ? (
          <LoadFailed what="risk acceptances" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <div aria-busy>
            <SkeletonTable rows={6} columns={7} />
          </div>
        )
      ) : data.total === 0 && !state.team_id ? (
        <EmptyNothing
          title="No risk acceptances yet"
          action={
            <LinkButton size="sm" variant="outline" to={acceptedRiskHref('')}>
              Open Priorities
            </LinkButton>
          }
        >
          A team accepts a Support finding or a Likely unsupported version until a date from a row's menu in Where to
          focus, or from a record page's Needs attention.
        </EmptyNothing>
      ) : data.items.length === 0 ? (
        <EmptyNoMatches onClear={clear} />
      ) : (
        <Table items={data.items} teamName={teamName} />
      )}
    </div>
  )
}

const TH = 'h-[34px] whitespace-nowrap bg-surface-muted px-3 text-left text-xs font-medium text-text-muted @max-3xl:px-2'
const TD = 'h-10 border-t px-3 py-2 align-middle @max-3xl:px-2'
/**
 * Fit to width (D-38): Teams, then Saved, then Renewals hide, said under the table; their cells stay in the row,
 * empty and unpadded over a zero-width column (M45).
 */
const TEAMS = '@max-4xl:border-0 @max-4xl:p-0! @max-4xl:*:hidden'
const UPDATED = '@max-3xl:border-0 @max-3xl:p-0! @max-3xl:*:hidden'
const RENEWALS = '@max-2xl:border-0 @max-2xl:p-0! @max-2xl:*:hidden'

function Table({ items, teamName }: { items: AcceptanceSummary[]; teamName: (id: string) => string }) {
  return (
    <div className="@container">
      <table className="w-full table-fixed text-[13px]">
        <colgroup>
          <col className="w-[26%] @max-3xl:w-[30%]" />
          <col className="w-24 @max-3xl:w-20" />
          <col className="w-32 @max-3xl:w-28" />
          <col />
          <col className="w-20 @max-2xl:w-0" />
          <col className="w-[14%] @max-4xl:w-0" />
          <col className="w-36 @max-3xl:w-0" />
        </colgroup>
        <thead>
          <tr>
            <th scope="col" className={TH}>
              Name
            </th>
            <th scope="col" className={TH}>
              <ColumnHeader tip={TOOLTIPS.acceptanceState}>State</ColumnHeader>
            </th>
            <th scope="col" className={TH}>
              Accepted until
            </th>
            <th scope="col" className={TH}>
              Findings
            </th>
            <th scope="col" className={`${TH} text-right ${RENEWALS}`}>
              <span>Renewals</span>
            </th>
            <th scope="col" className={`${TH} ${TEAMS}`}>
              <span>Teams</span>
            </th>
            <th scope="col" className={`${TH} ${UPDATED}`}>
              <span>Saved</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((a) => {
            const findings = `${plural(a.present_count, 'finding')} on ${plural(a.record_count, 'record')}`
            const gone = a.no_longer_needed_count > 0 ? `, ${a.no_longer_needed_count} no longer needed` : ''
            const teams = a.team_ids.map(teamName).join(', ')
            return (
              <tr key={a.acceptance_id} className="hover:bg-surface-muted">
                <th scope="row" className={`${TD} text-left font-medium`}>
                  <NameLink to={acceptanceHref(a.acceptance_id)}>{a.name}</NameLink>
                </th>
                <td className={TD}>
                  <AcceptanceStateText state={a.state} />
                </td>
                <td className={`${TD} font-mono tabular-nums`}>{a.accepted_until}</td>
                <td className={TD}>
                  <CellTip text={`${findings}${gone}. ${a.reason}`}>
                    {findings}
                    {gone && <span className="text-text-muted">{gone}</span>}
                  </CellTip>
                </td>
                <td className={`${TD} text-right font-mono tabular-nums ${RENEWALS}`}>
                  <CellTip text={renewedText(a)} className={a.renewals === 0 ? 'text-text-muted' : undefined}>
                    {a.renewals}
                  </CellTip>
                </td>
                <td className={`${TD} ${TEAMS}`}>
                  <CellTip text={teams || 'Unassigned'}>{teams || <span className="text-text-muted">None</span>}</CellTip>
                </td>
                <td className={`${TD} ${UPDATED}`}>
                  <CellTip text={`Saved ${formatDateTime(a.updated_at)} by ${a.updated_by}`}>
                    <span className="font-mono tabular-nums">{formatDate(a.updated_at.slice(0, 10))}</span>{' '}
                    <span className="text-text-muted">{a.updated_by}</span>
                  </CellTip>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="mt-1 hidden text-xs text-text-muted @max-4xl:block">
        <span className="@max-3xl:hidden">Teams hidden to fit</span>
        <span className="hidden @max-3xl:inline @max-2xl:hidden">Teams and Saved hidden to fit</span>
        <span className="hidden @max-2xl:inline">Teams, Saved and Renewals hidden to fit</span>
      </p>
    </div>
  )
}
