import type { EvaluatedBaseImage, EvaluatedInstallation } from '@/api/types'
import { TableCell, TableRow } from '@/components/ui/table'
import { contentImage, withBaseImages } from '@/lib/installations'

import { LifecycleBadge, RunwayCell, VersionCell } from './badges'
import { BASE_IMAGE_NOTE, BaseImageName, BuildBaseName, BuildOriginTag, ImageTagCell } from './BaseImageName'

/** Cells after the name, in table order; any other key renders an empty cell. */
export type InstallationColumn = 'version' | 'lifecycle' | 'support' | (string & {})

/** Child rows for an owner's installations, in the backend's order; a chart's components and a
 * runtime dependency nest one level under the row they belong to, and (D-65) a base image's
 * contents under its reference row. */
export function InstallationRows({
  installations,
  baseImages,
  indent = 1,
  columns,
}: {
  installations: EvaluatedInstallation[]
  baseImages?: EvaluatedBaseImage[]
  indent?: number
  columns: InstallationColumn[]
}) {
  return (
    <>
      {withBaseImages(installations, baseImages).map((e) =>
        e.type === 'base_image' ? (
          <TableRow key={`image/${e.ref.installation_id}`} className="bg-surface-muted">
            <TableCell />
            <TableCell style={{ paddingLeft: `${(indent + e.depth) * 1.25}rem` }}>
              <BaseImageName image={e.ref} />
            </TableCell>
            {columns.map((c) =>
              c === 'version' ? (
                <TableCell key={c}>
                  <ImageTagCell image={e.ref} copy />
                </TableCell>
              ) : c === 'lifecycle' ? (
                <TableCell key={c}>
                  <LifecycleBadge status={e.ref.lifecycle_status} />
                </TableCell>
              ) : c === 'support' ? (
                <TableCell key={c}>
                  <RunwayCell band={e.ref.support_ends_band} date={e.ref.support_end_date} note={BASE_IMAGE_NOTE} />
                </TableCell>
              ) : (
                <TableCell key={c} />
              ),
            )}
          </TableRow>
        ) : e.type === 'build_base' ? (
          <TableRow key={`base/${e.base.installation_id}`} className="bg-surface-muted">
            <TableCell />
            <TableCell style={{ paddingLeft: `${(indent + e.depth) * 1.25}rem` }}>
              <BuildBaseName base={e.base} />
            </TableCell>
            {columns.map((c) =>
              c === 'version' ? (
                <TableCell key={c}>
                  <ImageTagCell image={e.base} copy />
                </TableCell>
              ) : c === 'lifecycle' ? (
                <TableCell key={c}>
                  <LifecycleBadge status={e.base.lifecycle_status} />
                </TableCell>
              ) : c === 'support' ? (
                <TableCell key={c}>
                  <RunwayCell band={e.base.support_ends_band} date={e.base.support_end_date} note={BASE_IMAGE_NOTE} />
                </TableCell>
              ) : (
                <TableCell key={c} />
              ),
            )}
          </TableRow>
        ) : (
          <Row
            key={`${e.inst.parent_installation_id ?? ''}/${e.inst.installation_id}`}
            inst={e.inst}
            image={contentImage(
              e.inst,
              baseImages?.find((b) => b.installation_id === e.inst.image_installation_id),
            )}
            pad={indent + e.depth}
            columns={columns}
          />
        ),
      )}
    </>
  )
}

function Row({
  inst,
  image,
  pad,
  columns,
}: {
  inst: EvaluatedInstallation
  image?: Pick<EvaluatedBaseImage, 'update_to' | 'tags_url' | 'reference' | 'tag'>
  pad: number
  columns: InstallationColumn[]
}) {
  return (
        <TableRow className="bg-surface-muted">
          <TableCell />
          <TableCell style={{ paddingLeft: `${pad * 1.25}rem` }}>
            <span>{inst.product_display_name}</span>
            {inst.is_os_layer && (
              <span className="ml-1 text-xs text-text-muted">{inst.image_installation_id ? 'distro' : 'OS'}</span>
            )}
            {inst.kind === 'runtime_dependency' && <span className="ml-1 text-xs text-text-muted">runtime</span>}
            {inst.kind === 'chart' && <span className="ml-1 text-xs text-text-muted">chart</span>}
            <BuildOriginTag inst={inst} />
          </TableCell>
          {columns.map((c) =>
            c === 'version' ? (
              <TableCell key={c}>
                <VersionCell inst={inst} image={image} copy />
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
  )
}
