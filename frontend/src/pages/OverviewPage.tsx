import { PencilIcon, PlusIcon } from 'lucide-react'
import { Fragment, useEffect, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { useLabels, usePlatformsView, useServicesView, useSoftwareView } from '@/api/queries'
import type { EvaluatedInstallation, SnapshotMeta, SummaryCard, SummaryStatus } from '@/api/types'
import { LinkButton } from '@/components/page/LinkButton'
import { PageHeader, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonCards, SkeletonTable } from '@/components/page/States'
import {
  ColumnHeader,
  DeprecatedChartTag,
  LifecycleBadge,
  RunwayCell,
  UpdatesCount,
  VersionCell,
} from '@/components/report/badges'
import { ExpandButton, NeedsAttention, Pager } from '@/components/report/controls'
import { InstallationRows } from '@/components/report/InstallationRows'
import { SummaryCards } from '@/components/report/SummaryCards'
import { TOOLTIPS } from '@/components/report/tooltips'
import { WhereToFocus } from '@/components/report/WhereToFocus'
import {
  ActiveFilters,
  AddFilter,
  IconAction,
  SortableHead,
  TableSettings,
  type ActiveFilter,
  type ColumnDef,
} from '@/components/table/toolkit'
import { sortRows, useTableSettings } from '@/components/table/tableState'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  preservedSearch,
  readStored,
  useExpandedRows,
  usePreservedScroll,
  usePreservedViewState,
} from '@/hooks/usePreservedViewState'
import {
  catalogEditHref,
  platformEditHref,
  platformHref,
  productHref,
  serviceEditHref,
  serviceHref,
} from '@/lib/routes'

const TABS = [
  { value: 'platforms', label: 'Platforms' },
  { value: 'services', label: 'Services' },
  { value: 'software', label: 'Software' },
] as const
type Tab = (typeof TABS)[number]['value']

const DEFAULTS = { team_id: '', status: '', page: '1', open: '', focus_all: '', sort: '' }
const STATUSES: SummaryStatus[] = ['red', 'amber', 'update', 'gray']

function useTabState(tab: Tab) {
  const [state, update] = usePreservedViewState(`overview:${tab}`, DEFAULTS)
  const [open, toggle] = useExpandedRows(state, update)
  const status = STATUSES.includes(state.status as SummaryStatus) ? (state.status as SummaryStatus) : undefined
  const params = { team_id: state.team_id || undefined, page: Number(state.page) || 1, status }
  return { state, update, open, toggle, params, status }
}

/** Switching tabs restores the target tab's view but carries the team and status filters. */
function tabHref(tab: Tab, from: { team_id: string; status: string }): string {
  const params = new URLSearchParams(preservedSearch(`overview:${tab}`))
  const stored = readStored(`overview:${tab}`)
  for (const k of ['team_id', 'status'] as const) {
    if (from[k]) params.set(k, from[k])
    else params.delete(k)
    if ((stored[k] ?? '') !== from[k]) params.delete('page')
  }
  const qs = params.toString()
  return `/overview/${tab}${qs ? `?${qs}` : ''}`
}

export function OverviewPage() {
  const { tab = 'platforms' } = useParams()
  const navigate = useNavigate()
  const active = (TABS.some((t) => t.value === tab) ? tab : 'platforms') as Tab

  useEffect(() => sessionStorage.setItem('tps:overview:tab', active), [active])

  return (
    <div className="space-y-4">
      <PageHeader title="Overview" />
      <Tabs
        value={active}
        onValueChange={(v) => {
          const cur = readStored(`overview:${active}`)
          navigate(tabHref(v as Tab, { team_id: cur.team_id ?? '', status: cur.status ?? '' }))
        }}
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

type TabState = ReturnType<typeof useTabState>

/** Cards, then "+ Filter" (Team), active filters with Clear all, and table settings. */
function TabToolbar({
  t,
  meta,
  summary,
  of,
  columns,
  settings,
}: {
  t: TabState
  meta: SnapshotMeta | undefined
  summary: SummaryCard[] | undefined
  of: string
  columns: ColumnDef[]
  settings: ReturnType<typeof useTableSettings>
}) {
  const { label } = useLabels()
  const teams = meta?.teams ?? []
  const filters: ActiveFilter[] = []
  if (t.state.team_id)
    filters.push({
      key: 'team',
      label: `Team: ${teams.find((x) => x.team_id === t.state.team_id)?.display_name ?? t.state.team_id}`,
      onRemove: () => t.update({ team_id: '', page: '1' }),
    })
  if (t.status)
    filters.push({
      key: 'status',
      label: `Status: ${label('SummaryStatus', t.status)}`,
      onRemove: () => t.update({ status: '', page: '1' }),
    })
  return (
    <>
      {summary ? (
        <SummaryCards
          cards={summary}
          of={of}
          active={t.status ?? null}
          onSelect={(s) => t.update({ status: s ?? '', page: '1' })}
        />
      ) : (
        <SkeletonCards />
      )}
      <Toolbar>
        <AddFilter
          groups={[
            {
              key: 'team',
              label: 'Team',
              value: t.state.team_id,
              onChange: (v) => t.update({ team_id: v, page: '1' }),
              options: [{ value: '', label: 'All teams' }, ...teams.map((x) => ({ value: x.team_id, label: x.display_name }))],
            },
            {
              key: 'status',
              label: 'Status',
              value: t.state.status,
              onChange: (v) => t.update({ status: v, page: '1' }),
              options: [{ value: '', label: 'Any status' }, ...STATUSES.map((s) => ({ value: s, label: label('SummaryStatus', s) }))],
            },
          ]}
        />
        <ActiveFilters filters={filters} onClearAll={() => t.update({ team_id: '', status: '', page: '1' })} />
        <span className="ml-auto">
          <TableSettings columns={columns} settings={settings} />
        </span>
      </Toolbar>
    </>
  )
}

/** Nothing yet vs no matches (DESIGN.md §7). */
function Empty({ t, nothing }: { t: TabState; nothing: ReactNode }) {
  if (t.state.team_id || t.status) return <EmptyNoMatches onClear={() => t.update({ team_id: '', status: '', page: '1' })} />
  return <>{nothing}</>
}

/** Column sorting only when every row is on one page, so it never sorts a partial list. */
function useSort(t: TabState, total: number, pageSize: number) {
  const enabled = total <= pageSize
  return { sort: enabled ? t.state.sort : '', enabled, onSort: (s: string) => t.update({ sort: s }) }
}

function NameHead({ label, s }: { label: string; s: ReturnType<typeof useSort> }) {
  return s.enabled ? (
    <SortableHead column="name" sort={s.sort} onSort={s.onSort}>
      {label}
    </SortableHead>
  ) : (
    <TableHead>{label}</TableHead>
  )
}

function TeamHead({ s }: { s: ReturnType<typeof useSort> }) {
  const content = <ColumnHeader tip={TOOLTIPS.team}>Team</ColumnHeader>
  return s.enabled ? (
    <SortableHead column="team" sort={s.sort} onSort={s.onSort}>
      {content}
    </SortableHead>
  ) : (
    <TableHead>{content}</TableHead>
  )
}

function StatusHeads({ show }: { show: (c: string) => boolean }) {
  return (
    <>
      {show('version') && (
        <TableHead>
          <ColumnHeader tip={TOOLTIPS.version}>Version</ColumnHeader>
        </TableHead>
      )}
      {show('lifecycle') && (
        <TableHead>
          <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
        </TableHead>
      )}
      <TableHead>
        <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
      </TableHead>
      <TableHead className="w-10">
        <span className="sr-only">Actions</span>
      </TableHead>
    </>
  )
}

/** Integrated suites show their software inline instead of expanding into duplicate rows. */
function InlineVersions({ installations }: { installations: EvaluatedInstallation[] }) {
  const items = installations.filter((i) => i.kind === 'software')
  // D-39: a suite with a single product shows its version alone; the row already names it.
  const named = items.length > 1
  return (
    <span className="inline-flex flex-wrap gap-x-3">
      {items.map((i) => (
        <span key={i.installation_id} className="inline-flex items-center gap-1 text-xs">
          {named && <span className="text-text-muted">{i.product_display_name}</span>}
          <VersionCell inst={i} />
        </span>
      ))}
    </span>
  )
}

const OWNER_COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Name', hideable: false },
  { key: 'team', label: 'Team' },
  { key: 'version', label: 'Version' },
  { key: 'lifecycle', label: 'Lifecycle' },
  { key: 'support', label: 'Support ends', hideable: false },
]

/** Columns after the name, for child rows. */
function childColumns(show: (c: string) => boolean): string[] {
  return [...(show('team') ? ['team'] : []), ...(show('version') ? ['version'] : []), ...(show('lifecycle') ? ['lifecycle'] : []), 'support', 'actions']
}

function PlatformsTab() {
  const t = useTabState('platforms')
  const q = usePlatformsView(t.params)
  const settings = useTableSettings('overview:platforms')
  usePreservedScroll('overview:platforms', q.isSuccess)
  const data = q.data
  const s = useSort(t, data?.page.total ?? 0, data?.page.page_size ?? 0)
  const { show } = settings
  const rows = data ? sortRows(data.rows, s.sort, (p, c) => (c === 'team' ? p.team_name : p.display_name)) : []
  return (
    <div className="space-y-4">
      <TabToolbar t={t} meta={data?.meta} summary={data?.summary} of="platforms" columns={OWNER_COLUMNS} settings={settings} />
      {!data ? (
        q.error ? (
          <LoadFailed what="platforms" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable />
        )
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            <NeedsAttention items={data.needs_attention} />
            <WhereToFocus
              items={data.where_to_focus}
              showAll={t.state.focus_all === '1'}
              onShowAll={(v) => t.update({ focus_all: v ? '1' : '' })}
            />
          </div>
          {data.rows.length === 0 ? (
            <Empty
              t={t}
              nothing={
                <EmptyNothing
                  title="No platforms yet"
                  action={
                    <LinkButton to="/edit/platform/new" size="sm">
                      <PlusIcon /> New platform
                    </LinkButton>
                  }
                >
                  Add the first platform, or import components from Jira.
                </EmptyNothing>
              }
            />
          ) : (
            <Table density={settings.density} {...settings.fit(['team'])}>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-8" />
                  <NameHead label="Platform" s={s} />
                  {show('team') && <TeamHead s={s} />}
                  <StatusHeads show={show} />
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((p) => {
                  const isOpen = p.expandable && t.open.has(p.platform_id)
                  return (
                    <Fragment key={p.platform_id}>
                      <TableRow>
                        <TableCell>
                          {p.expandable && p.installations.length > 0 && (
                            <ExpandButton open={isOpen} onToggle={() => t.toggle(p.platform_id)} label={p.display_name} />
                          )}
                        </TableCell>
                        <TableCell className="font-medium">
                          <Link to={platformHref(p.platform_id)} className="hover:underline">
                            {p.display_name}
                          </Link>
                        </TableCell>
                        {show('team') && <TableCell className="text-text-muted">{p.team_name}</TableCell>}
                        {show('version') && (
                          <TableCell>
                            {p.expandable ? (
                              <UpdatesCount count={p.update_count} items={p.updates} name={p.display_name} />
                            ) : (
                              <InlineVersions installations={p.installations} />
                            )}
                          </TableCell>
                        )}
                        {show('lifecycle') && (
                          <TableCell>
                            <LifecycleBadge status={p.lifecycle_status} />
                          </TableCell>
                        )}
                        <TableCell>
                          <RunwayCell band={p.support_ends_band} date={p.earliest_support_end_date} />
                        </TableCell>
                        <TableCell>
                          <IconAction label={`Edit ${p.display_name}`} to={platformEditHref(p.platform_id)}>
                            <PencilIcon />
                          </IconAction>
                        </TableCell>
                      </TableRow>
                      {isOpen && <InstallationRows installations={p.installations} columns={childColumns(show)} />}
                    </Fragment>
                  )
                })}
              </TableBody>
            </Table>
          )}
          <Pager page={data.page} onPage={(n) => t.update({ page: String(n) })} />
        </>
      )}
    </div>
  )
}

function ServicesTab() {
  const t = useTabState('services')
  const q = useServicesView(t.params)
  const settings = useTableSettings('overview:services')
  usePreservedScroll('overview:services', q.isSuccess)
  const data = q.data
  const s = useSort(t, data?.page.total ?? 0, data?.page.page_size ?? 0)
  const { show } = settings
  const rows = data ? sortRows(data.rows, s.sort, (r, c) => (c === 'team' ? r.team_name : r.display_name)) : []
  return (
    <div className="space-y-4">
      <TabToolbar t={t} meta={data?.meta} summary={data?.summary} of="services" columns={OWNER_COLUMNS} settings={settings} />
      {!data ? (
        q.error ? (
          <LoadFailed what="services" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable />
        )
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            <NeedsAttention items={data.needs_attention} />
            <WhereToFocus
              items={data.where_to_focus}
              showAll={t.state.focus_all === '1'}
              onShowAll={(v) => t.update({ focus_all: v ? '1' : '' })}
            />
          </div>
          {data.rows.length === 0 ? (
            <Empty
              t={t}
              nothing={
                <EmptyNothing
                  title="No services yet"
                  action={
                    <LinkButton to="/edit/service/new" size="sm">
                      <PlusIcon /> New service
                    </LinkButton>
                  }
                >
                  Add the first service, or import from Jira.
                </EmptyNothing>
              }
            />
          ) : (
            <Table density={settings.density} {...settings.fit(['team'])}>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-8" />
                  <NameHead label="Service / instance" s={s} />
                  {show('team') && <TeamHead s={s} />}
                  <StatusHeads show={show} />
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((sv) => {
                  const sOpen = t.open.has(sv.service_id)
                  return (
                    <Fragment key={sv.service_id}>
                      <TableRow>
                        <TableCell>
                          {sv.instances.length > 0 && (
                            <ExpandButton open={sOpen} onToggle={() => t.toggle(sv.service_id)} label={sv.display_name} />
                          )}
                        </TableCell>
                        <TableCell className="font-medium">
                          <Link to={serviceHref(sv.service_id)} className="hover:underline">
                            {sv.display_name}
                          </Link>
                        </TableCell>
                        {show('team') && <TableCell className="text-text-muted">{sv.team_name}</TableCell>}
                        {show('version') && (
                          <TableCell>
                            <UpdatesCount count={sv.update_count} items={sv.updates} name={sv.display_name} />
                          </TableCell>
                        )}
                        {show('lifecycle') && (
                          <TableCell>
                            <LifecycleBadge status={sv.lifecycle_status} />
                          </TableCell>
                        )}
                        <TableCell>
                          <RunwayCell band={sv.support_ends_band} date={sv.earliest_support_end_date} />
                        </TableCell>
                        <TableCell>
                          <IconAction label={`Edit ${sv.display_name}`} to={serviceEditHref(sv.service_id)}>
                            <PencilIcon />
                          </IconAction>
                        </TableCell>
                      </TableRow>
                      {sOpen &&
                        sv.instances.map((i) => {
                          const key = `${sv.service_id}/${i.instance_id}`
                          const iOpen = t.open.has(key)
                          return (
                            <Fragment key={key}>
                              <TableRow className="bg-surface-muted">
                                <TableCell>
                                  {i.installations.length > 0 && (
                                    <ExpandButton open={iOpen} onToggle={() => t.toggle(key)} label={i.display_name} />
                                  )}
                                </TableCell>
                                <TableCell className="pl-6">
                                  <Link
                                    to={`${serviceEditHref(sv.service_id)}?instance=${encodeURIComponent(i.instance_id)}`}
                                    className="hover:underline"
                                  >
                                    {i.display_name}
                                  </Link>
                                  <span className="ml-2 text-xs text-text-muted" title={TOOLTIPS.host}>
                                    on {i.hosting_platform_name}
                                  </span>
                                  {i.profile_shared_with.length > 0 && (
                                    <span
                                      className="ml-2 text-xs text-text-muted"
                                      title={TOOLTIPS.sharedProfile}
                                      aria-label={`same software set as ${i.profile_shared_with.join(', ')}`}
                                    >
                                      ⇄ {i.profile_shared_with.length}
                                    </span>
                                  )}
                                </TableCell>
                                {show('team') && <TableCell />}
                                {show('version') && (
                                  <TableCell>
                                    <UpdatesCount count={i.update_count} items={i.updates} name={`${sv.display_name} ${i.display_name}`} />
                                  </TableCell>
                                )}
                                {show('lifecycle') && (
                                  <TableCell>
                                    <LifecycleBadge status={i.lifecycle_status} />
                                  </TableCell>
                                )}
                                <TableCell>
                                  <RunwayCell band={i.support_ends_band} date={i.earliest_support_end_date} />
                                </TableCell>
                                <TableCell />
                              </TableRow>
                              {iOpen && (
                                <InstallationRows installations={i.installations} indent={2} columns={childColumns(show)} />
                              )}
                            </Fragment>
                          )
                        })}
                    </Fragment>
                  )
                })}
              </TableBody>
            </Table>
          )}
          <Pager page={data.page} onPage={(n) => t.update({ page: String(n) })} />
        </>
      )}
    </div>
  )
}

const SOFTWARE_COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Product', hideable: false },
  { key: 'installs', label: 'Installs' },
  { key: 'version', label: 'Version' },
  { key: 'lifecycle', label: 'Lifecycle' },
  { key: 'support', label: 'Support ends', hideable: false },
]

function SoftwareTab() {
  const t = useTabState('software')
  const q = useSoftwareView(t.params)
  const settings = useTableSettings('overview:software')
  usePreservedScroll('overview:software', q.isSuccess)
  const data = q.data
  const s = useSort(t, data?.page.total ?? 0, data?.page.page_size ?? 0)
  const { show } = settings
  const rows = data
    ? sortRows(data.rows, s.sort, (r, c) => (c === 'installs' ? r.installation_count : r.display_name))
    : []
  return (
    <div className="space-y-4">
      <TabToolbar t={t} meta={data?.meta} summary={data?.summary} of="products" columns={SOFTWARE_COLUMNS} settings={settings} />
      {!data ? (
        q.error ? (
          <LoadFailed what="software" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable />
        )
      ) : (
        <>
          <NeedsAttention items={data.needs_attention} />
          {data.rows.length === 0 ? (
            <Empty
              t={t}
              nothing={
                <EmptyNothing title="No software installed yet">
                  Software appears here once a platform or service records an installation.
                </EmptyNothing>
              }
            />
          ) : (
            <Table density={settings.density} {...settings.fit(['installs'])}>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-8" />
                  <NameHead label="Product" s={s} />
                  {show('installs') &&
                    (s.enabled ? (
                      <SortableHead column="installs" sort={s.sort} onSort={s.onSort}>
                        <ColumnHeader tip={TOOLTIPS.installCount}>Installs</ColumnHeader>
                      </SortableHead>
                    ) : (
                      <TableHead>
                        <ColumnHeader tip={TOOLTIPS.installCount}>Installs</ColumnHeader>
                      </TableHead>
                    ))}
                  {show('version') && (
                    <TableHead>
                      <ColumnHeader tip={`${TOOLTIPS.mostAtRisk} ${TOOLTIPS.version}`}>Version</ColumnHeader>
                    </TableHead>
                  )}
                  {show('lifecycle') && (
                    <TableHead>
                      <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
                    </TableHead>
                  )}
                  <TableHead>
                    <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
                  </TableHead>
                  <TableHead className="w-28">
                    <span className="sr-only">Actions</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => {
                  const isOpen = t.open.has(r.product_id)
                  const m = r.most_at_risk
                  return (
                    <Fragment key={r.product_id}>
                      <TableRow>
                        <TableCell>
                          <ExpandButton open={isOpen} onToggle={() => t.toggle(r.product_id)} label={r.display_name} />
                        </TableCell>
                        <TableCell className="font-medium">
                          <Link to={productHref(r.product_id)} className="hover:underline">
                            {r.display_name}
                          </Link>
                          {r.chart_deprecated && <DeprecatedChartTag pageUrl={r.chart_page_url} />}
                        </TableCell>
                        {show('installs') && <TableCell className="font-mono text-xs">{r.installation_count}</TableCell>}
                        {show('version') && (
                          <TableCell>
                            <VersionCell inst={m} />
                          </TableCell>
                        )}
                        {show('lifecycle') && (
                          <TableCell>
                            <LifecycleBadge status={m.lifecycle_status} activity={m.release_line_activity} />
                          </TableCell>
                        )}
                        <TableCell>
                          <RunwayCell
                            band={m.support_ends_band}
                            date={m.support_end_date}
                            rule={m.support_end_rule}
                            provider={m.lifecycle_provider}
                          />
                        </TableCell>
                        <TableCell className="text-right">
                          {r.has_source ? (
                            <IconAction label={`Edit ${r.display_name}`} to={catalogEditHref(r.product_id)}>
                              <PencilIcon />
                            </IconAction>
                          ) : (
                            <LinkButton to={catalogEditHref(r.product_id, 'sources')} size="sm" variant="outline">
                              Add source
                            </LinkButton>
                          )}
                        </TableCell>
                      </TableRow>
                      {isOpen &&
                        r.installations.map((u) => (
                          <TableRow
                            key={`${u.owner_type}:${u.owner_id}:${u.installation.installation_id}`}
                            className="bg-surface-muted"
                          >
                            <TableCell />
                            <TableCell className="pl-6">
                              {u.service_display_name ? (
                                <>
                                  {u.service_display_name}
                                  <span className="ml-2 text-text-muted">{u.owner_display_name}</span>
                                </>
                              ) : (
                                u.owner_display_name
                              )}
                            </TableCell>
                            {show('installs') && <TableCell />}
                            {show('version') && (
                              <TableCell>
                                <VersionCell inst={u.installation} />
                              </TableCell>
                            )}
                            {show('lifecycle') && (
                              <TableCell>
                                <LifecycleBadge status={u.installation.lifecycle_status} activity={u.installation.release_line_activity} />
                              </TableCell>
                            )}
                            <TableCell>
                              <RunwayCell
                                band={u.installation.support_ends_band}
                                date={u.installation.support_end_date}
                                rule={u.installation.support_end_rule}
                                provider={u.installation.lifecycle_provider}
                              />
                            </TableCell>
                            <TableCell />
                          </TableRow>
                        ))}
                    </Fragment>
                  )
                })}
              </TableBody>
            </Table>
          )}
          <Pager page={data.page} onPage={(n) => t.update({ page: String(n) })} />
        </>
      )}
    </div>
  )
}
