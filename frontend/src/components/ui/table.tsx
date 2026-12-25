import * as React from "react"
import { cn } from "cn"

export type TableDensity = "compact" | "comfortable"

/**
 * Plain data table (DESIGN.md §4): sticky header, hover only, no zebra stripes.
 * Rows are 40 px (Compact) or 48 px (Comfortable). `scroll` keeps a horizontal scroll
 * container for the rare wide table; its header then sticks only within it.
 */
function Table({
  className,
  density = "compact",
  scroll = false,
  ...props
}: React.ComponentProps<"table"> & { density?: TableDensity; scroll?: boolean }) {
  return (
    <div
      data-slot="table-container"
      data-density={density}
      className={cn(
        "group/table relative w-full rounded-lg border bg-surface",
        scroll ? "overflow-x-auto" : "overflow-x-clip"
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
