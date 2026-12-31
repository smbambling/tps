import { PlusIcon, SearchIcon } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router'

import { usePlatforms, useProducts, useServices } from '@/api/queries'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { platformHref, productHref, serviceHref } from '@/lib/routes'
import { cn } from '@/lib/utils'

interface Entry {
  key: string
  label: string
  /** Platform, Service, Product, Page, or Create. */
  group: string
  hint?: string
  to: string
}

const CREATE: Entry[] = [
  { key: 'new-product', label: 'New product', group: 'Create', to: '/catalog/new' },
  { key: 'new-platform', label: 'New platform', group: 'Create', to: '/edit/platform/new' },
  { key: 'new-service', label: 'New service', group: 'Create', to: '/edit/service/new' },
]
/** D-53: the report pages, offered once something is typed. */
const PAGES: Entry[] = [
  { key: 'page-summary', label: 'Summary', group: 'Page', to: '/' },
  { key: 'page-priorities', label: 'Priorities', group: 'Page', to: '/priorities' },
  { key: 'page-vulnerabilities', label: 'Vulnerabilities', group: 'Page', to: '/vulnerabilities' },
  { key: 'page-assessments', label: 'Assessments', group: 'Page', to: '/assessments' },
  { key: 'page-work', label: 'Completed work', group: 'Page', to: '/work' },
]
const MAX_PER_GROUP = 8

/**
 * Search platforms, services and products by name or ID, plus create actions (D-30).
 * Name matching only; nothing here ranks risk.
 */
export function CommandMenu({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="top-24 max-w-lg translate-y-0 gap-0 p-0 sm:max-w-lg" showCloseButton={false}>
        <DialogTitle className="sr-only">Search</DialogTitle>
        {open && <CommandList onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  )
}

function CommandList({ onDone }: { onDone: () => void }) {
  const navigate = useNavigate()
  const platforms = usePlatforms()
  const services = useServices()
  const products = useProducts()
  const [q, setQ] = useState('')
  const [active, setActive] = useState(0)

  const entries = useMemo(() => {
    const needle = q.trim().toLowerCase()
    const hit = (...v: string[]) => !needle || v.some((s) => s.toLowerCase().includes(needle))
    const take = (list: Entry[]) => list.filter((e) => hit(e.label, e.hint ?? '')).slice(0, MAX_PER_GROUP)
    return [
      ...take(
        (platforms.data ?? []).map((p) => ({
          key: `p:${p.platform_id}`,
          label: p.display_name,
          hint: p.platform_id,
          group: 'Platform',
          to: platformHref(p.platform_id),
        })),
      ),
      ...take(
        (services.data ?? []).map((s) => ({
          key: `s:${s.service_id}`,
          label: s.display_name,
          hint: s.service_id,
          group: 'Service',
          to: serviceHref(s.service_id),
        })),
      ),
      ...take(
        (products.data ?? []).map((p) => ({
          key: `c:${p.product_id}`,
          label: p.display_name,
          hint: p.product_id,
          group: 'Product',
          to: productHref(p.product_id),
        })),
      ),
      ...(needle ? PAGES.filter((e) => hit(e.label)) : []),
      ...CREATE.filter((e) => hit(e.label)),
    ]
  }, [q, platforms.data, services.data, products.data])

  const current = Math.min(active, Math.max(0, entries.length - 1))
  const go = (e: Entry | undefined) => {
    if (!e) return
    onDone()
    navigate(e.to)
  }

  return (
    <div
      onKeyDown={(e) => {
        if (e.key === 'ArrowDown') {
          e.preventDefault()
          setActive((current + 1) % Math.max(1, entries.length))
        } else if (e.key === 'ArrowUp') {
          e.preventDefault()
          setActive((current - 1 + entries.length) % Math.max(1, entries.length))
        } else if (e.key === 'Enter') {
          e.preventDefault()
          go(entries[current])
        }
      }}
    >
      <div className="flex items-center gap-2 border-b px-3">
        <SearchIcon className="size-4 text-text-muted" aria-hidden />
        <input
          autoFocus
          role="combobox"
          aria-expanded
          aria-controls="command-list"
          aria-activedescendant={entries[current] ? `cmd-${entries[current].key}` : undefined}
          aria-label="Search platforms, services and products"
          placeholder="Search platforms, services and products"
          className="h-11 flex-1 bg-transparent text-sm outline-none placeholder:text-text-muted"
          value={q}
          onChange={(e) => {
            setQ(e.target.value)
            setActive(0)
          }}
        />
      </div>
      <ul id="command-list" role="listbox" aria-label="Results" className="max-h-80 overflow-y-auto p-1">
        {entries.length === 0 && <li className="px-3 py-6 text-center text-sm text-text-muted">No matches</li>}
        {entries.map((e, i) => (
          <li
            key={e.key}
            id={`cmd-${e.key}`}
            role="option"
            aria-selected={i === current}
            className={cn(
              'flex h-9 cursor-pointer items-center gap-2 rounded-md px-2 text-sm',
              i === current && 'bg-primary-subtle',
            )}
            onMouseMove={() => setActive(i)}
            onClick={() => go(e)}
          >
            {e.group === 'Create' && <PlusIcon className="size-4 text-text-muted" aria-hidden />}
            <span className="truncate">{e.label}</span>
            {e.hint && <span className="truncate font-mono text-xs text-text-muted">{e.hint}</span>}
            <span className="ml-auto text-xs text-text-muted">{e.group}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
