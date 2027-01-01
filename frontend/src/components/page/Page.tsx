import { ChevronLeftIcon, SearchIcon } from 'lucide-react'
import { Link } from 'react-router'
import { useEffect, type ReactNode } from 'react'

import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'

/**
 * Page template (D-30): title, one optional line only when it adds information, primary
 * action at the top right. No hero, no eyebrow.
 */
export function PageHeader({
  title,
  description,
  actions,
  className,
  wide = false,
}: {
  title: ReactNode
  description?: ReactNode
  /** A line of facts (Summary's read dates, D-92) rather than prose: no 72ch measure. */
  wide?: boolean
  actions?: ReactNode
  className?: string
}) {
  // The browser tab names the page (D-47: "Summary | TPS").
  useEffect(() => {
    if (typeof title !== 'string') return
    const before = document.title
    document.title = `${title} | TPS`
    return () => {
      document.title = before
    }
  }, [title])
  return (
    <header className={cn('flex flex-wrap items-start justify-between gap-3', className)}>
      <div className="min-w-0">
        <h1 className="text-[26px] leading-8 font-semibold">{title}</h1>
        {description && <p className={cn('mt-1 text-sm text-text-muted', !wide && 'max-w-[72ch]')}>{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </header>
  )
}

/** Search and filters, directly under the header. */
export function Toolbar({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn('flex flex-wrap items-center gap-2', className)}>{children}</div>
}

export function SearchInput({
  value,
  onChange,
  label,
  placeholder,
  className,
}: {
  value: string
  onChange: (v: string) => void
  label: string
  placeholder?: string
  className?: string
}) {
  return (
    <div className={cn('relative w-64', className)}>
      <SearchIcon className="pointer-events-none absolute top-1/2 left-2 size-4 -translate-y-1/2 text-text-muted" />
      <Input
        type="search"
        aria-label={label}
        placeholder={placeholder ?? label}
        className="h-8 pl-8"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  )
}

/** Nothing yet: what is missing and the next step (see States.tsx for the other kinds). */
export { EmptyNothing as EmptyState } from './States'


/** A titled block within a page. */
export function Section({
  title,
  label,
  description,
  actions,
  children,
  className,
}: {
  title: ReactNode
  /** The accessible name when the title isn't plain text. */
  label?: string
  description?: ReactNode
  actions?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section aria-label={label ?? (typeof title === 'string' ? title : undefined)} className={cn('space-y-3', className)}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          {description && <p className="text-xs text-text-muted">{description}</p>}
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </div>
      {children}
    </section>
  )
}

/** Breadcrumb back to the list a page belongs to. */
export function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="inline-flex items-center gap-0.5 text-xs text-text-muted hover:text-text">
      <ChevronLeftIcon className="size-3.5" />
      {children}
    </Link>
  )
}

/** Facts in a header line, separated by spacing rather than dots or dashes (D-30 copy). */
export function MetaLine({ items }: { items: ReactNode[] }) {
  return (
    <span className="inline-flex flex-wrap gap-x-4 gap-y-1">
      {items.filter(Boolean).map((item, i) => (
        <span key={i}>{item}</span>
      ))}
    </span>
  )
}
