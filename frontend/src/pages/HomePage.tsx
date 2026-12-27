import { useHome } from '@/api/queries'
import type { RecordKind, SummaryCard } from '@/api/types'
import { PageHeader, Toolbar } from '@/components/page/Page'
import { LoadFailed, Skeleton, SkeletonBlock, SkeletonCards } from '@/components/page/States'
import { NeedsAttention } from '@/components/report/controls'
import { SummaryCards } from '@/components/report/SummaryCards'
import { WhereToFocus } from '@/components/report/WhereToFocus'
import { ActiveFilters, AddFilter, type ActiveFilter } from '@/components/table/toolkit'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { formatDate } from '@/lib/format'

const KINDS = [
  { value: '', label: 'All', of: 'platforms and services' },
  { value: 'platform', label: 'Platforms', of: 'platforms' },
  { value: 'service', label: 'Services', of: 'services' },
] as const

/** A Home card opens the Overview tab holding its records, filtered to its status. */
function cardHref(card: SummaryCard, team: string): string {
  const tab = card.parts.some((p) => p.kind === 'platform') || card.count === 0 ? 'platforms' : 'services'
  const params = new URLSearchParams({ status: card.status })
  if (team) params.set('team_id', team)
  return `/overview/${tab}?${params}`
}

/**
 * Home (D-29, D-41): summary cards, Where to focus across platforms and services in the
 * backend's order and paging, then Needs attention as the full list of findings. The only
 * page with these two lists; Overview links here with the same team and kind.
 */
export function HomePage() {
  const [state, update] = usePreservedViewState('home', { team_id: '', kind: '', focus_all: '', focus_page: '1' })
  const kind = KINDS.find((k) => k.value === state.kind) ?? KINDS[0]
  const q = useHome({
    team_id: state.team_id || undefined,
    kind: (kind.value || undefined) as RecordKind | undefined,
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
  if (kind.value)
    active.push({ key: 'kind', label: `Kind: ${kind.label}`, onRemove: () => update({ kind: '', focus_page: '1' }) })
  return (
    <div className="max-w-6xl space-y-4">
      <PageHeader
        title="Home"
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
            {
              key: 'kind',
              label: 'Kind',
              value: kind.value,
              onChange: (v) => update({ kind: v, focus_page: '1' }),
              options: KINDS.map((k) => ({ value: k.value, label: k.label })),
            },
          ]}
        />
        <ActiveFilters filters={active} onClearAll={() => update({ team_id: '', kind: '', focus_page: '1' })} />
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
          <SummaryCards cards={data.summary} of={kind.of} href={(c) => cardHref(c, state.team_id)} />
          <WhereToFocus
            items={data.where_to_focus}
            count={data.focus_count}
            page={data.focus_page}
            onPage={(n) => update({ focus_page: String(n) })}
            showAll={state.focus_all === '1'}
            onShowAll={(v) => update({ focus_all: v ? '1' : '', focus_page: '1' })}
            inlineFindings={false}
          />
          <NeedsAttention items={data.needs_attention} count={data.needs_attention_count} />
        </>
      )}
    </div>
  )
}
