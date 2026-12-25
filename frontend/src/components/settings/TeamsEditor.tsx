import { PlusIcon } from 'lucide-react'
import { useState } from 'react'

import { useTeams } from '@/api/queries'
import type { Team, TeamDraft } from '@/api/types'
import { useSuggestedId } from '@/components/inventory/draft'
import { TextField } from '@/components/inventory/fields'
import { RecordPanel } from '@/components/inventory/RecordPanel'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/** Teams list + side form (Settings). */
export function TeamsEditor() {
  const teams = useTeams()
  const [selected, setSelected] = useState<string | null>(null) // null = new
  const [nonce, setNonce] = useState(0)
  const team = teams.data?.find((t) => t.team_id === selected) ?? null

  return (
    <div className="grid max-w-5xl gap-4 md:grid-cols-[16rem_1fr]">
      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Teams</h2>
          <Button size="sm" variant="outline" onClick={() => (setSelected(null), setNonce((n) => n + 1))}>
            <PlusIcon /> New team
          </Button>
        </div>
        <ul className="space-y-0.5 text-sm">
          {(teams.data ?? []).map((t) => (
            <li key={t.team_id}>
              <button
                type="button"
                className={cn(
                  'w-full rounded px-2 py-1 text-left hover:bg-surface-muted',
                  t.team_id === selected && 'bg-neutral-subtle font-medium',
                )}
                onClick={() => (setSelected(t.team_id), setNonce((n) => n + 1))}
              >
                {t.display_name}
              </button>
            </li>
          ))}
        </ul>
        <p className="text-xs text-text-muted">Removing a team leaves its platforms and services unassigned.</p>
      </section>
      <TeamForm
        key={`${selected ?? 'new'}:${nonce}:${team?.meta.revision ?? 0}`}
        team={team}
        onSaved={(id) => (setSelected(id), setNonce((n) => n + 1))}
        onRemoved={() => (setSelected(null), setNonce((n) => n + 1))}
        onReload={async () => (await teams.refetch(), setNonce((n) => n + 1))}
      />
    </div>
  )
}

function TeamForm({
  team,
  onSaved,
  onRemoved,
  onReload,
}: {
  team: Team | null
  onSaved: (id: string) => void
  onRemoved: () => void
  onReload: () => void
}) {
  const [draft, setDraft] = useState<TeamDraft>(
    team ? { team_id: team.team_id, display_name: team.display_name } : { team_id: '', display_name: '' },
  )
  const base = team?.meta.revision ?? 0
  const suggest = useSuggestedId({
    enabled: base === 0,
    kind: 'team',
    name: draft.display_name,
    onSuggest: (team_id) => setDraft((d) => ({ ...d, team_id })),
  })
  return (
    <RecordPanel
      title={team ? `Edit ${team.display_name}` : 'New team'}
      targetType="team"
      targetId={draft.team_id}
      baseRevision={base}
      draft={draft}
      name={team?.display_name ?? ''}
      onSaved={onSaved}
      onRemoved={onRemoved}
      onReload={onReload}
    >
      <div className="grid grid-cols-2 gap-3">
        <TextField
          label="Name"
          value={draft.display_name}
          onChange={(v) => setDraft((d) => ({ ...d, display_name: v }))}
        />
        <TextField
          label="ID"
          value={draft.team_id}
          disabled={base > 0}
          hint={base > 0 ? 'Locked after the first save.' : 'Generated from the name.'}
          onChange={(v) => {
            suggest.markTouched()
            setDraft((d) => ({ ...d, team_id: v }))
          }}
        />
      </div>
    </RecordPanel>
  )
}
