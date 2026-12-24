import type { EvaluatedInstallation } from '@/api/types'
import { TableCell, TableRow } from '@/components/ui/table'

import { LifecycleBadge, RunwayCell, VersionCell } from './badges'

/** Child rows for an owner's installations, in the backend's order. */
export function InstallationRows({
  installations,
  indent = 1,
  colSpanBefore = 0,
}: {
  installations: EvaluatedInstallation[]
  indent?: number
  colSpanBefore?: number
}) {
  return (
    <>
      {installations.map((inst) => (
        <TableRow key={`${inst.parent_installation_id ?? ''}/${inst.installation_id}`} className="bg-muted/30">
          <TableCell />
          <TableCell style={{ paddingLeft: `${indent * 1.25 + (inst.kind === 'runtime_dependency' ? 1.25 : 0)}rem` }}>
            <span className="text-sm">{inst.product_display_name}</span>
            {inst.is_os_layer && <span className="ml-1 text-xs text-muted-foreground">OS</span>}
            {inst.kind === 'runtime_dependency' && (
              <span className="ml-1 text-xs text-muted-foreground">runtime</span>
            )}
          </TableCell>
          {colSpanBefore > 0 && <TableCell colSpan={colSpanBefore} />}
          <TableCell>
            <VersionCell inst={inst} />
          </TableCell>
          <TableCell>
            <LifecycleBadge status={inst.lifecycle_status} />
          </TableCell>
          <TableCell>
            <RunwayCell
              band={inst.support_ends_band}
              date={inst.support_end_date}
              rule={inst.support_end_rule}
              provider={inst.lifecycle_provider}
            />
          </TableCell>
        </TableRow>
      ))}
    </>
  )
}
