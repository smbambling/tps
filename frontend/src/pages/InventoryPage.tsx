import { CopyIcon, PlusIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { usePlatforms, useServices, useTeams } from '@/api/queries'
import type { DuplicateKind } from '@/api/types'
import { DuplicateDialog } from '@/components/inventory/DuplicateDialog'
import { useEditorNav } from '@/components/inventory/editorState'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

export function InventoryPage() {
  const platforms = usePlatforms()
  const services = useServices()
  const teams = useTeams()
  const nav = useEditorNav()
  const [dup, setDup] = useState<{ kind: DuplicateKind; id: string; name: string } | null>(null)
  const teamName = (id: string) => teams.data?.find((t) => t.team_id === id)?.display_name ?? 'Unassigned'

  return (
    <div className="max-w-5xl space-y-6">
      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Platforms</h2>
          <Button size="sm" variant="outline" render={<Link to="/edit/platform/new" />}>
            <PlusIcon /> New platform
          </Button>
        </div>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>ID</TableHead>
              <TableHead>Category</TableHead>
              <TableHead>Team</TableHead>
              <TableHead className="w-10" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(platforms.data ?? []).map((p) => (
              <TableRow key={p.platform_id}>
                <TableCell>
                  <Link className="font-medium hover:underline" to={`/edit/platform/${encodeURIComponent(p.platform_id)}`}>
                    {p.display_name}
                  </Link>
                </TableCell>
                <TableCell className="font-mono text-xs">{p.platform_id}</TableCell>
                <TableCell className="text-xs">{p.category}</TableCell>
                <TableCell className="text-xs">{teamName(p.team_id)}</TableCell>
                <TableCell>
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    aria-label={`Duplicate ${p.display_name}`}
                    onClick={() => setDup({ kind: 'platform', id: p.platform_id, name: p.display_name })}
                  >
                    <CopyIcon />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>

      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">Services</h2>
          <Button size="sm" variant="outline" render={<Link to="/edit/service/new" />}>
            <PlusIcon /> New service
          </Button>
        </div>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>ID</TableHead>
              <TableHead>Instances</TableHead>
              <TableHead>Team</TableHead>
              <TableHead className="w-10" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(services.data ?? []).map((s) => (
              <TableRow key={s.service_id}>
                <TableCell>
                  <Link className="font-medium hover:underline" to={`/edit/service/${encodeURIComponent(s.service_id)}`}>
                    {s.display_name}
                  </Link>
                </TableCell>
                <TableCell className="font-mono text-xs">{s.service_id}</TableCell>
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
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    aria-label={`Duplicate ${s.display_name}`}
                    onClick={() => setDup({ kind: 'service', id: s.service_id, name: s.display_name })}
                  >
                    <CopyIcon />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>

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
