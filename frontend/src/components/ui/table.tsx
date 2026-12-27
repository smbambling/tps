import * as React from "react"
import { cn } from "cn"

export type TableDensity = "compact" | "comfortable"

/** Visual shrink steps before any column hides (DESIGN.md §4, "Fit to width"). */
export const FIT_STEPS = 3

/**
 * Plain data table (DESIGN.md §4): sticky header, hover only, no zebra stripes.
 * Rows are 40 px (Compact) or 48 px (Comfortable).
 *
 * Fit to width: when the rows don't fit, the table shrinks in order and grows back when
 * room returns. Cells read the step from the container's data attributes:
 * 1 `data-fit` hides information-only tags (their text stays in the hover);
 * 2 `data-fit-tight` tightens fixed slot widths;
 * 3 `data-fit-icons` turns secondary badges to icon + hover (the word stays in the label);
 * then each `autoHide` column in turn (reported through `onAutoHide`); and only then a
 * horizontal scrollbar, so a column is never clipped silently. `scroll` forces the
 * scrollbar; its header then sticks only within it.
 */
function Table({
  className,
  density = "compact",
  scroll = false,
  autoHide,
  onAutoHide,
  ...props
}: React.ComponentProps<"table"> & {
  density?: TableDensity
  scroll?: boolean
  /** Optional column keys, first hidden first, when the visual steps aren't enough. */
  autoHide?: string[]
  onAutoHide?: (keys: string[]) => void
}) {
  const ref = React.useRef<HTMLDivElement>(null)
  const needs = React.useRef<number[]>([])
  const pendingCols = React.useRef<number | null>(null)
  const [level, setLevel] = React.useState(0)
  const [overflow, setOverflow] = React.useState(false)
  const candidates = (autoHide ?? []).join("|")
  const max = FIT_STEPS + (autoHide?.length ?? 0)

  const check = React.useCallback(() => {
    const el = ref.current
    const table = el?.querySelector("table")
    if (!el || !table) return
    const avail = el.clientWidth
    const need = table.offsetWidth
    if (avail === 0) return
    // A column step is applied by the parent one render later: until its header cell is
    // gone, the width still includes it, so don't hide the next column yet.
    const cols = table.querySelectorAll("thead th").length
    if (pendingCols.current !== null) {
      if (cols === pendingCols.current) return
      pendingCols.current = null
    }
    setLevel((l) => {
      const at = Math.min(l, max)
      if (need > avail + 1 && at < max) {
        needs.current[at] = need
        if (at >= FIT_STEPS) pendingCols.current = cols
        return at + 1
      }
      // Grow back only once the width the previous step needed is available again.
      if (at > 0 && need <= avail + 1 && avail >= (needs.current[at - 1] ?? Infinity)) return at - 1
      return at
    })
    setOverflow(need > avail + 1)
  }, [max])

  React.useLayoutEffect(check)
  React.useEffect(() => {
    if (typeof ResizeObserver === "undefined" || !ref.current) return
    const ro = new ResizeObserver(check)
    ro.observe(ref.current)
    return () => ro.disconnect()
  }, [check])

  const report = React.useRef(onAutoHide)
  React.useLayoutEffect(() => {
    report.current = onAutoHide
  })
  const hiddenKey = (autoHide ?? []).slice(0, Math.max(0, Math.min(level, max) - FIT_STEPS)).join("|")
  React.useEffect(() => {
    report.current?.(hiddenKey ? hiddenKey.split("|") : [])
  }, [hiddenKey, candidates])

  return (
    <div
      ref={ref}
      data-slot="table-container"
      data-density={density}
      data-fit={level >= 1 ? "" : undefined}
      data-fit-tight={level >= 2 ? "" : undefined}
      data-fit-icons={level >= 3 ? "" : undefined}
      className={cn(
        "group/table relative w-full rounded-lg border bg-surface",
        scroll || (overflow && level >= max) ? "overflow-x-auto" : "overflow-x-clip",
        overflow && level >= max && "scrollbar-visible pb-0.5"
      )}
    >
      <table
        data-slot="table"
        className={cn("w-full caption-bottom border-separate border-spacing-0 text-[13px]", className)}
        {...props}
      />
    </div>
  )
}

function TableHeader({ className, ...props }: React.ComponentProps<"thead">) {
  return <thead data-slot="table-header" className={cn(className)} {...props} />
}

function TableBody({ className, ...props }: React.ComponentProps<"tbody">) {
  return (
    <tbody
      data-slot="table-body"
      className={cn("[&>tr:last-child>td]:border-b-0", className)}
      {...props}
    />
  )
}

function TableFooter({ className, ...props }: React.ComponentProps<"tfoot">) {
  return (
    <tfoot
      data-slot="table-footer"
      className={cn("bg-surface-muted font-medium", className)}
      {...props}
    />
  )
}

function TableRow({ className, ...props }: React.ComponentProps<"tr">) {
  return (
    <tr
      data-slot="table-row"
      className={cn(
        "transition-colors hover:bg-surface-muted data-[state=selected]:bg-primary-subtle",
        className
      )}
      {...props}
    />
  )
}

function TableHead({ className, ...props }: React.ComponentProps<"th">) {
  return (
    <th
      data-slot="table-head"
      className={cn(
        "sticky top-0 z-10 h-[34px] border-b bg-surface-muted px-3 text-left align-middle text-xs font-medium whitespace-nowrap text-text-muted first:rounded-tl-lg last:rounded-tr-lg [&:has([role=checkbox])]:pr-0",
        className
      )}
      {...props}
    />
  )
}

function TableCell({ className, ...props }: React.ComponentProps<"td">) {
  return (
    <td
      data-slot="table-cell"
      className={cn(
        "h-10 border-b px-3 py-1 align-middle whitespace-nowrap group-data-[density=comfortable]/table:h-12 [&:has([role=checkbox])]:pr-0",
        className
      )}
      {...props}
    />
  )
}

function TableCaption({
  className,
  ...props
}: React.ComponentProps<"caption">) {
  return (
    <caption
      data-slot="table-caption"
      className={cn("mt-4 text-sm text-text-muted", className)}
      {...props}
    />
  )
}

export {
  Table,
  TableHeader,
  TableBody,
  TableFooter,
  TableHead,
  TableRow,
  TableCell,
  TableCaption,
}
