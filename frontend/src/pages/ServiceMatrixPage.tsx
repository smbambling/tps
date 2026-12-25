import { PencilIcon } from 'lucide-react'
import { Fragment } from 'react'
import { Link } from 'react-router'

import { useServiceMatrix } from '@/api/queries'
import { ColumnHeader, LifecycleBadge, RunwayCell, VersionCell } from '@/components/report/badges'
import { LoadFailed, SkeletonTable } from '@/components/page/States'
import { PageHeader, Toolbar } from '@/components/page/Page'
import { TeamFilter } from '@/components/report/controls'
import { TOOLTIPS } from '@/components/report/tooltips'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedScroll, usePreservedViewState } from '@/hooks/usePreservedViewState'

export function ServiceMatrixPage() {
  const [state, update] = usePreservedViewState('matrix', { team_id: '' })
  const q = useServiceMatrix(state.team_id || undefined)
  usePreservedScroll('matrix', q.isSuccess)
  const data = q.data

  return (
    <div className="space-y-3">
      <PageHeader
        title="Service matrix"
      />
      <Toolbar>
        <TeamFilter teams={data?.meta.teams ?? []} value={state.team_id} onChange={(t) => update({ team_id: t })} />
      </Toolbar>
      {!data ? (
        q.error ? (
          <LoadFailed what="the service matrix" error={q.error} onRetry={() => void q.refetch()} />
        ) : (
          <SkeletonTable />
        )
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Service / instance</TableHead>
              <TableHead>
                <ColumnHeader tip={TOOLTIPS.host}>Host</ColumnHeader>
              </TableHead>
              <TableHead>
                <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
              </TableHead>
              <TableHead>
                <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
              </TableHead>
              {data.columns.map((c) => (
                <TableHead key={c.product_id}>
                  <ColumnHeader tip={TOOLTIPS.version}>{c.display_name}</ColumnHeader>
                </TableHead>
              ))}
              <TableHead className="w-8" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.services.map((s) => (
              <Fragment key={s.service_id}>
                <TableRow className="bg-surface-muted">
                  <TableCell colSpan={5 + data.columns.length} className="font-medium">
                    {s.display_name}{' '}
                    <span className="ml-2 text-xs font-normal text-text-muted">{s.team_name}</span>
                  </TableCell>
                </TableRow>
                {s.instances.map((i) => (
                  <TableRow key={i.instance_id}>
                    <TableCell className="pl-5">{i.display_name}</TableCell>
                    <TableCell className="text-xs">{i.hosting_platform_name}</TableCell>
                    <TableCell>
                      <LifecycleBadge status={i.lifecycle_status} />
                    </TableCell>
                    <TableCell>
                      <RunwayCell band={i.support_ends_band} date={null} showDate={false} />
                    </TableCell>
                    {data.columns.map((c) => {
                      const cell = i.cells[c.product_id]
                      return (
                        <TableCell key={c.product_id}>
                          {cell ? (
                            <span className="inline-flex items-center gap-1.5">
                              <RunwayCell
                                band={cell.support_ends_band}
                                date={null}
                                rule={cell.support_end_rule}
                                showDate={false}
                              />
                              <VersionCell inst={cell} />
                            </span>
                          ) : null}
                        </TableCell>
                      )
                    })}
                    <TableCell>
                      <Link
                        to={`/edit/service/${encodeURIComponent(s.service_id)}?instance=${encodeURIComponent(i.instance_id)}`}
                        aria-label={`Edit ${s.display_name} ${i.display_name}`}
                        className="inline-flex size-6 items-center justify-center rounded hover:bg-surface-muted"
                      >
                        <PencilIcon className="size-3.5" />
                      </Link>
                    </TableCell>
                  </TableRow>
                ))}
              </Fragment>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  )
}
