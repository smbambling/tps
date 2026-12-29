import { Fragment } from 'react'
import { LinkIcon, PencilIcon } from 'lucide-react'

import { useSoftwareView } from '@/api/queries'
import type { SoftwareUsage } from '@/api/types'
import { NameLink } from '@/components/page/CellTip'
import { EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { BuildStageTag } from '@/components/report/BaseImageName'
import { ColumnHeader, DeprecatedChartTag, LifecycleBadge, RunwayCell, VersionCell } from '@/components/report/badges'
import { ExpandButton, FocusCounts, Pager, SharedSetTag } from '@/components/report/controls'
import { ListEmpty, ListPageFrame, ListToolbar, NameHead } from '@/components/report/listPage'
import { useListState, useSort } from '@/components/report/listState'
import { TOOLTIPS } from '@/components/report/tooltips'
import { IconAction, SortableHead, type ColumnDef } from '@/components/table/toolkit'
import { sortRows, useTableSettings } from '@/components/table/tableState'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedScroll } from '@/hooks/usePreservedViewState'
import { catalogEditHref, productHref } from '@/lib/routes'

/** Software usages, one per installation; instances of one service sharing a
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

const SOFTWARE_COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Product', hideable: false },
  { key: 'installs', label: 'Installs' },
  { key: 'version', label: 'Version' },
  { key: 'lifecycle', label: 'Lifecycle' },
  { key: 'support', label: 'Support ends', hideable: false },
]

/** Software (D-47): each product once, at its most-at-risk installation. */
export function SoftwarePage() {
  const t = useListState('software')
  const q = useSoftwareView(t.params)
  const settings = useTableSettings('software')
  usePreservedScroll('software', q.isSuccess)
  const data = q.data
  const s = useSort(t, data?.page.total ?? 0, data?.page.page_size ?? 0)
  const { show } = settings
  const rows = data
    ? sortRows(data.rows, s.sort, (r, c) => (c === 'installs' ? r.installation_count : r.display_name))
    : []
  return (
    <ListPageFrame title="Software">
      <ListToolbar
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
          <FocusCounts focus={data.focus_count} team_id={t.state.team_id} />
          {data.rows.length === 0 ? (
            <ListEmpty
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
                  <TableHead className="w-8 pr-0" />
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
                      <ColumnHeader tip={TOOLTIPS.softwareVersion}>Version</ColumnHeader>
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
                        <TableCell className="pr-0">
                          <ExpandButton open={isOpen} onToggle={() => t.toggle(r.product_id)} label={r.display_name} />
                        </TableCell>
                        <TableCell className="font-medium">
                          <span className="flex min-w-0 items-center">
                            <NameLink to={productHref(r.product_id)}>{r.display_name}</NameLink>
                            {r.chart_deprecated && <DeprecatedChartTag pageUrl={r.chart_page_url} />}
                            {r.operating_system && (
                              <span className="ml-2 shrink-0 text-xs font-normal text-text-muted">operating system</span>
                            )}
                            {r.package_type === 'image' && (
                              <span className="ml-2 shrink-0 text-xs font-normal text-text-muted">container image</span>
                            )}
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
                          {r.has_source || r.package_type === 'image' ? (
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
                                        text={`${group.length} instances of ${u.service_display_name} run this from the same software set: ${names}. ${TOOLTIPS.sharedProfile.text}`}
                                      />
                                    )}
                                  </span>
                                ) : (
                                  <span className="flex min-w-0 items-center gap-2">
                                    <span className="min-w-0 truncate">{u.owner_display_name}</span>
                                    {u.installation.image_role === 'build' && <BuildStageTag />}
                                  </span>
                                )}
                              </TableCell>
                              {show('installs') && <TableCell />}
                              {show('version') && (
                                <TableCell>
                                  <VersionCell inst={u.installation} copy />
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
    </ListPageFrame>
  )
}
