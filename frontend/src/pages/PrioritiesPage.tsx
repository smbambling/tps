import { useEffect, useRef } from 'react'
import { Link, useLocation } from 'react-router'

import { usePriorities } from '@/api/queries'
import type { FocusKind } from '@/api/types'
import { PageHeader, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, Skeleton, SkeletonBlock } from '@/components/page/States'
import { DataGapsLine } from '@/components/report/home'
import { SupportRoadmapPanel } from '@/components/report/roadmap'
import { WhereToFocus } from '@/components/report/WhereToFocus'
import { ActiveFilters, AddFilter, type ActiveFilter } from '@/components/table/toolkit'
import { buttonVariants } from '@/components/ui/button'
import { useExpandedRows, usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate } from '@/lib/format'

const DEFAULTS = { team_id: '', focus_all: '', focus_page: '1', focus_expanded: '', focus_kind: '', focus_open: '' }
const KINDS: FocusKind[] = ['platform', 'service']

/**
 * Priorities (D-53, D-54, D-56): what to fix first, and how. The data gaps line, the Support roadmap
 * (support ends ahead), then Where to focus (the first five records, "Show all N" for the rest, paged
 * at ten, narrowed by Kind; upgrade work below High is its last group, with links to the list pages'
 * Upgrades due filter; platforms alike share a row, D-57, its open rows kept in the view state). Every number comes from `GET /report/priorities` (domain/priorities.py).
 */
export function PrioritiesPage() {
  const [state, update] = usePreservedViewState('priorities', DEFAULTS)
  const kind: FocusKind = KINDS.includes(state.focus_kind as FocusKind) ? (state.focus_kind as FocusKind) : 'all'
  const q = usePriorities({
    team_id: state.team_id || undefined,
    focus_page: Number(state.focus_page) || 1,
    focus_all: state.focus_all === '1',
    focus_expanded: state.focus_expanded === '1',
    focus_kind: kind,
  })
  const [open, toggle] = useExpandedRows({ open: state.focus_open }, ({ open }) => update({ focus_open: open }))
  const data = q.data
  const teams = data?.meta.teams ?? []
  useHashScroll(!!data)
  const active: ActiveFilter[] = []
  if (state.team_id)
    active.push({
      key: 'team',
      label: `Team: ${teams.find((t) => t.team_id === state.team_id)?.display_name ?? state.team_id}`,
      onRemove: () => update({ team_id: '', focus_page: '1' }),
    })
  const clear = () => update({ team_id: '', focus_page: '1' })
  return (
    <div className="max-w-6xl space-y-4">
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
          <SupportRoadmapPanel data={data.roadmap} team_id={state.team_id} />
          <WhereToFocus
            groups={data.focus_groups}
            count={data.focus_count}
            rowCount={data.focus_row_count}
            open={open}
            onToggle={toggle}
            page={data.focus_page}
            onPage={(n) => update({ focus_page: String(n) })}
            showAll={state.focus_all === '1'}
            onShowAll={(v) => update({ focus_all: v ? '1' : '', focus_page: '1' })}
            expanded={data.focus_expanded}
            onExpand={(v) => update({ focus_expanded: v ? '1' : '', focus_page: '1' })}
            kind={kind}
            onKind={(k) => update({ focus_kind: k === 'all' ? '' : k, focus_page: '1' })}
            upgrades={{ platforms: data.upgrade_platform_count, services: data.upgrade_service_count }}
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
