import { SearchIcon, SettingsIcon } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'

import { LinkButton } from '@/components/page/LinkButton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { preservedSearch } from '@/hooks/usePreservedViewState'
import { areaOf, lastPage, rememberPage, type Area } from '@/lib/areas'
import { AppMark } from '@/components/brand/AppMark'
import { cn } from '@/lib/utils'

import { CommandMenu } from './CommandMenu'
import { useCommandShortcut } from './useCommandShortcut'
import { EvidenceFooter } from './EvidenceDrawer'

type NavItem = { to: string; label: string; key: string | null }

// D-30: the sidebar lists only the current area's pages.
const NAV: Record<Area, NavItem[]> = {
  report: [
    { to: '/', label: 'Home', key: 'home' },
    { to: '/overview', label: 'Overview', key: 'overview' },
    { to: '/matrix', label: 'Service matrix', key: 'matrix' },
    { to: '/work', label: 'Completed work', key: 'work' },
  ],
  manage: [
    { to: '/inventory', label: 'Inventory', key: null },
    { to: '/catalog', label: 'Catalog', key: 'catalog' },
    { to: '/jira', label: 'Jira import', key: null },
  ],
}

function overviewHref(): string {
  const tab = sessionStorage.getItem('tps:overview:tab') ?? 'platforms'
  return `/overview/${tab}${preservedSearch(`overview:${tab}`)}`
}

function hrefOf(n: NavItem): string {
  if (n.key === 'overview') return overviewHref()
  if (n.key === 'home') return `/${preservedSearch('home')}`
  return n.key ? `${n.to}${preservedSearch(n.key)}` : n.to
}

/** Report | Manage switch: a segmented control; each side returns to its last page. */
function AreaSwitch({ area }: { area: Area }) {
  const navigate = useNavigate()
  return (
    <div role="group" aria-label="Area" className="grid grid-cols-2 gap-0.5 rounded-lg bg-border p-0.5">
      {(['report', 'manage'] as const).map((a) => (
        <button
          key={a}
          type="button"
          aria-pressed={area === a}
          onClick={() => area !== a && navigate(lastPage(a))}
          className={cn(
            'h-7 rounded-md text-[13px] font-medium transition-colors',
            area === a ? 'bg-surface text-text shadow-raised' : 'text-text-muted hover:text-text',
          )}
        >
          {a === 'report' ? 'Report' : 'Manage'}
        </button>
      ))}
    </div>
  )
}

export function AppShell() {
  const location = useLocation() // re-render nav links (stored view state) on navigation
  const area = areaOf(location.pathname)
  const [searchOpen, setSearchOpen] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const openSearch = useCallback(() => setSearchOpen(true), [])
  useCommandShortcut(openSearch)

  useEffect(() => rememberPage(location.pathname, location.search), [location.pathname, location.search])

  return (
    <div className="flex min-h-screen bg-background text-text">
      <aside className="sticky top-0 flex h-screen w-60 shrink-0 flex-col border-r bg-sidebar">
        <div className="space-y-3 p-3">
          <div className="flex items-center gap-2 px-2 pt-1">
            <AppMark />
            <div className="min-w-0 leading-tight">
              <p className="text-sm font-semibold">TPS</p>
              <p className="text-xs text-text-muted">Technology Portfolio & Strategy</p>
            </div>
          </div>
          <AreaSwitch area={area} />
          <button
            type="button"
            onClick={openSearch}
            className="flex h-8 w-full items-center gap-2 rounded-lg border border-border-strong bg-surface px-2 text-[13px] text-text-muted hover:text-text"
          >
            <SearchIcon className="size-4" aria-hidden />
            Search
            <kbd className="ml-auto font-mono text-xs">⌘K</kbd>
          </button>
        </div>
        <nav className="flex flex-col gap-0.5 px-3" aria-label={area === 'report' ? 'Report' : 'Manage'}>
          {NAV[area].map((n) => (
            <NavLink
              key={n.to}
              end={n.to === '/'}
              to={hrefOf(n)}
              className={({ isActive }) =>
                cn(
                  'flex h-8 items-center rounded-md px-2 text-sm transition-colors',
                  isActive || location.pathname.startsWith(`${n.to}/`)
                    ? 'bg-surface font-medium text-text shadow-raised'
                    : 'text-text-muted hover:text-text',
                )
              }
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto flex items-end gap-1 border-t p-3">
          <div className="min-w-0 flex-1">
            <EvidenceFooter open={drawerOpen} onOpenChange={setDrawerOpen} />
          </div>
          <Tooltip>
            <TooltipTrigger
              render={<LinkButton to="/settings" size="icon-sm" variant="ghost" aria-label="Settings" />}
            >
              <SettingsIcon />
            </TooltipTrigger>
            <TooltipContent>Settings</TooltipContent>
          </Tooltip>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-8 py-6">
        <Outlet />
      </main>
      <CommandMenu open={searchOpen} onOpenChange={setSearchOpen} />
    </div>
  )
}
