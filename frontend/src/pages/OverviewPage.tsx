import { ChevronsDownUpIcon, ChevronsUpDownIcon, LinkIcon, PencilIcon, PlusIcon } from 'lucide-react'
import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { useLabels, usePlatformsView, useServicesView, useSoftwareView } from '@/api/queries'
import type {
  EvaluatedInstallation,
  ReportRollup,
  ServiceSoftwareCounts,
  ServicesView,
  SnapshotMeta,
  SoftwareUsage, SummaryCard, SummaryStatus } from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonCards, SkeletonTable } from '@/components/page/States'
import {
  ColumnHeader,
  DeprecatedChartTag,
  LifecycleBadge,
  RollupCounts,
  RunwayCell,
  UpdatesCount,
  VersionCell,
} from '@/components/report/badges'
import { ExpandButton, HomeCounts, Pager, SharedSetTag } from '@/components/report/controls'
import { InstallationRows } from '@/components/report/InstallationRows'
import { SummaryCards } from '@/components/report/SummaryCards'
import { TOOLTIPS } from '@/components/report/tooltips'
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
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  preservedSearch,
  readStored,
  useExpandedRows,
  usePreservedScroll,
  usePreservedViewState,
} from '@/hooks/usePreservedViewState'
import { groupBySoftwareSet } from '@/lib/installations'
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

const DEFAULTS = { q: '', team_id: '', status: '', page: '1', open: '', sort: '' }
const CLEARED = { q: '', team_id: '', status: '', page: '1' }
const STATUSES: SummaryStatus[] = ['red', 'amber', 'update', 'gray']

function useTabState(tab: Tab) {
  const [state, update] = usePreservedViewState(`overview:${tab}`, DEFAULTS)
  const [open, toggle] = useExpandedRows(state, update)
  const status = STATUSES.includes(state.status as SummaryStatus) ? (state.status as SummaryStatus) : undefined
  const params = { team_id: state.team_id || undefined, page: Number(state.page) || 1, status, q: state.q.trim() || undefined }
  return { state, update, open, toggle, params, status }
}

type Carried = { q: string; team_id: string; status: string }

/** Switching tabs restores the target tab's view but carries the search, team and status filters. */
function tabHref(tab: Tab, from: Carried): string {
  const params = new URLSearchParams(preservedSearch(`overview:${tab}`))
  const stored = readStored(`overview:${tab}`)
  for (const k of ['q', 'team_id', 'status'] as const) {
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
          navigate(tabHref(v as Tab, { q: cur.q ?? '', team_id: cur.team_id ?? '', status: cur.status ?? '' }))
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

/** Search box that waits for a pause in typing before it narrows the list (the
 *  backend searches every page). Follows outside changes such as Clear all. */
function OverviewSearch({ t, label, placeholder }: { t: TabState; label: string; placeholder: string }) {
  const [text, setText] = useState(t.state.q)
  const [seen, setSeen] = useState(t.state.q)
  if (seen !== t.state.q) {
    setSeen(t.state.q)
    setText(t.state.q)
  }
  const { q } = t.state
  const { update } = t
  useEffect(() => {
    if (text === q) return
    const timer = setTimeout(() => update({ q: text, page: '1' }), 300)
    return () => clearTimeout(timer)
  }, [text, q, update])
  return <SearchInput label={label} placeholder={placeholder} value={text} onChange={setText} className="w-72" />
}

/** Expand all / Collapse all for the rows on this page; each row's own chevron
 *  still opens just that row. */
function ExpandAll({ t, keys }: { t: TabState; keys: string[] }) {
  const allOpen = keys.length > 0 && keys.every((k) => t.open.has(k))
  const onClick = () => {
    const next = new Set(t.open)
    for (const k of keys) {
      if (allOpen) next.delete(k)
      else next.add(k)
    }
    t.update({ open: [...next].join(',') })
  }
  return (
    <Button size="sm" variant="outline" disabled={keys.length === 0} onClick={onClick}>
      {allOpen ? <ChevronsDownUpIcon /> : <ChevronsUpDownIcon />}
      {allOpen ? 'Collapse all' : 'Expand all'}
    </Button>
  )
}

/** Cards, then search, "+ Filter" (Team, Status), active filters with Clear all,
 *  Expand all and table settings. */
function TabToolbar({
  t,
  meta,
  summary,
  of,
  columns,
  settings,
  search,
  expandKeys,
}: {
  t: TabState
  meta: SnapshotMeta | undefined
  summary: SummaryCard[] | undefined
  of: string
  columns: ColumnDef[]
  settings: ReturnType<typeof useTableSettings>
  search: { label: string; placeholder: string }
  expandKeys: string[]
}) {
  const { label } = useLabels()
  const teams = meta?.teams ?? []
  const filters: ActiveFilter[] = []
  if (t.state.q.trim())
    filters.push({ key: 'q', label: `Search: ${t.state.q.trim()}`, onRemove: () => t.update({ q: '', page: '1' }) })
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
        <OverviewSearch t={t} {...search} />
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
        <ActiveFilters filters={filters} onClearAll={() => t.update(CLEARED)} />
        <span className="ml-auto flex items-center gap-2">
          <ExpandAll t={t} keys={expandKeys} />
          <TableSettings columns={columns} settings={settings} />
        </span>
      </Toolbar>
    </>
  )
}

/** Nothing yet vs no matches (DESIGN.md §7). */
function Empty({ t, nothing }: { t: TabState; nothing: ReactNode }) {
  if (t.state.q.trim() || t.state.team_id || t.status) return <EmptyNoMatches onClear={() => t.update(CLEARED)} />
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

function StatusHeads({ show, software = false }: { show: (c: string) => boolean; software?: boolean }) {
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
      {software && show('software') && (
        <TableHead>
          <ColumnHeader tip={TOOLTIPS.software}>Software</ColumnHeader>
        </TableHead>
      )}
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

/** Services add the Software counts (D-45: from the retired Service matrix). */
const SERVICE_COLUMNS: ColumnDef[] = [...OWNER_COLUMNS, { key: 'software', label: 'Software' }]

/** Columns after the name, for child rows (empty cells under Team and Software). */
function childColumns(show: (c: string) => boolean, software = false): string[] {
  return [
    ...(show('team') ? ['team'] : []),
    ...(show('version') ? ['version'] : []),
    ...(show('lifecycle') ? ['lifecycle'] : []),
    'support',
    ...(software && show('software') ? ['software'] : []),
    'actions',
  ]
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
      <TabToolbar
        t={t}
        meta={data?.meta}
        summary={data?.summary}
        of="platforms"
        columns={OWNER_COLUMNS}
        settings={settings}
        search={{ label: 'Search platforms', placeholder: 'Search by platform, team or software' }}
        expandKeys={rows.filter((p) => p.expandable && p.installations.length > 0).map((p) => p.platform_id)}
      />
      {!data ? (
        q.error ? (
          <LoadFailed what="platforms" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable />
        )
      ) : (
        <>
          <HomeCounts findings={data.needs_attention_count} focus={data.focus_count} team_id={t.state.team_id} kind="platform" />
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
                          <NameLink to={platformHref(p.platform_id)}>{p.display_name}</NameLink>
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
      <TabToolbar
        t={t}
        meta={data?.meta}
        summary={data?.summary}
        of="services"
        columns={SERVICE_COLUMNS}
        settings={settings}
        search={{ label: 'Search services', placeholder: 'Search by service, instance, host or software' }}
        expandKeys={rows.flatMap((sv) =>
          sv.instances.length === 0
            ? []
            : [
                sv.service_id,
                ...groupBySoftwareSet(sv.instances)
                  .filter((g) => g[0].installations.length > 0)
                  .map((g) => setKey(sv.service_id, g)),
              ],
        )}
      />
      {!data ? (
        q.error ? (
          <LoadFailed what="services" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable />
        )
      ) : (
        <>
          <HomeCounts findings={data.needs_attention_count} focus={data.focus_count} team_id={t.state.team_id} kind="service" />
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
            <Table density={settings.density} {...settings.fit(['team', 'software'])}>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-8" />
                  <NameHead label="Service / instance" s={s} />
                  {show('team') && <TeamHead s={s} />}
                  <StatusHeads show={show} software />
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((sv) => {
                  const sOpen = t.open.has(sv.service_id)
                  const counts = data.software_counts?.[sv.service_id] as ServiceSoftwareCounts | undefined
                  return (
                    <Fragment key={sv.service_id}>
                      <TableRow>
                        <TableCell>
                          {sv.instances.length > 0 && (
                            <ExpandButton open={sOpen} onToggle={() => t.toggle(sv.service_id)} label={sv.display_name} />
                          )}
                        </TableCell>
                        <TableCell className="font-medium">
                          <NameLink to={serviceHref(sv.service_id)}>{sv.display_name}</NameLink>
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
                        {show('software') && (
                          <TableCell>
                            {counts && <RollupCounts rollup={counts.service} />}
                          </TableCell>
                        )}
                        <TableCell>
                          <IconAction label={`Edit ${sv.display_name}`} to={serviceEditHref(sv.service_id)}>
                            <PencilIcon />
                          </IconAction>
                        </TableCell>
                      </TableRow>
                      {sOpen &&
                        groupBySoftwareSet(sv.instances).map((group) => (
                          <InstanceGroupRows
                            key={setKey(sv.service_id, group)}
                            service={sv}
                            group={group}
                            open={t.open.has(setKey(sv.service_id, group))}
                            onToggle={() => t.toggle(setKey(sv.service_id, group))}
                            show={show}
                            counts={counts?.instances[group[0].instance_id]}
                          />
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

type ServiceRow = ServicesView['rows'][number]
type InstanceRow = ServiceRow['instances'][number]

/** Software tab usages, one per installation; instances of one service sharing a
 *  set have the same installation, so they collapse into one usage row (layout only). */
function groupUsages(usages: SoftwareUsage[]): SoftwareUsage[][] {
  const groups = new Map<string, SoftwareUsage[]>()
  for (const u of usages) {
    const key =
      u.owner_type === 'instance'
        ? `set:${u.service_id}/${u.installation.installation_id}`
        : `${u.owner_type}:${u.owner_id}:${u.installation.installation_id}`
    const g = groups.get(key)
    if (g) g.push(u)
    else groups.set(key, [u])
  }
  return [...groups.values()]
}

/** Expansion key of an instance row, or of a shared-set row (one key for the set). */
function setKey(serviceId: string, group: InstanceRow[]): string {
  return group.length === 1 ? `${serviceId}/${group[0].instance_id}` : `${serviceId}/set:${group[0].component_profile_id}`
}

/**
 * One row per instance, or one row for instances running the same software set
 * (as on the service detail page). The set's software and statuses are identical
 * for each of its instances (the backend evaluates the set), so they show once.
 */
function InstanceGroupRows({
  service,
  group,
  open,
  onToggle,
  show,
  counts,
}: {
  service: ServiceRow
  group: InstanceRow[]
  open: boolean
  onToggle: () => void
  show: (c: string) => boolean
  counts: ReportRollup | undefined
}) {
  const first = group[0]
  const shared = group.length > 1
  const names = group.map((i) => i.display_name).join(', ')
  const editHref = (i: InstanceRow) => `${serviceEditHref(service.service_id)}?instance=${encodeURIComponent(i.instance_id)}`
  return (
    <>
      <TableRow className="bg-surface-muted">
        <TableCell>
          {first.installations.length > 0 && <ExpandButton open={open} onToggle={onToggle} label={names} />}
        </TableCell>
        <TableCell className="pl-6">
          {shared ? (
            <span className="flex min-w-0 items-center gap-2">
              <span className="min-w-0 truncate">
                {group.map((i, n) => (
                  <Fragment key={i.instance_id}>
                    {n > 0 && ', '}
                    <Link to={editHref(i)} className="hover:underline">
                      {i.display_name}
                    </Link>
                  </Fragment>
                ))}
              </span>
              <SharedSetTag
                count={group.length}
                text={`${group.length} instances run the same software set: ${group
                  .map((i) => `${i.display_name} on ${i.hosting_platform_name}`)
                  .join(', ')}. Every row below applies to each. ${TOOLTIPS.sharedProfile}`}
              />
            </span>
          ) : (
            <>
              <Link to={editHref(first)} className="hover:underline">
                {first.display_name}
              </Link>
              <CellTip inline text={TOOLTIPS.host} className="ml-2 text-xs text-text-muted">
                on {first.hosting_platform_name}
              </CellTip>
            </>
          )}
        </TableCell>
        {show('team') && <TableCell />}
        {show('version') && (
          <TableCell>
            <UpdatesCount count={first.update_count} items={first.updates} name={`${service.display_name} ${names}`} />
          </TableCell>
        )}
        {show('lifecycle') && (
          <TableCell>
            <LifecycleBadge status={first.lifecycle_status} />
          </TableCell>
        )}
        <TableCell>
          <RunwayCell band={first.support_ends_band} date={first.earliest_support_end_date} />
        </TableCell>
        {show('software') && <TableCell>{counts && <RollupCounts rollup={counts} />}</TableCell>}
        <TableCell />
      </TableRow>
      {open && <InstallationRows installations={first.installations} indent={2} columns={childColumns(show, true)} />}
    </>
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
      <TabToolbar
        t={t}
        meta={data?.meta}
        summary={data?.summary}
        of="products"
        columns={SOFTWARE_COLUMNS}
        settings={settings}
        search={{ label: 'Search software', placeholder: 'Search by product or where it runs' }}
        expandKeys={rows.map((r) => r.product_id)}
      />
      {!data ? (
        q.error ? (
          <LoadFailed what="software" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable />
        )
      ) : (
        <>
          <HomeCounts findings={data.needs_attention_count} focus={data.focus_count} team_id={t.state.team_id} kind="" />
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
                          <span className="flex min-w-0 items-center">
                            <NameLink to={productHref(r.product_id)}>{r.display_name}</NameLink>
                            {r.chart_deprecated && <DeprecatedChartTag pageUrl={r.chart_page_url} />}
                          </span>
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
                            note={m.lifecycle_note}
                          />
                        </TableCell>
                        <TableCell className="text-right">
                          {r.has_source ? (
                            <IconAction label={`Edit ${r.display_name}`} to={catalogEditHref(r.product_id)}>
                              <PencilIcon />
                            </IconAction>
                          ) : (
                            <IconAction label={`Add a source for ${r.display_name}`} to={catalogEditHref(r.product_id, 'sources')}>
                              <LinkIcon />
                            </IconAction>
                          )}
                        </TableCell>
                      </TableRow>
                      {isOpen &&
                        groupUsages(r.installations).map((group) => {
                          const u = group[0]
                          const names = group.map((x) => x.owner_display_name).join(', ')
                          return (
                            <TableRow
                              key={`${u.owner_type}:${u.owner_id}:${u.installation.installation_id}`}
                              className="bg-surface-muted"
                            >
                              <TableCell />
                              <TableCell className="pl-6">
                                {u.service_display_name ? (
                                  <span className="flex min-w-0 items-center gap-2">
                                    <span className="shrink-0">{u.service_display_name}</span>
                                    <span className="min-w-0 truncate text-text-muted">{names}</span>
                                    {group.length > 1 && (
                                      <SharedSetTag
                                        count={group.length}
                                        text={`${group.length} instances of ${u.service_display_name} run this from the same software set: ${names}. ${TOOLTIPS.sharedProfile}`}
                                      />
                                    )}
                                  </span>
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
                                  note={u.installation.lifecycle_note}
                                />
                              </TableCell>
                              <TableCell />
                            </TableRow>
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
