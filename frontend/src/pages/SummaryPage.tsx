import { Link } from 'react-router'

import { useHome } from '@/api/queries'
import type { ReadDates } from '@/api/types'
import { CellTip } from '@/components/page/CellTip'
import { PageHeader, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, Skeleton, SkeletonBlock } from '@/components/page/States'
import { ByTeamPanel, ExposurePanel, RiskByCriticalityPanel, UnplannedWorkPanel } from '@/components/report/home'
import { RoadmapGlancePanel } from '@/components/report/roadmap'
import { StatusIcon } from '@/components/report/Status'
import { TOOLTIPS } from '@/components/report/tooltips'
import { ActiveFilters, AddFilter, type ActiveFilter } from '@/components/table/toolkit'
import { buttonVariants } from '@/components/ui/button'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate } from '@/lib/format'

/** One read date: the word, then the date in mono, or "Not yet" muted. */
function ReadDate({ what, at }: { what: string; at: string | null }) {
  return (
    <span className="whitespace-nowrap">
      {what} <span className={at ? 'font-mono tabular-nums' : undefined}>{at ? formatDate(at) : 'Not yet'}</span>
    </span>
  )
}

/** D-92 §1, §3: the assessment date, then when each source Summary rests on was last read, all from
 *  the backend's `read_dates`. After a failed rebuild the Assessed date is in the warning tone with
 *  the build warning in its hover (the previous snapshot is shown). */
function ReadLine({ assessed, dates }: { assessed: string; dates: ReadDates }) {
  const date = formatDate(assessed)
  return (
    <span className="inline-flex flex-wrap items-center gap-x-4 gap-y-1">
      {dates.rebuild_failed ? (
        <CellTip
          inline
          text={`${dates.rebuild_warning ?? 'The last rebuild failed; showing the previous snapshot'}.`}
        >
          <span className="inline-flex items-center gap-1 font-medium text-warning">
            <StatusIcon tone="warning" />
            Assessed <span className="font-mono tabular-nums">{date}</span>
          </span>
        </CellTip>
      ) : (
        <span className="whitespace-nowrap">
          Assessed <span className="font-mono tabular-nums">{date}</span>
        </span>
      )}
      <ReadDate what="Evidence refreshed" at={dates.evidence} />
      <ReadDate what="Vulnerabilities read" at={dates.vulnerabilities} />
      <ReadDate what="Jira imported" at={dates.jira} />
    </span>
  )
}

/**
 * Summary, the leadership view (D-46, D-53, D-55, D-91): how exposed we are, and when it gets
 * worse. Roadmap at a glance beside Unplanned work, then Customer-facing and Internal-facing exposure
 * beside each other (with their CVE counts), then Risk by criticality beside By team (D-93). Every number comes
 * from `GET /report/home` (domain/home.py, domain/vulnerabilities.py); this page only lays it out.
 */
export function SummaryPage() {
  const [state, update] = usePreservedViewState('summary', { team_id: '', internal_all: '' })
  const q = useHome({ team_id: state.team_id || undefined })
  const data = q.data
  const teams = data?.meta.teams ?? []
  const active: ActiveFilter[] = []
  if (state.team_id)
    active.push({
      key: 'team',
      label: `Team: ${teams.find((t) => t.team_id === state.team_id)?.display_name ?? state.team_id}`,
      onRemove: () => update({ team_id: '' }),
    })
  const clear = () => update({ team_id: '', internal_all: '' })
  return (
    <div className="space-y-4">
      <PageHeader
        title="Summary"
        wide
        description={
          data ? (
            <ReadLine assessed={data.meta.assessment_date} dates={data.read_dates} />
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
              onChange: (v) => update({ team_id: v }),
              options: [{ value: '', label: 'All teams' }, ...teams.map((t) => ({ value: t.team_id, label: t.display_name }))],
            },
          ]}
        />
        <ActiveFilters filters={active} onClearAll={clear} />
      </Toolbar>
      {!data ? (
        q.error ? (
          <LoadFailed what="Summary" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <div aria-busy className="space-y-4">
            <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_15rem]">
              <SkeletonBlock lines={4} />
              <SkeletonBlock lines={4} />
            </div>
            <div className="grid gap-4 xl:grid-cols-2">
              <SkeletonBlock lines={5} />
              <SkeletonBlock lines={5} />
            </div>
            <div className="grid gap-4 xl:grid-cols-[3fr_2fr]">
              <SkeletonBlock lines={5} />
              <SkeletonBlock lines={5} />
            </div>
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
            Add the first in Inventory; Summary then shows their support dates and risk.
          </EmptyNothing>
        )
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_15rem]">
            <RoadmapGlancePanel tiles={data.glance} team_id={state.team_id} />
            <UnplannedWorkPanel data={data.unplanned} team_id={state.team_id} jiraRead={data.read_dates.jira} />
          </div>
          {/* D-91 §1: side by side from 1280 (M69): at 1024 the band heads and exposure cells had no room. */}
          {/* D-93: the exposure panels come second, halves from 1280; each row's panels share its height. */}
          <div className="grid gap-4 xl:grid-cols-2">
            <ExposurePanel
              id="home-customer-facing"
              title="Customer-facing exposure"
              tip={TOOLTIPS.customerFacing}
              data={data.customer_facing}
              team_id={state.team_id}
              empty="No service is marked customer-facing"
            />
            <ExposurePanel
              id="home-internal-facing"
              title="Internal-facing exposure"
              tip={TOOLTIPS.internalFacing}
              data={data.internal_facing}
              team_id={state.team_id}
              empty="No service is marked internal-facing (Customer-facing No)"
              limit
              expanded={state.internal_all === '1'}
              onExpand={(on) => update({ internal_all: on ? '1' : '' })}
            />
          </div>
          {/* D-91 §1: side by side from 1280 (M69); compact rows (D-93). */}
          <div className="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <RiskByCriticalityPanel rows={data.risk_by_criticality} team_id={state.team_id} />
            <ByTeamPanel rows={data.by_team} team_id={state.team_id} jiraRead={data.read_dates.jira} />
          </div>
        </>
      )}
    </div>
  )
}
