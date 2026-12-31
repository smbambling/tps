import { Fragment } from 'react'
import { LinkIcon, PencilIcon } from 'lucide-react'

import { useSoftwareView } from '@/api/queries'
import type { PackageType, SoftwareRow, SoftwareUsage } from '@/api/types'
import { NameLink } from '@/components/page/CellTip'
import { EmptyNothing, LoadFailed, SkeletonTable } from '@/components/page/States'
import { ColumnHeader, DeprecatedChartTag, LifecycleBadge, RunwayCell, VersionCell } from '@/components/report/badges'
import { ExpandButton, FocusCounts, Pager, SharedSetTag } from '@/components/report/controls'
import { ListEmpty, ListPageFrame, ListToolbar, NameHead } from '@/components/report/listPage'
import { KIND_LABELS, useListState, useSort } from '@/components/report/listState'
import { ImageContents, InImageChip, SectionHeading, SupportFrom } from '@/components/report/softwareRows'
import { TOOLTIPS } from '@/components/report/tooltips'
import { IconAction, SortableHead, type ColumnDef } from '@/components/table/toolkit'
import { sortRows, useTableSettings } from '@/components/table/tableState'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedScroll } from '@/hooks/usePreservedViewState'
import { cn } from '@/lib/utils'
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

/** D-81: the backend's rows split into their sections, in the order it sent them (it
 *  orders by section before paging; layout only). */
function sectionsOf(rows: SoftwareRow[]): { kind: PackageType; rows: SoftwareRow[] }[] {
  const out: { kind: PackageType; rows: SoftwareRow[] }[] = []
  for (const r of rows) {
    const kind = r.kind_group ?? (r.package_type as PackageType)
    const last = out.at(-1)
    if (last?.kind === kind) last.rows.push(r)
    else out.push({ kind, rows: [r] })
  }
  return out
}

const SOFTWARE_COLUMNS: ColumnDef[] = [
  { key: 'name', label: 'Product', hideable: false },
  { key: 'installs', label: 'Installs' },
  { key: 'version', label: 'Version' },
  { key: 'lifecycle', label: 'Lifecycle' },
  { key: 'support', label: 'Support ends', hideable: false },
]

/** D-88: a section's column header row, the same in every section. Only the first sticks. */
function SoftwareHeadRow({ s, show, first }: { s: ReturnType<typeof useSort>; show: (c: string) => boolean; first: boolean }) {
  const head = cn(!first && 'static rounded-none')
  return (
    <TableRow className="hover:bg-transparent">
      <TableHead className={cn('w-8 pr-0', head)} />
      <NameHead label="Product" s={s} className={head} />
      {show('installs') &&
        (s.enabled ? (
          <SortableHead column="installs" sort={s.sort} onSort={s.onSort} className={head}>
            <ColumnHeader tip={TOOLTIPS.installCount}>Installs</ColumnHeader>
          </SortableHead>
        ) : (
          <TableHead className={head}>
            <ColumnHeader tip={TOOLTIPS.installCount}>Installs</ColumnHeader>
          </TableHead>
        ))}
      {show('version') && (
        <TableHead className={head}>
          <ColumnHeader tip={TOOLTIPS.softwareVersion}>Version</ColumnHeader>
        </TableHead>
      )}
      {show('lifecycle') && (
        <TableHead className={head}>
          <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
        </TableHead>
      )}
      <TableHead className={head}>
        <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
      </TableHead>
      <TableHead className={cn('w-12', head)}>
        <span className="sr-only">Actions</span>
      </TableHead>
    </TableRow>
  )
}

/** Software (D-47): each product once, at its most-at-risk installation. */
export function SoftwarePage() {
  const t = useListState('software')
  const q = useSoftwareView(t.params)
  const settings = useTableSettings('software')
  usePreservedScroll('software', q.isSuccess)
  const data = q.data
  const s = useSort(t, data?.page.total ?? 0, data?.page.page_size ?? 0)
  const { show } = settings
  // Column sorting sorts within each section (D-81).
  const sections = data
    ? sectionsOf(data.rows).map((sec) => ({
        ...sec,
        rows: sortRows(sec.rows, s.sort, (r, c) => (c === 'installs' ? r.installation_count : r.display_name)),
      }))
    : []
  const rows = sections.flatMap((sec) => sec.rows)
  const colSpan = 4 + (show('installs') ? 1 : 0) + (show('version') ? 1 : 0) + (show('lifecycle') ? 1 : 0)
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
        kindCounts={data?.kind_counts}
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
              {sections.map((sec, i) => {
                // D-88: each section repeats the column header row under its heading. The
                // first section's pair is the thead (fit to width counts its cells) and sticks;
                // later ones scroll with their rows.
                const head = (
                  <>
                    <SectionHeading kind={sec.kind} count={data.kind_counts?.[sec.kind] ?? sec.rows.length} colSpan={colSpan} />
                    <SoftwareHeadRow s={s} show={show} first={i === 0} />
                  </>
                )
                return (
                  <Fragment key={sec.kind}>
                    {i === 0 && <TableHeader>{head}</TableHeader>}
                    <TableBody aria-label={KIND_LABELS[sec.kind]}>
                      {i > 0 && head}
                  {sec.rows.map((r) => {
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
                                <span className="ml-2 shrink-0 text-xs font-normal text-text-muted group-data-[fit]/table:sr-only">operating system</span>
                              )}
                              {r.package_type === 'image' && (
                                <span className="ml-2 shrink-0 text-xs font-normal text-text-muted group-data-[fit]/table:sr-only">container image</span>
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
                              <span className="flex min-w-0 items-center gap-2">
                                <LifecycleBadge status={m.lifecycle_status} activity={m.release_line_activity} />
                                <SupportFrom from={m.support_from} />
                              </span>
                            </TableCell>
                          )}
                          <TableCell>
                            <span className="flex min-w-0 items-center gap-2">
                              <RunwayCell
                                band={m.support_ends_band}
                                date={m.support_end_date}
                                rule={m.support_end_rule}
                                provider={m.lifecycle_provider}
                                note={m.support_note ?? m.lifecycle_note}
                              />
                              <SupportFrom from={m.support_from} />
                            </span>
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
                            const contents = u.contents ?? []
                            // D-81: a product inside an image names the image, not its instances.
                            const inImage = u.installation.kind !== 'base_image' ? u.installation.image_reference : null
                            const shared = group.length > 1 && u.service_display_name && (
                              <SharedSetTag
                                count={group.length}
                                text={`${group.length} instances of ${u.service_display_name} run this from the same software set: ${names}. ${TOOLTIPS.sharedProfile.text}`}
                              />
                            )
                            return (
                              <TableRow
                                key={`${u.owner_type}:${u.owner_id}:${u.installation.installation_id}`}
                                className="bg-surface-muted"
                              >
                                <TableCell />
                                <TableCell className="max-w-0 pl-6">
                                  {contents.length > 0 ? (
                                    <span className="flex min-w-0 items-center gap-2">
                                      <ImageContents contents={contents} />
                                      <span className="min-w-0 shrink-[2] truncate text-text-muted">
                                        {u.service_display_name ? `${u.service_display_name} ${names}` : names}
                                      </span>
                                      {shared}
                                    </span>
                                  ) : inImage && u.service_display_name ? (
                                    <span className="flex min-w-0 items-center gap-2">
                                      <span className="shrink-0">{u.service_display_name}</span>
                                      <InImageChip reference={inImage} names={names} />
                                      {shared}
                                    </span>
                                  ) : u.service_display_name ? (
                                    <span className="flex min-w-0 items-center gap-2">
                                      <span className="shrink-0">{u.service_display_name}</span>
                                      <span className="min-w-0 truncate text-text-muted">{names}</span>
                                      {shared}
                                    </span>
                                  ) : (
                                    <span className="flex min-w-0 items-center gap-2">
                                      <span className="min-w-0 truncate">{u.owner_display_name}</span>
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
                                    <span className="flex min-w-0 items-center gap-2">
                                      <LifecycleBadge status={u.installation.lifecycle_status} activity={u.installation.release_line_activity} />
                                      <SupportFrom from={u.installation.support_from} />
                                    </span>
                                  </TableCell>
                                )}
                                <TableCell>
                                  <span className="flex min-w-0 items-center gap-2">
                                    <RunwayCell
                                      band={u.installation.support_ends_band}
                                      date={u.installation.support_end_date}
                                      rule={u.installation.support_end_rule}
                                      provider={u.installation.lifecycle_provider}
                                      note={u.installation.support_note ?? u.installation.lifecycle_note}
                                    />
                                    <SupportFrom from={u.installation.support_from} />
                                  </span>
                                </TableCell>
                                <TableCell />
                              </TableRow>
                            )
                          })}
                      </Fragment>
                    )
                  })}
                    </TableBody>
                  </Fragment>
                )
              })}
            </Table>
          )}
          <Pager page={data.page} onPage={(n) => t.update({ page: String(n) })} />
        </>
      )}
    </ListPageFrame>
  )
}
