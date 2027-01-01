import { Fragment } from 'react'
import { PencilIcon, PlusIcon } from 'lucide-react'
import { Link } from 'react-router'

import { useServicesView } from '@/api/queries'
import type { ReportRollup, ServiceSoftwareCounts, ServicesView } from '@/api/types'
import { CellTip, NameLink } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { LifecycleBadge, RollupCounts, RunwayCell, UpdatesCount } from '@/components/report/badges'
import { ExpandButton, FocusCounts, Pager, SharedSetTag } from '@/components/report/controls'
import { InstallationRows } from '@/components/report/InstallationRows'
import { ListEmpty, ListPageFrame, ListToolbar, NameHead, StatusHeads, TeamHead } from '@/components/report/listPage'
import { childColumns, OWNER_COLUMNS, useListState, useSort } from '@/components/report/listState'
import { TOOLTIPS } from '@/components/report/tooltips'
import { IconAction, type ColumnDef } from '@/components/table/toolkit'
import { sortRows, useTableSettings } from '@/components/table/tableState'
import { AcceptBulkBar, PageCheckbox } from '@/components/acceptance/AcceptBulkBar'
import { useRecordSelection } from '@/components/acceptance/useRecordSelection'
import { Checkbox } from '@/components/ui/checkbox'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedScroll } from '@/hooks/usePreservedViewState'
import { groupBySoftwareSet } from '@/lib/installations'
import { serviceEditHref, serviceHref } from '@/lib/routes'

/** Services add the Software counts (D-45: from the retired Service matrix). */
const SERVICE_COLUMNS: ColumnDef[] = [...OWNER_COLUMNS, { key: 'software', label: 'Software' }]

/** Services (D-47): the services list with their instances and Software counts (D-45). */
export function ServicesPage() {
  const t = useListState('services')
  const q = useServicesView(t.params)
  const settings = useTableSettings('services')
  usePreservedScroll('services', q.isSuccess)
  const data = q.data
  const s = useSort(t, data?.page.total ?? 0, data?.page.page_size ?? 0)
  const { show } = settings
  // D-96 (M85b): select records for one risk acceptance; kept across pages, cleared by a filter.
  const selection = useRecordSelection<{ service_id: string }>({ params: t.params, path: '/report/overview/services', idOf: (r) => r.service_id })
  const rows = data ? sortRows(data.rows, s.sort, (r, c) => (c === 'team' ? r.team_name : r.display_name)) : []
  return (
    <ListPageFrame title="Services">
      <ListToolbar
        t={t}
        meta={data?.meta}
        summary={data?.summary}
        software={data?.software}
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
        customerFacingCounts={data?.customer_facing_counts}
      />
      {!data ? (
        q.error ? (
          <LoadFailed what="services" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable />
        )
      ) : (
        <>
          <FocusCounts focus={data.focus_count} team_id={t.state.team_id} />
          <AcceptBulkBar selection={selection} matching={data.page.total} kind="service" product={t.software} />
          {data.rows.length === 0 ? (
            <ListEmpty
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
                  <TableHead className="w-16 pr-0">
                    <PageCheckbox ids={rows.map((r) => r.service_id)} selection={selection} noun="services" />
                  </TableHead>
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
                      <TableRow data-state={selection.picked.has(sv.service_id) ? 'selected' : undefined}>
                        <TableCell className="pr-0">
                          <span className="flex items-center gap-2">
                            <Checkbox
                              aria-label={`Select ${sv.display_name}`}
                              checked={selection.picked.has(sv.service_id)}
                              onCheckedChange={(c) => selection.toggle(sv.service_id, c === true)}
                            />
                            {sv.instances.length > 0 && (
                              <ExpandButton open={sOpen} onToggle={() => t.toggle(sv.service_id)} label={sv.display_name} />
                            )}
                          </span>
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
    </ListPageFrame>
  )
}

type ServiceRow = ServicesView['rows'][number]
type InstanceRow = ServiceRow['instances'][number]

/** Expansion key of an instance row, or of a shared-set row (one key for the set). */
function setKey(serviceId: string, group: InstanceRow[]): string {
  return group.length === 1 ? `${serviceId}/${group[0].instance_id}` : `${serviceId}/set:${group[0].software_group || group[0].component_profile_id}`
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
        <TableCell className="pr-0">
          {first.installations.length > 0 && <ExpandButton open={open} onToggle={onToggle} label={names} />}
        </TableCell>
        {/* max-w-0 (M69): instance names and the host truncate to the column the service rows set. */}
        <TableCell className="max-w-0 pl-6">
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
                  .join(', ')}. ${TOOLTIPS.sharedProfile.text}`}
              />
            </span>
          ) : (
            <span className="flex min-w-0 items-center">
              <Link to={editHref(first)} className="min-w-0 shrink-0 truncate hover:underline">
                {first.display_name}
              </Link>
              <CellTip
                inline
                text={`On ${first.hosting_platform_name}. ${TOOLTIPS.host.text}`}
                className="ml-2 block min-w-0 truncate text-xs text-text-muted"
              >
                on {first.hosting_platform_name}
              </CellTip>
            </span>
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
      {open && <InstallationRows
          installations={first.installations}
          baseImages={first.base_images}
          indent={2}
          columns={childColumns(show, true)}
        />}
    </>
  )
}
