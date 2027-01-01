import { CircleHelpIcon, SearchIcon, SettingsIcon } from 'lucide-react'
import { Fragment, useCallback, useEffect, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'

import { LinkButton } from '@/components/page/LinkButton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { LIST_TEAM } from '@/components/report/listState'
import { HELP_PATH } from '@/components/report/tooltips'
import { preservedSearch, type SharedViewState } from '@/hooks/usePreservedViewState'
import { areaOf, lastPage, rememberPage, type Area } from '@/lib/areas'
import { AppMark } from '@/components/brand/AppMark'
import { cn } from '@/lib/utils'

import { CommandMenu } from './CommandMenu'
import { useCommandShortcut } from './useCommandShortcut'
import { EvidenceFooter } from './EvidenceDrawer'

/**
 * `also`: other paths under the item, such as a list page's record pages. `divider`: a rule
 * above the item, between the report pages and the list pages (D-53).
 */
type NavItem = {
  to: string
  label: string
  key: string | null
  shared?: SharedViewState
  also?: string[]
  divider?: boolean
}

// D-30: the sidebar lists only the current area's pages; D-47 and D-53 name the Report pages.
const NAV: Record<Area, NavItem[]> = {
  report: [
    { to: '/', label: 'Summary', key: 'summary' },
    { to: '/priorities', label: 'Priorities', key: 'priorities' },
    // D-89: known CVEs for the software that runs; under Priorities (user, 2026-12-31).
    { to: '/vulnerabilities', label: 'Vulnerabilities', key: 'vulnerabilities' },
    { to: '/assessments', label: 'Assessments', key: 'assessments' },
    { to: '/work', label: 'Completed work', key: 'work' },
    { to: '/platforms', label: 'Platforms', key: 'platforms', shared: LIST_TEAM, divider: true },
    { to: '/services', label: 'Services', key: 'services', shared: LIST_TEAM },
    { to: '/software', label: 'Software', key: 'software', shared: LIST_TEAM, also: ['/products'] },
  ],
  manage: [
    { to: '/inventory', label: 'Inventory', key: null },
    { to: '/catalog', label: 'Catalog', key: 'catalog' },
    { to: '/jira', label: 'Jira import', key: null },
    { to: '/missing-data', label: 'Missing data', key: 'missing-data' },
    // D-96: every risk acceptance; each opens its editor.
    { to: '/acceptances', label: 'Risk acceptances', key: 'acceptances' },
  ],
}

function hrefOf(n: NavItem): string {
  return n.key ? `${n.to}${preservedSearch(n.key, n.shared)}` : n.to
}

/** The item for this page: its own path, or a page under it (a record's page under its list). */
function isCurrent(n: NavItem, pathname: string): boolean {
  if (n.to === '/') return pathname === '/'
  return [n.to, ...(n.also ?? [])].some((p) => pathname === p || pathname.startsWith(`${p}/`))
}

/** Reports | Manage switch: a segmented control; each side returns to its last page. */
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
          {a === 'report' ? 'Reports' : 'Manage'}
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
          <div className="flex items-center gap-2 pt-1">
            <AppMark />
            {/* The name spelled out on two lines, its initials larger and bold so they read
                as TPS. */}
            <p className="min-w-0 text-sm leading-tight font-medium">
              <span className="block">
                <Initial>T</Initial>echnology <Initial>P</Initial>ortfolio{' '}
              </span>
              <span className="block">
                & <Initial>S</Initial>trategy
              </span>
            </p>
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
        <nav className="flex flex-col gap-0.5 px-3" aria-label={area === 'report' ? 'Reports' : 'Manage'}>
          {NAV[area].map((n) => (
            <Fragment key={n.to}>
            {n.divider && <hr aria-hidden className="mx-2 my-2 border-border" />}
            <Link
              to={hrefOf(n)}
              aria-current={isCurrent(n, location.pathname) ? 'page' : undefined}
              className={cn(
                'flex h-8 items-center rounded-md px-2 text-sm transition-colors',
                isCurrent(n, location.pathname)
                  ? 'bg-surface font-medium text-text shadow-raised'
                  : 'text-text-muted hover:text-text',
              )}
            >
              {n.label}
            </Link>
            </Fragment>
          ))}
        </nav>
        <div className="mt-auto flex items-end gap-1 border-t p-3">
          <div className="min-w-0 flex-1">
            <EvidenceFooter open={drawerOpen} onOpenChange={setDrawerOpen} />
          </div>
          {/* D-49: the help page sits in the footer, not the sidebar list. */}
          <Tooltip>
            <TooltipTrigger
              render={
                <LinkButton to={HELP_PATH} size="icon-sm" variant="ghost" aria-label="How to read the report" />
              }
            >
              <CircleHelpIcon />
            </TooltipTrigger>
            <TooltipContent>How to read the report</TooltipContent>
          </Tooltip>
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
        {/* One content width for every page (DESIGN §3): the window's width up to 1536 px,
            left-aligned. Forms and prose keep their own narrower measure inside it. */}
        <div className="max-w-[1536px]">
          <Outlet />
        </div>
      </main>
      <CommandMenu open={searchOpen} onOpenChange={setSearchOpen} />
    </div>
  )
}

/** A large bold initial in the sidebar name ("Technology Portfolio & Strategy" → TPS). */
function Initial({ children }: { children: string }) {
  return <span className="text-xl leading-none font-semibold">{children}</span>
}
