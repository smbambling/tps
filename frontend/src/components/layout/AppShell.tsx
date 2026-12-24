import { RefreshCwIcon } from 'lucide-react'
import { NavLink, Outlet, useLocation } from 'react-router'

import { useRebuild, useReportStatus } from '@/api/queries'
import { Button } from '@/components/ui/button'
import { preservedSearch } from '@/hooks/usePreservedViewState'
import { cn } from '@/lib/utils'

import { EvidenceControl } from './EvidenceControl'

const NAV = [
  { to: '/overview', label: 'Overview', key: 'overview' },
  { to: '/matrix', label: 'Service matrix', key: 'matrix' },
  { to: '/work', label: 'Completed work', key: 'work' },
  { to: '/inventory', label: 'Inventory', key: null },
  { to: '/teams', label: 'Teams', key: null },
  { to: '/catalog', label: 'Catalog', key: null },
  { to: '/jira', label: 'Jira', key: null },
]

function overviewHref(): string {
  const tab = sessionStorage.getItem('tps:overview:tab') ?? 'platforms'
  return `/overview/${tab}${preservedSearch(`overview:${tab}`)}`
}

export function AppShell() {
  const status = useReportStatus()
  const rebuild = useRebuild()
  useLocation() // re-render nav links (stored view state) on navigation
  const meta = status.data
  const warnings = meta?.build_warnings ?? []

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside className="sticky top-0 flex h-screen w-48 shrink-0 flex-col border-r bg-sidebar">
        <div className="px-4 py-3">
          <h1 className="text-sm font-semibold">TPS</h1>
          <p className="text-xs text-muted-foreground">Technology Portfolio & Strategy</p>
        </div>
        <nav className="flex flex-col gap-0.5 px-2" aria-label="Sections">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={
                n.key === 'overview'
                  ? overviewHref()
                  : n.key
                    ? `${n.to}${preservedSearch(n.key)}`
                    : n.to
              }
              className={({ isActive }) =>
                cn(
                  'rounded-md px-2 py-1.5 text-sm hover:bg-sidebar-accent',
                  isActive && 'bg-sidebar-accent font-medium',
                )
              }
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto space-y-2 border-t p-3">
          <EvidenceControl />
          <Button
            size="sm"
            variant="outline"
            className="w-full"
            disabled={rebuild.isPending}
            onClick={() => rebuild.mutate()}
          >
            <RefreshCwIcon className={cn(rebuild.isPending && 'animate-spin')} />
            Rebuild report
          </Button>
          {meta && (
            <p className="text-xs text-muted-foreground" aria-label="Report status">
              Assessed {meta.assessment_date}
              <br />
              Built {new Date(meta.generated_at).toLocaleTimeString()}
            </p>
          )}
          {rebuild.isError && (
            <p role="alert" className="text-xs text-destructive">
              Rebuild failed: {rebuild.error.message}
            </p>
          )}
          {warnings.length > 0 && (
            <ul role="status" className="space-y-1 text-xs text-amber-700">
              {warnings.map((w) => (
                <li key={w.at}>{w.message}</li>
              ))}
            </ul>
          )}
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-4">
        <Outlet />
      </main>
    </div>
  )
}
