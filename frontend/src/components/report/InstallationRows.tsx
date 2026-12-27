import type { EvaluatedInstallation } from '@/api/types'
import { TableCell, TableRow } from '@/components/ui/table'
import { installationDepths } from '@/lib/installations'

import { LifecycleBadge, RunwayCell, VersionCell } from './badges'

/** Cells after the name, in table order; any other key renders an empty cell. */
export type InstallationColumn = 'version' | 'lifecycle' | 'support' | (string & {})

/** Child rows for an owner's installations, in the backend's order; a chart's components and a
 * runtime dependency nest one level under the row they belong to. */
export function InstallationRows({
  installations,
  indent = 1,
  columns,
}: {
  installations: EvaluatedInstallation[]
  indent?: number
  columns: InstallationColumn[]
}) {
  const depths = installationDepths(installations)
  return (
    <>
      {installations.map((inst, n) => (
        <TableRow key={`${inst.parent_installation_id ?? ''}/${inst.installation_id}`} className="bg-surface-muted">
          <TableCell />
          <TableCell style={{ paddingLeft: `${(indent + depths[n]) * 1.25}rem` }}>
            <span>{inst.product_display_name}</span>
            {inst.is_os_layer && <span className="ml-1 text-xs text-text-muted">OS</span>}
            {inst.kind === 'runtime_dependency' && <span className="ml-1 text-xs text-text-muted">runtime</span>}
            {inst.kind === 'chart' && <span className="ml-1 text-xs text-text-muted">chart</span>}
          </TableCell>
          {columns.map((c) =>
            c === 'version' ? (
              <TableCell key={c}>
                <VersionCell inst={inst} copy />
              </TableCell>
            ) : c === 'lifecycle' ? (
              <TableCell key={c}>
                <LifecycleBadge status={inst.lifecycle_status} activity={inst.release_line_activity} />
              </TableCell>
            ) : c === 'support' ? (
              <TableCell key={c}>
                <RunwayCell
                  band={inst.support_ends_band}
                  date={inst.support_end_date}
                  rule={inst.support_end_rule}
                  provider={inst.lifecycle_provider}
                  note={inst.lifecycle_note}
                />
              </TableCell>
            ) : (
              <TableCell key={c} />
            ),
          )}
        </TableRow>
      ))}
    </>
  )
}
