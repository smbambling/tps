import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router'

import { useLabels, usePriorities } from '@/api/queries'
import type { FocusKind, FocusRule, RoadmapSort } from '@/api/types'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, Skeleton, SkeletonBlock } from '@/components/page/States'
import { CellTip } from '@/components/page/CellTip'
import { AcceptedRiskPanel } from '@/components/acceptance/AcceptedRiskPanel'
import { DataGapsLine } from '@/components/report/home'
import { SupportRoadmapPanel } from '@/components/report/roadmap'
import { TOOLTIPS } from '@/components/report/tooltips'
import { WhereToFocus } from '@/components/report/WhereToFocus'
import { ActiveFilters, AddFilter, FilterChip, type ActiveFilter } from '@/components/table/toolkit'
import { buttonVariants } from '@/components/ui/button'
import { useExpandedRows, usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate } from '@/lib/format'
import { FOCUS_KINDS } from '@/lib/kinds'

const DEFAULTS = {
  team_id: '',
  focus_page: '1',
  focus_expanded: '',
  focus_page_size: '',
  focus_kind: '',
  focus_open: '',
  focus_q: '',
  focus_rule: '',
  focus_exploited: '',
  roadmap_quarters: '',
  roadmap_sort: '',
}

/**
 * Priorities (D-53, D-54, D-56): what to fix first, and how. The data gaps line, the Support roadmap
 * (support ends ahead), then Where to focus (the first five records, "Show all N" for the rest, paged
 * at ten, 25 or 50 from Rows per page (D-99), narrowed by Kind; upgrade work below High is its last group, with links to the list pages'
 * Upgrades due filter; platforms alike share a row, D-57, its open rows kept in the view state). The
 * search and rule chips, in a toolbar just above it, narrow Where to focus only (D-61; the team at the
 * top narrows the whole page); Exploited in range (D-91 §4), after a divider, narrows it to records with a
 * KEV CVE In NVD's range on their own software and combines with one rule chip; the Support roadmap's quarter
 * chips and sort narrow it only (D-62). Every number comes from `GET /report/priorities` (domain/priorities.py).
 */
export function PrioritiesPage() {
  const [state, update] = usePreservedViewState('priorities', DEFAULTS)
  const { label, options } = useLabels()
  const kind: FocusKind = FOCUS_KINDS.includes(state.focus_kind as FocusKind) ? (state.focus_kind as FocusKind) : 'all'
  const [search, setSearch] = useState(state.focus_q)
  // A link (Summary, the list pages) resets the stored search: follow it, but never undo typing.
  const sent = useRef(state.focus_q)
  useEffect(() => {
    if (state.focus_q !== sent.current) {
      sent.current = state.focus_q
      setSearch(state.focus_q)
    }
  }, [state.focus_q])
  useEffect(() => {
    if (search === state.focus_q) return
    const t = setTimeout(() => {
      sent.current = search
      update({ focus_q: search, focus_page: '1' })
    }, 250)
    return () => clearTimeout(t)
  }, [search, state.focus_q, update])
  const q = usePriorities({
    team_id: state.team_id || undefined,
    focus_page: Number(state.focus_page) || 1,
    focus_expanded: state.focus_expanded === '1',
    focus_page_size: Number(state.focus_page_size) || undefined,
    focus_kind: kind,
    focus_q: state.focus_q || undefined,
    focus_rule: (state.focus_rule || undefined) as FocusRule | undefined,
    focus_exploited: state.focus_exploited === '1',
    roadmap_quarters: state.roadmap_quarters || undefined,
    roadmap_sort: (state.roadmap_sort || 'default') as RoadmapSort,
  })
  const [open, toggle] = useExpandedRows({ open: state.focus_open }, ({ open }) => update({ focus_open: open }))
  const data = q.data
  const teams = data?.meta.teams ?? []
  useHashScroll(!!data)
  // The search and rule chips narrow Where to focus only (D-61): their toolbar sits just above it;
  // the team, which narrows the whole page, stays at the top.
  const focusActive: ActiveFilter[] = []
  if (state.focus_q)
    focusActive.push({
      key: 'q',
      label: `Search: ${state.focus_q}`,
      onRemove: () => {
        setSearch('')
        update({ focus_q: '', focus_page: '1' })
      },
    })
  if (state.focus_rule)
    focusActive.push({
      key: 'rule',
      label: `Rule: ${label('FocusRuleChip', state.focus_rule)}`,
      onRemove: () => update({ focus_rule: '', focus_page: '1' }),
    })
  if (state.focus_exploited)
    focusActive.push({
      key: 'exploited',
      label: 'Exploited in range',
      onRemove: () => update({ focus_exploited: '', focus_page: '1' }),
    })
  const active: ActiveFilter[] = []
  if (state.team_id)
    active.push({
      key: 'team',
      label: `Team: ${teams.find((t) => t.team_id === state.team_id)?.display_name ?? state.team_id}`,
      onRemove: () => update({ team_id: '', focus_page: '1' }),
    })
  const clear = () => update({ team_id: '', focus_page: '1' })
  const clearFocus = () => {
    setSearch('')
    update({ focus_q: '', focus_rule: '', focus_exploited: '', focus_page: '1' })
  }
  return (
    <div className="space-y-4">
      <PageHeader
        title="Priorities"
        description={
          data ? (
            `Assessed ${formatDate(data.meta.assessment_date)}`
          ) : q.error ? undefined : (
            <Skeleton className="inline-block h-4 w-36 align-middle" />
          )
        }
      />
      <Toolbar>
        <AddFilter
          groups={[
            {
              key: 'team',
              label: 'Team',
              value: state.team_id,
              onChange: (v) => update({ team_id: v, focus_page: '1' }),
              options: [{ value: '', label: 'All teams' }, ...teams.map((t) => ({ value: t.team_id, label: t.display_name }))],
            },
          ]}
        />
        <ActiveFilters filters={active} onClearAll={clear} />
      </Toolbar>
      {!data ? (
        q.error ? (
          <LoadFailed what="Priorities" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <div aria-busy className="space-y-4">
            <Skeleton className="h-10 w-full" />
            <SkeletonBlock lines={8} />
            <SkeletonBlock lines={8} />
          </div>
        )
      ) : data.record_count === 0 ? (
        state.team_id ? (
          <EmptyNoMatches onClear={clear} />
        ) : (
        <EmptyNothing
          title="No platforms or services yet"
          action={
            <Link className={buttonVariants({ size: 'sm', variant: 'outline' })} to="/inventory">
              Open Inventory
            </Link>
          }
        >
          Add the first in Inventory; Priorities then shows what to fix first.
        </EmptyNothing>
        )
      ) : (
        <>
          <DataGapsLine gaps={data.gaps} />
          <SupportRoadmapPanel
            data={data.roadmap}
            team_id={state.team_id}
            onQuarters={(keys) => update({ roadmap_quarters: keys.join(',') })}
            onSort={(s) => update({ roadmap_sort: s === 'default' ? '' : s })}
          />
          {/* D-96: between the Support roadmap and Where to focus. */}
          {data.accepted_risk && <AcceptedRiskPanel data={data.accepted_risk} team_id={state.team_id} />}
          <div className="space-y-2">
            <Toolbar>
              <SearchInput
                label="Search Where to focus"
                placeholder="Search by record or version"
                value={search}
                onChange={setSearch}
              />
              {options('FocusRuleChip').map((o) => (
                <FilterChip
                  key={o.value}
                  active={state.focus_rule === o.value}
                  onClick={() => update({ focus_rule: state.focus_rule === o.value ? '' : o.value, focus_page: '1' })}
                >
                  {o.label}
                </FilterChip>
              ))}
              <span aria-hidden className="h-5 w-px bg-border-strong" />
              <CellTip text={TOOLTIPS.focusExploited.text} inline>
                <FilterChip
                  active={state.focus_exploited === '1'}
                  count={data.focus_exploited_count}
                  onClick={() => update({ focus_exploited: state.focus_exploited === '1' ? '' : '1', focus_page: '1' })}
                >
                  Exploited in range
                </FilterChip>
              </CellTip>
            </Toolbar>
            <ActiveFilters filters={focusActive} onClearAll={clearFocus} label="Where to focus filters" />
          </div>
          <WhereToFocus
            groups={data.focus_groups}
            count={data.focus_count}
            rowCount={data.focus_row_count}
            open={open}
            onToggle={toggle}
            page={data.focus_page}
            onPage={(n) => update({ focus_page: String(n) })}
            expanded={data.focus_expanded}
            onExpand={(v) => update({ focus_expanded: v ? '1' : '', focus_page: '1' })}
            pageSizes={data.focus_page_sizes ?? []}
            onPageSize={(n) => update({ focus_page_size: String(n), focus_page: '1' })}
            kind={kind}
            onKind={(k) => update({ focus_kind: k === 'all' ? '' : k, focus_page: '1' })}
            filtered={!!(data.focus_q || data.focus_rule || data.focus_exploited)}
            onClear={clearFocus}
            upgrades={{
              platforms: data.upgrade_platform_count,
              services: data.upgrade_service_count,
            }}
            team_id={state.team_id}
          />
        </>
      )}
    </div>
  )
}

/** Links land on `#where-to-focus` (list pages, By team, the glance's Past end), the quarter tiles on `#support-roadmap`: scroll there once loaded. */
function useHashScroll(ready: boolean) {
  const { hash, key } = useLocation()
  const done = useRef('')
  useEffect(() => {
    if (!ready || !hash || done.current === key) return
    done.current = key
    document.getElementById(hash.slice(1))?.scrollIntoView?.({ block: 'start' })
  }, [ready, hash, key])
}
