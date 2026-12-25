import { CopyIcon, PencilIcon, PlusIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { useLabels } from '@/api/queries'
import type { DuplicateKind } from '@/api/types'
import { DuplicateDialog } from '@/components/inventory/DuplicateDialog'
import { useEditorNav } from '@/components/inventory/editorState'
import { useInventoryRows } from '@/components/inventory/inventoryRows'
import { EmptyState, PageHeader, SearchInput, Section, Toolbar } from '@/components/page/Page'
import { LinkButton } from '@/components/page/LinkButton'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { usePreservedViewState } from '@/hooks/usePreservedViewState'
import { platformHref, serviceHref } from '@/lib/routes'

export function InventoryPage() {
  const nav = useEditorNav()
  const [dup, setDup] = useState<{
    kind: DuplicateKind
    id: string
    name: string
  } | null>(null)
  const { label } = useLabels()
  const [view, setView] = usePreservedViewState('inventory', { q: '' })
  const search = view.q
  const setSearch = (q: string) => setView({ q })
  const { platforms, services, teamName, platformRows, serviceRows } = useInventoryRows(search)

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
      <Toolbar>
        <SearchInput
          label="Search inventory"
          placeholder="Search by name, ID, team or instance"
          value={search}
          onChange={setSearch}
          className="w-80"
        />
      </Toolbar>
      <Section title="Platforms" description={`${platformRows.length} of ${platforms.data?.length ?? 0}`}>
        {platforms.data?.length === 0 ? (
          <EmptyState
            title="No platforms yet"
            action={
              <LinkButton size="sm" to="/edit/platform/new">
                <PlusIcon /> New platform
              </LinkButton>
            }
          >
            Add the VMs, clusters and appliances your services run on.
          </EmptyState>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Category</TableHead>
                <TableHead>Team</TableHead>
                <TableHead className="w-44" />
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
                  <TableCell className="text-xs">{label('PlatformCategory', p.category)}</TableCell>
                  <TableCell className="text-xs">{teamName(p.team_id)}</TableCell>
                  <TableCell>
                    <LinkButton
                      size="sm"
                      variant="ghost"
                      aria-label={`Edit ${p.display_name}`}
                      to={`/edit/platform/${encodeURIComponent(p.platform_id)}`}
                    >
                      <PencilIcon /> Edit
                    </LinkButton>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`Duplicate ${p.display_name}`}
                      onClick={() =>
                        setDup({
                          kind: 'platform',
                          id: p.platform_id,
                          name: p.display_name,
                        })
                      }
                    >
                      <CopyIcon /> Duplicate
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Section>

      <Section title="Services" description={`${serviceRows.length} of ${services.data?.length ?? 0}`}>
        {services.data?.length === 0 ? (
          <EmptyState
            title="No services yet"
            action={
              <LinkButton size="sm" to="/edit/service/new">
                <PlusIcon /> New service
              </LinkButton>
            }
          >
            Add a service, then its instances and the software each one runs.
          </EmptyState>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Instances</TableHead>
                <TableHead>Team</TableHead>
                <TableHead className="w-44" />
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
                  <TableCell className="text-xs">
                    {s.instances.map((i, n) => (
                      <span key={i.instance_id}>
                        {n > 0 && ', '}
                        <Link
                          className="hover:underline"
                          to={`/edit/service/${encodeURIComponent(s.service_id)}?instance=${encodeURIComponent(i.instance_id)}`}
                        >
                          {i.display_name}
                        </Link>
                      </span>
                    ))}
                  </TableCell>
                  <TableCell className="text-xs">{teamName(s.team_id)}</TableCell>
                  <TableCell>
                    <LinkButton
                      size="sm"
                      variant="ghost"
                      aria-label={`Edit ${s.display_name}`}
                      to={`/edit/service/${encodeURIComponent(s.service_id)}`}
                    >
                      <PencilIcon /> Edit
                    </LinkButton>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`Duplicate ${s.display_name}`}
                      onClick={() =>
                        setDup({
                          kind: 'service',
                          id: s.service_id,
                          name: s.display_name,
                        })
                      }
                    >
                      <CopyIcon /> Duplicate
                    </Button>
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
