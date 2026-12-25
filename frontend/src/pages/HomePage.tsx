import { useHome } from '@/api/queries'
import type { SummaryCard } from '@/api/types'
import { PageHeader, Toolbar } from '@/components/page/Page'
import { LoadFailed, SkeletonBlock, SkeletonCards } from '@/components/page/States'
import { NeedsAttention } from '@/components/report/controls'
import { SummaryCards } from '@/components/report/SummaryCards'
import { WhereToFocus } from '@/components/report/WhereToFocus'
import { ActiveFilters, AddFilter } from '@/components/table/toolkit'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate } from '@/lib/format'

/** A Home card opens the Overview tab holding its records, filtered to its status. */
function cardHref(card: SummaryCard, team: string): string {
  const tab = card.parts.some((p) => p.kind === 'platform') || card.count === 0 ? 'platforms' : 'services'
  const params = new URLSearchParams({ status: card.status })
  if (team) params.set('team_id', team)
  return `/overview/${tab}?${params}`
}

/**
 * Home (D-29, D-30): summary cards, Where to focus across platforms and services in the
 * backend's order, then Needs attention as the full list of findings.
 */
export function HomePage() {
  const [state, update] = usePreservedViewState('home', { team_id: '', focus_all: '' })
  const q = useHome(state.team_id || undefined)
  const data = q.data
  const teams = data?.meta.teams ?? []
  return (
    <div className="max-w-6xl space-y-4">
      <PageHeader
        title="Home"
        description={data ? `Assessed ${formatDate(data.meta.assessment_date)}` : undefined}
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
        <ActiveFilters
          filters={
            state.team_id
              ? [
                  {
                    key: 'team',
                    label: `Team: ${teams.find((t) => t.team_id === state.team_id)?.display_name ?? state.team_id}`,
                    onRemove: () => update({ team_id: '' }),
                  },
                ]
              : []
          }
          onClearAll={() => update({ team_id: '' })}
        />
      </Toolbar>
      {!data ? (
        q.error ? (
          <LoadFailed what="Home" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <>
            <SkeletonCards />
            <SkeletonBlock lines={5} />
          </>
        )
      ) : (
        <>
          <SummaryCards cards={data.summary} of="platforms and services" href={(c) => cardHref(c, state.team_id)} />
          <WhereToFocus
            items={data.where_to_focus}
            showAll={state.focus_all === '1'}
            onShowAll={(v) => update({ focus_all: v ? '1' : '' })}
            inlineFindings={false}
          />
          <NeedsAttention items={data.needs_attention} />
        </>
      )}
    </div>
  )
}
