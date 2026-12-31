import { Fragment } from 'react'
import { PencilIcon, PlusIcon } from 'lucide-react'

import { usePlatformsView } from '@/api/queries'
import { NameLink } from '@/components/page/CellTip'
import { LinkButton } from '@/components/page/LinkButton'
import { EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { LifecycleBadge, RunwayCell, UpdatesCount } from '@/components/report/badges'
import { ExpandButton, FocusCounts, Pager } from '@/components/report/controls'
import { InstallationRows } from '@/components/report/InstallationRows'
import { InlineVersions, ListEmpty, ListPageFrame, ListToolbar, NameHead, StatusHeads, TeamHead } from '@/components/report/listPage'
import { childColumns, OWNER_COLUMNS, useListState, useSort } from '@/components/report/listState'
import { IconAction } from '@/components/table/toolkit'
import { sortRows, useTableSettings } from '@/components/table/tableState'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedScroll } from '@/hooks/usePreservedViewState'
import { platformEditHref, platformHref } from '@/lib/routes'

/** Platforms (D-47): the platforms list, with its cards as the status filter. */
export function PlatformsPage() {
  const t = useListState('platforms')
  const q = usePlatformsView(t.params)
  const settings = useTableSettings('platforms')
  usePreservedScroll('platforms', q.isSuccess)
  const data = q.data
  const s = useSort(t, data?.page.total ?? 0, data?.page.page_size ?? 0)
  const { show } = settings
  const rows = data ? sortRows(data.rows, s.sort, (p, c) => (c === 'team' ? p.team_name : p.display_name)) : []
  return (
    <ListPageFrame title="Platforms">
      <ListToolbar
        t={t}
        meta={data?.meta}
        summary={data?.summary}
        software={data?.software}
        of="platforms"
        columns={OWNER_COLUMNS}
        settings={settings}
        search={{ label: 'Search platforms', placeholder: 'Search by platform, team or software' }}
        expandKeys={rows.filter((p) => p.expandable && p.installations.length > 0).map((p) => p.platform_id)}
        categoryCounts={data?.category_counts}
      />
      {!data ? (
        q.error ? (
          <LoadFailed what="platforms" error={q.error} onRetry={() => void q.refetch()} />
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
                  <TableHead className="w-8 pr-0" />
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
                        <TableCell className="pr-0">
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
                      {isOpen && (
                        <InstallationRows installations={p.installations} columns={childColumns(show)} />
                      )}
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
