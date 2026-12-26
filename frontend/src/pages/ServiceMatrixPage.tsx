import { ChevronsDownUpIcon, ChevronsUpDownIcon, PencilIcon } from 'lucide-react'
import { Fragment } from 'react'
import { Link } from 'react-router'

import { useServiceMatrix } from '@/api/queries'
import type { MatrixInstance, MatrixService } from '@/api/types'
import { LinkButton } from '@/components/page/LinkButton'
import { EmptyNoMatches, EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { PageHeader, SearchInput, Toolbar } from '@/components/page/Page'
import { ColumnHeader, LifecycleBadge, RollupCounts, RunwayCell } from '@/components/report/badges'
import { ExpandButton } from '@/components/report/controls'
import { InstallationRows, type InstallationColumn } from '@/components/report/InstallationRows'
import { TOOLTIPS } from '@/components/report/tooltips'
import { useTableSettings } from '@/components/table/tableState'
import {
  ActiveFilters,
  AddFilter,
  IconAction,
  TableSettings,
  type ActiveFilter,
  type ColumnDef,
} from '@/components/table/toolkit'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useExpandedRows, usePreservedScroll, usePreservedViewState } from '@/hooks/usePreservedViewState'
import { shortVersion } from '@/lib/format'
import { serviceHref } from '@/lib/routes'

const COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Service / instance', hideable: false },
  { key: 'host', label: 'Host' },
  { key: 'lifecycle', label: 'Lifecycle' },
  { key: 'support', label: 'Support ends' },
  { key: 'software', label: 'Software', hideable: false },
  { key: 'updates', label: 'Updates' },
]

const DEFAULTS = { q: '', team_id: '', open: '' }

/** Plain text match on names (presentation only). */
function matchServices(services: MatrixService[], q: string): MatrixService[] {
  const needle = q.trim().toLowerCase()
  if (!needle) return services
  const hit = (...v: string[]) => v.some((x) => x.toLowerCase().includes(needle))
  return services.flatMap((s) => {
    if (hit(s.display_name, s.service_id, s.team_name)) return [s]
    const instances = s.instances.filter((i) =>
      hit(i.display_name, i.instance_id, i.hosting_platform_name, ...i.software.map((x) => x.product_display_name)),
    )
    return instances.length ? [{ ...s, instances }] : []
  })
}

/**
 * Services × status (M11): one row per instance with its own status and a rollup of its
 * software; expanding a row lists each product. No product columns, so no sideways scroll.
 */
export function ServiceMatrixPage() {
  const [state, update] = usePreservedViewState('matrix', DEFAULTS)
  const [open, toggle] = useExpandedRows(state, update)
  const settings = useTableSettings('matrix')
  const { show } = settings
  const q = useServiceMatrix(state.team_id || undefined)
  usePreservedScroll('matrix', q.isSuccess)
  const data = q.data
  const teams = data?.meta.teams ?? []
  const services = data ? matchServices(data.services, state.q) : []
  const instanceCount = (list: MatrixService[]) => list.reduce((n, s) => n + s.instances.length, 0)
  const clear = () => update({ q: '', team_id: '' })

  const filters: ActiveFilter[] = []
  if (state.q) filters.push({ key: 'q', label: `Search: ${state.q}`, onRemove: () => update({ q: '' }) })
  if (state.team_id)
    filters.push({
      key: 'team',
      label: `Team: ${teams.find((t) => t.team_id === state.team_id)?.display_name ?? state.team_id}`,
      onRemove: () => update({ team_id: '' }),
    })

  const visible = COLUMNS.filter((c) => show(c.key))
  const childColumns: InstallationColumn[] = visible
    .slice(1)
    .map((c) => (c.key === 'software' ? 'version' : c.key))
  const span = visible.length + 2
  const expandable = services.flatMap((s) =>
    s.instances.filter((i) => i.software.length > 0).map((i) => `${s.service_id}/${i.instance_id}`),
  )
  const allOpen = expandable.length > 0 && expandable.every((k) => open.has(k))

  return (
    <div className="space-y-4">
      <PageHeader title="Service matrix" />
      <Toolbar>
        <SearchInput
          label="Search services"
          placeholder="Search by service, instance, host or software"
          value={state.q}
          onChange={(v) => update({ q: v })}
          className="w-80"
        />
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
        <ActiveFilters filters={filters} onClearAll={clear} />
        <span className="ml-auto flex items-center gap-2">
          {data && (
            <span className="font-mono text-xs text-text-muted">
              {instanceCount(services)} of {instanceCount(data.services)} instances
            </span>
          )}
          <Button
            size="sm"
            variant="outline"
            disabled={expandable.length === 0}
            onClick={() => update({ open: allOpen ? '' : expandable.join(',') })}
          >
            {allOpen ? <ChevronsDownUpIcon /> : <ChevronsUpDownIcon />}
            {allOpen ? 'Collapse all' : 'Expand all'}
          </Button>
          <TableSettings columns={COLUMNS} settings={settings} />
        </span>
      </Toolbar>
      {!data ? (
        q.error ? (
          <LoadFailed what="the service matrix" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable columns={6} />
        )
      ) : data.services.length === 0 && !state.team_id ? (
        <EmptyNothing
          title="No services yet"
          action={
            <LinkButton size="sm" to="/edit/service/new">
              New service
            </LinkButton>
          }
        >
          Add a service and its instances to see them here.
        </EmptyNothing>
      ) : services.length === 0 ? (
        <EmptyNoMatches onClear={clear} />
      ) : (
        <Table aria-label="Service matrix" density={settings.density}>
          <TableHeader>
            <TableRow>
              <TableHead className="w-6" />
              <TableHead>Service / instance</TableHead>
              {show('host') && (
                <TableHead>
                  <ColumnHeader tip={TOOLTIPS.host}>Host</ColumnHeader>
                </TableHead>
              )}
              {show('lifecycle') && (
                <TableHead>
                  <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
                </TableHead>
              )}
              {show('support') && (
                <TableHead>
                  <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
                </TableHead>
              )}
              <TableHead>
                <ColumnHeader tip={TOOLTIPS.software}>Software</ColumnHeader>
              </TableHead>
              {show('updates') && (
                <TableHead className="text-right">
                  <ColumnHeader tip={TOOLTIPS.updates}>Updates</ColumnHeader>
                </TableHead>
              )}
              <TableHead className="w-10">
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {services.map((s) => (
              <Fragment key={s.service_id}>
                <TableRow className="bg-surface-muted">
                  <TableCell colSpan={span} className="font-medium">
                    <Link to={serviceHref(s.service_id)} className="hover:underline">
                      {s.display_name}
                    </Link>
                    <span className="ml-2 text-xs font-normal text-text-muted">{s.team_name}</span>
                  </TableCell>
                </TableRow>
                {s.instances.map((i) => {
                  const key = `${s.service_id}/${i.instance_id}`
                  const isOpen = open.has(key)
                  return (
                    <Fragment key={i.instance_id}>
                      <TableRow>
                        <TableCell>
                          {i.software.length > 0 && (
                            <ExpandButton
                              open={isOpen}
                              onToggle={() => toggle(key)}
                              label={`${s.display_name} ${i.display_name}`}
                            />
                          )}
                        </TableCell>
                        <TableCell className="pl-5">{i.display_name}</TableCell>
                        {show('host') && <TableCell className="text-text-muted">{i.hosting_platform_name}</TableCell>}
                        {show('lifecycle') && (
                          <TableCell>
                            <LifecycleBadge status={i.lifecycle_status} />
                          </TableCell>
                        )}
                        {show('support') && (
                          <TableCell>
                            <RunwayCell band={i.support_ends_band} date={null} showDate={false} />
                          </TableCell>
                        )}
                        <TableCell>
                          <RollupCounts rollup={i.rollup} />
                        </TableCell>
                        {show('updates') && (
                          <TableCell className="text-right font-mono text-xs tabular-nums">
                            <UpdatesCount instance={i} name={`${s.display_name} ${i.display_name}`} />
                          </TableCell>
                        )}
                        <TableCell>
                          <IconAction
                            label={`Edit ${s.display_name} ${i.display_name}`}
                            to={`/edit/service/${encodeURIComponent(s.service_id)}?instance=${encodeURIComponent(i.instance_id)}`}
                          >
                            <PencilIcon />
                          </IconAction>
                        </TableCell>
                      </TableRow>
                      {isOpen && <InstallationRows installations={i.software} indent={2} columns={[...childColumns, '']} />}
                    </Fragment>
                  )
                })}
              </Fragment>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  )
}

/** The update count; hover or focus lists each product with its update and latest release. */
function UpdatesCount({ instance, name }: { instance: MatrixInstance; name: string }) {
  const count = instance.rollup.confirmed_update_count
  const items = instance.software.filter((x) => x.update_to)
  if (count === 0 || items.length === 0) return <span className="text-text-muted">{count}</span>
  const line = (x: MatrixInstance['software'][number]) =>
    `${x.product_display_name} ${x.recorded_version} → ${shortVersion(x.update_to!)}${
      x.newest_stable && x.newest_stable !== x.update_to ? ` (Latest ${shortVersion(x.newest_stable)})` : ''
    }`
  return (
    <Tooltip>
      <TooltipTrigger
        render={<button type="button" />}
        className="cursor-help rounded-sm px-1 underline decoration-dotted underline-offset-4 hover:text-primary"
        aria-label={`${count} updates for ${name}: ${items.map(line).join('; ')}`}
      >
        {count}
      </TooltipTrigger>
      <TooltipContent align="end" className="max-w-sm">
        <ul className="space-y-0.5 font-mono text-xs">
          {items.map((x) => (
            <li key={x.installation_id}>{line(x)}</li>
          ))}
        </ul>
      </TooltipContent>
    </Tooltip>
  )
}
