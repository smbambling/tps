import { PencilIcon, PlusIcon } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router'

import { useLabels, useRecordStatuses } from '@/api/queries'
import type { DuplicateKind, RecordStatus } from '@/api/types'
import { DuplicateDialog } from '@/components/inventory/DuplicateDialog'
import { useEditorNav } from '@/components/inventory/editorState'
import { INVENTORY_VIEW, useInventoryRows } from '@/components/inventory/inventoryRows'
import { LinkButton } from '@/components/page/LinkButton'
import { PageHeader, SearchInput, Section, Toolbar } from '@/components/page/Page'
import { EmptyNoMatches, EmptyNothing, SkeletonTable } from '@/components/page/States'
import { ColumnHeader, LifecycleBadge, RunwayCell } from '@/components/report/badges'
import { TOOLTIPS } from '@/components/report/tooltips'
import { ActiveFilters, FilterChip, IconAction, RowMenu, type ActiveFilter } from '@/components/table/toolkit'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { platformEditHref, platformHref, serviceEditHref, serviceHref } from '@/lib/routes'

const CATEGORIES = ['physical', 'vm', 'cluster', 'managed', 'appliance', 'other'] as const

export function InventoryPage() {
  const nav = useEditorNav()
  const navigate = useNavigate()
  const [dup, setDup] = useState<{ kind: DuplicateKind; id: string; name: string } | null>(null)
  const { label } = useLabels()
  const [view, setView] = usePreservedViewState('inventory', INVENTORY_VIEW)
  const { platforms, services, teamName, searchedPlatforms, platformRows, serviceRows } = useInventoryRows(view)
  const statuses = useRecordStatuses().data
  const clear = () => setView({ q: '', category: '' })

  const filters: ActiveFilter[] = []
  if (view.q) filters.push({ key: 'q', label: `Search: ${view.q}`, onRemove: () => setView({ q: '' }) })
  if (view.category)
    filters.push({
      key: 'category',
      label: `Category: ${label('PlatformCategory', view.category)}`,
      onRemove: () => setView({ category: '' }),
    })
  const categories = CATEGORIES.filter((c) => searchedPlatforms.some((p) => p.category === c) || view.category === c)

  const menu = (kind: DuplicateKind, id: string, name: string) => (
    <RowMenu
      label={name}
      items={[
        { label: 'Edit', onSelect: () => navigate(kind === 'platform' ? platformEditHref(id) : serviceEditHref(id)) },
        { label: 'Duplicate', onSelect: () => setDup({ kind, id, name }) },
        { label: 'View in report', onSelect: () => navigate(kind === 'platform' ? platformHref(id) : serviceHref(id)) },
      ]}
    />
  )

  return (
    <div className="max-w-6xl space-y-6">
      <PageHeader
        title="Inventory"
        actions={
          <>
            <LinkButton size="sm" variant="outline" to="/edit/service/new">
              <PlusIcon /> New service
            </LinkButton>
            <LinkButton size="sm" to="/edit/platform/new">
              <PlusIcon /> New platform
            </LinkButton>
          </>
        }
      />
      <div className="space-y-2">
        <Toolbar>
          <SearchInput
            label="Search inventory"
            placeholder="Search by name, ID, team or instance"
            value={view.q}
            onChange={(q) => setView({ q })}
            className="w-80"
          />
        </Toolbar>
        <ActiveFilters filters={filters} onClearAll={clear} />
      </div>

      <Section
        title="Platforms"
        actions={
          <span className="font-mono text-xs text-text-muted">
            {platformRows.length} of {platforms.data?.length ?? 0}
          </span>
        }
      >
        {categories.length > 1 && (
          <Toolbar>
            {categories.map((c) => (
              <FilterChip
                key={c}
                active={view.category === c}
                count={searchedPlatforms.filter((p) => p.category === c).length}
                onClick={() => setView({ category: view.category === c ? '' : c })}
              >
                {label('PlatformCategory', c)}
              </FilterChip>
            ))}
          </Toolbar>
        )}
        {!platforms.data ? (
          <SkeletonTable columns={5} rows={3} />
        ) : platforms.data.length === 0 ? (
          <EmptyNothing
            title="No platforms yet"
            action={
              <LinkButton size="sm" to="/edit/platform/new">
                <PlusIcon /> New platform
              </LinkButton>
            }
          >
            Add the VMs, clusters and appliances your services run on.
          </EmptyNothing>
        ) : platformRows.length === 0 ? (
          <EmptyNoMatches onClear={clear} />
        ) : (
          <Table aria-label="Platforms">
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Category</TableHead>
                <TableHead>Team</TableHead>
                <StatusHeads />
                <TableHead className="w-20">
                  <span className="sr-only">Actions</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {platformRows.map((p) => (
                <TableRow key={p.platform_id}>
                  <TableCell>
                    <Link className="font-medium hover:underline" to={platformHref(p.platform_id)}>
                      {p.display_name}
                    </Link>
                  </TableCell>
                  <TableCell>{label('PlatformCategory', p.category)}</TableCell>
                  <TableCell className="text-text-muted">{teamName(p.team_id)}</TableCell>
                  <StatusCells status={statuses?.platforms[p.platform_id]} loading={!statuses} />
                  <TableCell>
                    <Actions>
                      <IconAction label={`Edit ${p.display_name}`} to={platformEditHref(p.platform_id)}>
                        <PencilIcon />
                      </IconAction>
                      {menu('platform', p.platform_id, p.display_name)}
                    </Actions>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Section>

      <Section
        title="Services"
        actions={
          <span className="font-mono text-xs text-text-muted">
            {serviceRows.length} of {services.data?.length ?? 0}
          </span>
        }
      >
        {!services.data ? (
          <SkeletonTable columns={5} rows={3} />
        ) : services.data.length === 0 ? (
          <EmptyNothing
            title="No services yet"
            action={
              <LinkButton size="sm" to="/edit/service/new">
                <PlusIcon /> New service
              </LinkButton>
            }
          >
            Add a service, then its instances and the software each one runs.
          </EmptyNothing>
        ) : serviceRows.length === 0 ? (
          <EmptyNoMatches onClear={clear} />
        ) : (
          <Table aria-label="Services">
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Instances</TableHead>
                <TableHead>Team</TableHead>
                <StatusHeads />
                <TableHead className="w-20">
                  <span className="sr-only">Actions</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {serviceRows.map((s) => (
                <TableRow key={s.service_id}>
                  <TableCell>
                    <Link className="font-medium hover:underline" to={serviceHref(s.service_id)}>
                      {s.display_name}
                    </Link>
                  </TableCell>
                  <TableCell>
                    <span className="block max-w-[32ch] truncate" title={s.instances.map((i) => i.display_name).join(', ')}>
                      {s.instances.map((i, n) => (
                        <span key={i.instance_id}>
                          {n > 0 && ', '}
                          <Link
                            className="hover:underline"
                            to={`${serviceEditHref(s.service_id)}?instance=${encodeURIComponent(i.instance_id)}`}
                          >
                            {i.display_name}
                          </Link>
                        </span>
                      ))}
                    </span>
                  </TableCell>
                  <TableCell className="text-text-muted">{teamName(s.team_id)}</TableCell>
                  <StatusCells status={statuses?.services[s.service_id]} loading={!statuses} />
                  <TableCell>
                    <Actions>
                      <IconAction label={`Edit ${s.display_name}`} to={serviceEditHref(s.service_id)}>
                        <PencilIcon />
                      </IconAction>
                      {menu('service', s.service_id, s.display_name)}
                    </Actions>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Section>

      {dup && (
        <DuplicateDialog
          open
          onOpenChange={(o) => !o && setDup(null)}
          kind={dup.kind}
          sourceId={dup.id}
          name={dup.name}
          onReady={(d) => nav.open(`/edit/${d.target_type}/new`, { duplicate: d })}
        />
      )}
    </div>
  )
}

const Actions = ({ children }: { children: ReactNode }) => <span className="flex items-center justify-end gap-1">{children}</span>

function StatusHeads() {
  return (
    <>
      <TableHead>
        <ColumnHeader tip={TOOLTIPS.lifecycle}>Lifecycle</ColumnHeader>
      </TableHead>
      <TableHead>
        <ColumnHeader tip={TOOLTIPS.supportEnds}>Support ends</ColumnHeader>
      </TableHead>
    </>
  )
}

/** The record's own status from the report (backend-computed); new records wait for a rebuild. */
function StatusCells({ status, loading }: { status: RecordStatus | undefined; loading: boolean }) {
  if (!status)
    return (
      <TableCell colSpan={2} className="text-xs text-text-muted">
        {loading ? '' : 'Not in the report yet'}
      </TableCell>
    )
  return (
    <>
      <TableCell>
        <LifecycleBadge status={status.lifecycle_status} />
      </TableCell>
      <TableCell>
        <RunwayCell band={status.support_ends_band} date={status.earliest_support_end_date} />
      </TableCell>
    </>
  )
}
