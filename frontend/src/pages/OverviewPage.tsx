import { Link } from 'react-router'

import { useHome } from '@/api/queries'
import { PageHeader, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, Skeleton, SkeletonBlock } from '@/components/page/States'
import { CompletedWorkPanel, Headline, PlatformsPanel, ServicesPanel, SummaryLine, SupportEndsPanel } from '@/components/report/home'
import { WhereToFocus } from '@/components/report/WhereToFocus'
import { ActiveFilters, AddFilter, type ActiveFilter } from '@/components/table/toolkit'
import { buttonVariants } from '@/components/ui/button'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate } from '@/lib/format'

/**
 * Overview, the leadership view (D-46, D-47): a summary line, Support ends, Completed work by month,
 * Status by service, Platforms most at risk and the first records of Where to focus. Every
 * number comes from `GET /report/home` (domain/home.py); this page only lays it out.
 */
export function OverviewPage() {
  const [state, update] = usePreservedViewState('overview', { team_id: '', focus_all: '', focus_page: '1' })
  const q = useHome({
    team_id: state.team_id || undefined,
    focus_page: Number(state.focus_page) || 1,
    focus_all: state.focus_all === '1',
  })
  const data = q.data
  const teams = data?.meta.teams ?? []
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
        title="Overview"
        description={
          data ? (
            `Assessed ${formatDate(data.meta.assessment_date)}`
          ) : q.error ? undefined : (
            // Keeps the header's height while loading, so nothing below moves.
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
          <LoadFailed what="Overview" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <div aria-busy className="space-y-4">
            <Skeleton className="h-12 w-full" />
            <SkeletonBlock lines={8} />
            <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
              <SkeletonBlock lines={8} />
              <SkeletonBlock lines={8} />
            </div>
            <SkeletonBlock lines={6} />
          </div>
        )
      ) : data.summary.record_count === 0 ? (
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
            Add the first in Inventory; Overview then shows their support dates and completed work.
          </EmptyNothing>
        )
      ) : (
        <>
          <Headline headline={data.headline} />
          <SummaryLine summary={data.summary} team_id={state.team_id} />
          <SupportEndsPanel data={data.support_ends} />
          <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <CompletedWorkPanel data={data.completed_work} />
            <ServicesPanel rows={data.services} total={data.service_total} team_id={state.team_id} />
          </div>
          <PlatformsPanel rows={data.platforms} total={data.platform_total} team_id={state.team_id} />
          <WhereToFocus
            items={data.where_to_focus}
            count={data.focus_count}
            page={data.focus_page}
            onPage={(n) => update({ focus_page: String(n) })}
            showAll={state.focus_all === '1'}
            onShowAll={(v) => update({ focus_all: v ? '1' : '', focus_page: '1' })}
          />
        </>
      )}
    </div>
  )
}
