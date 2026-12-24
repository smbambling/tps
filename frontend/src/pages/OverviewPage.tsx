import { Fragment, useEffect } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { usePlatformsView, useServicesView, useSoftwareView } from '@/api/queries'
import type { EvaluatedInstallation, SnapshotMeta } from '@/api/types'
import { ColumnHeader, LifecycleBadge, RollupBadges, RunwayCell, VersionCell } from '@/components/report/badges'
import { ExpandButton, NeedsAttention, Pager, TeamFilter } from '@/components/report/controls'
import { InstallationRows } from '@/components/report/InstallationRows'
import { TOOLTIPS } from '@/components/report/tooltips'
import { WhereToFocus } from '@/components/report/WhereToFocus'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  preservedSearch,
  useExpandedRows,
  usePreservedScroll,
  usePreservedViewState,
} from '@/hooks/usePreservedViewState'

const TABS = [
  { value: 'platforms', label: 'Platforms' },
  { value: 'services', label: 'Services' },
  { value: 'software', label: 'Software' },
] as const
type Tab = (typeof TABS)[number]['value']

const DEFAULTS = { team_id: '', page: '1', open: '', focus_all: '' }

function useTabState(tab: Tab) {
  const [state, update] = usePreservedViewState(`overview:${tab}`, DEFAULTS)
  const [open, toggle] = useExpandedRows(state, update)
  const params = { team_id: state.team_id || undefined, page: Number(state.page) || 1 }
  return { state, update, open, toggle, params }
}

export function OverviewPage() {
  const { tab = 'platforms' } = useParams()
  const navigate = useNavigate()
  const active = (TABS.some((t) => t.value === tab) ? tab : 'platforms') as Tab

  useEffect(() => sessionStorage.setItem('tps:overview:tab', active), [active])

  return (
    <div className="space-y-3">
      <Tabs
        value={active}
        onValueChange={(v) => navigate(`/overview/${v}${preservedSearch(`overview:${v}`)}`)}
      >
        <TabsList>
          {TABS.map((t) => (
            <TabsTrigger key={t.value} value={t.value}>
              {t.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {active === 'platforms' && <PlatformsTab />}
      {active === 'services' && <ServicesTab />}
      {active === 'software' && <SoftwareTab />}
    </div>
  )
}

function Toolbar({
  meta,
  team,
  onTeam,
  children,
}: {
  meta: SnapshotMeta | undefined
  team: string
  onTeam: (t: string) => void
  children?: React.ReactNode
}) {
  return (
    <div className="flex flex-wrap items-center gap-4">
      <TeamFilter teams={meta?.teams ?? []} value={team} onChange={onTeam} />
      {children}
    </div>
  )
}

function Loading({ error }: { error: Error | null }) {
  if (error) return <p role="alert" className="text-sm text-destructive">{error.message}</p>
  return <p className="text-sm text-muted-foreground">Loading…</p>
}

function SummaryHeads({ first }: { first: string }) {
  return (
    <TableRow>
      <TableHead className="w-6" />
      <TableHead>{first}</TableHead>
      <TableHead>
        <ColumnHeader tip={TOOLTIPS.team}>Team</ColumnHeader>
      </TableHead>
      <TableHead>
        <ColumnHeader tip={TOOLTIPS.version}>Version</ColumnHeader>
      </TableHead>
      <TableHead>
        <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
      </TableHead>
      <TableHead>
        <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
      </TableHead>
    </TableRow>
  )
}

/** Integrated suites show their software inline instead of expanding into duplicate rows. */
function InlineVersions({ installations }: { installations: EvaluatedInstallation[] }) {
  const items = installations.filter((i) => i.kind === 'software')
  return (
    <span className="inline-flex flex-wrap gap-x-3">
      {items.map((i) => (
        <span key={i.installation_id} className="inline-flex items-center gap-1 text-xs">
          <span className="text-muted-foreground">{i.product_display_name}</span>
          <VersionCell inst={i} />
        </span>
      ))}
    </span>
  )
}

function UpdateMark({ show }: { show: boolean }) {
  return show ? (
    <span className="text-xs text-amber-700" aria-label="update available">
      ↑ update
    </span>
  ) : null
}

function PlatformsTab() {
  const { state, update, open, toggle, params } = useTabState('platforms')
  const q = usePlatformsView(params)
  usePreservedScroll('overview:platforms', q.isSuccess)
  const data = q.data
  return (
    <div className="space-y-3">
      <Toolbar meta={data?.meta} team={state.team_id} onTeam={(t) => update({ team_id: t, page: '1' })}>
        {data && <RollupBadges rollup={data.platform_rollup} label="Platforms" />}
        {data && <RollupBadges rollup={data.installation_rollup} label="Installations" />}
      </Toolbar>
      {!data ? (
        <Loading error={q.error} />
      ) : (
        <>
          <div className="grid gap-3 lg:grid-cols-2">
            <NeedsAttention items={data.needs_attention} />
            <WhereToFocus
              items={data.where_to_focus}
              showAll={state.focus_all === '1'}
              onShowAll={(v) => update({ focus_all: v ? '1' : '' })}
            />
          </div>
          <Table>
            <TableHeader>
              <SummaryHeads first="Platform" />
            </TableHeader>
            <TableBody>
              {data.rows.map((p) => {
                const isOpen = p.expandable && open.has(p.platform_id)
                return (
                  <Fragment key={p.platform_id}>
                    <TableRow>
                      <TableCell>
                        {p.expandable && p.installations.length > 0 && (
                          <ExpandButton open={isOpen} onToggle={() => toggle(p.platform_id)} label={p.display_name} />
                        )}
                      </TableCell>
                      <TableCell className="font-medium">
                        <Link to={`/edit/platform/${encodeURIComponent(p.platform_id)}`} className="hover:underline">
                          {p.display_name}
                        </Link>
                      </TableCell>
                      <TableCell className="text-xs">{p.team_name}</TableCell>
                      <TableCell>
                        {p.expandable ? <UpdateMark show={p.has_confirmed_update} /> : <InlineVersions installations={p.installations} />}
                      </TableCell>
                      <TableCell>
                        <LifecycleBadge status={p.lifecycle_status} />
                      </TableCell>
                      <TableCell>
                        <RunwayCell band={p.support_ends_band} date={p.earliest_support_end_date} />
                      </TableCell>
                    </TableRow>
                    {isOpen && <InstallationRows installations={p.installations} colSpanBefore={1} />}
                  </Fragment>
                )
              })}
            </TableBody>
          </Table>
          <Pager page={data.page} onPage={(n) => update({ page: String(n) })} />
        </>
      )}
    </div>
  )
}

function ServicesTab() {
  const { state, update, open, toggle, params } = useTabState('services')
  const q = useServicesView(params)
  usePreservedScroll('overview:services', q.isSuccess)
  const data = q.data
  return (
    <div className="space-y-3">
      <Toolbar meta={data?.meta} team={state.team_id} onTeam={(t) => update({ team_id: t, page: '1' })}>
        {data && <RollupBadges rollup={data.service_rollup} label="Services" />}
        {data && <RollupBadges rollup={data.installation_rollup} label="Installations" />}
      </Toolbar>
      {!data ? (
        <Loading error={q.error} />
      ) : (
        <>
          <div className="grid gap-3 lg:grid-cols-2">
            <NeedsAttention items={data.needs_attention} />
            <WhereToFocus
              items={data.where_to_focus}
              showAll={state.focus_all === '1'}
              onShowAll={(v) => update({ focus_all: v ? '1' : '' })}
            />
          </div>
          <Table>
            <TableHeader>
              <SummaryHeads first="Service / instance" />
            </TableHeader>
            <TableBody>
              {data.rows.map((s) => {
                const sOpen = open.has(s.service_id)
                return (
                  <Fragment key={s.service_id}>
                    <TableRow>
                      <TableCell>
                        {s.instances.length > 0 && (
                          <ExpandButton open={sOpen} onToggle={() => toggle(s.service_id)} label={s.display_name} />
                        )}
                      </TableCell>
                      <TableCell className="font-medium">
                        <Link to={`/edit/service/${encodeURIComponent(s.service_id)}`} className="hover:underline">
                          {s.display_name}
                        </Link>
                      </TableCell>
                      <TableCell className="text-xs">{s.team_name}</TableCell>
                      <TableCell>
                        <UpdateMark show={s.has_confirmed_update} />
                      </TableCell>
                      <TableCell>
                        <LifecycleBadge status={s.lifecycle_status} />
                      </TableCell>
                      <TableCell>
                        <RunwayCell band={s.support_ends_band} date={s.earliest_support_end_date} />
                      </TableCell>
                    </TableRow>
                    {sOpen &&
                      s.instances.map((i) => {
                        const key = `${s.service_id}/${i.instance_id}`
                        const iOpen = open.has(key)
                        return (
                          <Fragment key={key}>
                            <TableRow className="bg-muted/20">
                              <TableCell>
                                {i.installations.length > 0 && (
                                  <ExpandButton open={iOpen} onToggle={() => toggle(key)} label={i.display_name} />
                                )}
                              </TableCell>
                              <TableCell className="pl-5">
                                <Link
                                  to={`/edit/service/${encodeURIComponent(s.service_id)}?instance=${encodeURIComponent(i.instance_id)}`}
                                  className="hover:underline"
                                >
                                  {i.display_name}
                                </Link>
                                <span className="ml-2 text-xs text-muted-foreground" title={TOOLTIPS.host}>
                                  on {i.hosting_platform_name}
                                </span>
                                {i.profile_shared_with.length > 0 && (
                                  <span
                                    className="ml-2 text-xs text-muted-foreground"
                                    title={TOOLTIPS.sharedProfile}
                                    aria-label={`shares profile with ${i.profile_shared_with.join(', ')}`}
                                  >
                                    ⇄ {i.profile_shared_with.length}
                                  </span>
                                )}
                              </TableCell>
                              <TableCell />
                              <TableCell>
                                <UpdateMark show={i.has_confirmed_update} />
                              </TableCell>
                              <TableCell>
                                <LifecycleBadge status={i.lifecycle_status} />
                              </TableCell>
                              <TableCell>
                                <RunwayCell band={i.support_ends_band} date={i.earliest_support_end_date} />
                              </TableCell>
                            </TableRow>
                            {iOpen && <InstallationRows installations={i.installations} indent={2} colSpanBefore={1} />}
                          </Fragment>
                        )
                      })}
                  </Fragment>
                )
              })}
            </TableBody>
          </Table>
          <Pager page={data.page} onPage={(n) => update({ page: String(n) })} />
        </>
      )}
    </div>
  )
}

function SoftwareTab() {
  const { state, update, open, toggle, params } = useTabState('software')
  const q = useSoftwareView(params)
  usePreservedScroll('overview:software', q.isSuccess)
  const data = q.data
  return (
    <div className="space-y-3">
      <Toolbar meta={data?.meta} team={state.team_id} onTeam={(t) => update({ team_id: t, page: '1' })}>
        {data && <RollupBadges rollup={data.installation_rollup} label="Installations" />}
      </Toolbar>
      {!data ? (
        <Loading error={q.error} />
      ) : (
        <>
          <NeedsAttention items={data.needs_attention} />
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-6" />
                <TableHead>Product</TableHead>
                <TableHead>
                  <ColumnHeader tip={TOOLTIPS.installCount}>Installs</ColumnHeader>
                </TableHead>
                <TableHead>
                  <ColumnHeader tip={`${TOOLTIPS.mostAtRisk} ${TOOLTIPS.version}`}>Version</ColumnHeader>
                </TableHead>
                <TableHead>
                  <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
                </TableHead>
                <TableHead>
                  <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.rows.map((r) => {
                const isOpen = open.has(r.product_id)
                const m = r.most_at_risk
                return (
                  <Fragment key={r.product_id}>
                    <TableRow>
                      <TableCell>
                        <ExpandButton open={isOpen} onToggle={() => toggle(r.product_id)} label={r.display_name} />
                      </TableCell>
                      <TableCell className="font-medium">{r.display_name}</TableCell>
                      <TableCell className="text-xs">{r.installation_count}</TableCell>
                      <TableCell>
                        <VersionCell inst={m} />
                      </TableCell>
                      <TableCell>
                        <LifecycleBadge status={m.lifecycle_status} />
                      </TableCell>
                      <TableCell>
                        <RunwayCell band={m.support_ends_band} date={m.support_end_date} rule={m.support_end_rule} provider={m.lifecycle_provider} />
                      </TableCell>
                    </TableRow>
                    {isOpen &&
                      r.installations.map((u) => (
                        <TableRow key={`${u.owner_type}:${u.owner_id}:${u.installation.installation_id}`} className="bg-muted/30">
                          <TableCell />
                          <TableCell className="pl-5 text-sm" colSpan={2}>
                            {u.service_display_name ? `${u.service_display_name} · ` : ''}
                            {u.owner_display_name}
                          </TableCell>
                          <TableCell>
                            <VersionCell inst={u.installation} />
                          </TableCell>
                          <TableCell>
                            <LifecycleBadge status={u.installation.lifecycle_status} />
                          </TableCell>
                          <TableCell>
                            <RunwayCell
                              band={u.installation.support_ends_band}
                              date={u.installation.support_end_date}
                              rule={u.installation.support_end_rule}
                              provider={u.installation.lifecycle_provider}
                            />
                          </TableCell>
                        </TableRow>
                      ))}
                  </Fragment>
                )
              })}
            </TableBody>
          </Table>
          <Pager page={data.page} onPage={(n) => update({ page: String(n) })} />
        </>
      )}
    </div>
  )
}
