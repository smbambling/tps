import { BoxIcon, FileCodeIcon, InfoIcon, PlusIcon, ServerIcon, ShipWheelIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { CellTip } from '@/components/page/CellTip'
import type { Tip } from '@/components/report/tooltips'
import { Button } from '@/components/ui/button'

/**
 * D-77: one section of a service's software set, built alike for Containers, Helm charts and
 * Installed directly: a heading with its count, a one-sentence hint (the rest in its tooltip
 * and on /help), the section's Add on the right, then its table or a one-line empty state.
 */
export function SetSection({
  label,
  title,
  count,
  hint,
  tip,
  actions,
  children,
}: {
  /** The region's accessible name, when it differs from the title. */
  label?: string
  title: string
  count: number
  hint: string
  tip?: Tip
  actions: ReactNode
  children: ReactNode
}) {
  return (
    <section aria-label={label ?? title} className="space-y-3 p-4">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 space-y-0.5">
          <h4 className="text-sm font-semibold">
            {title} <span className="font-mono font-normal text-text-muted tabular-nums">{count}</span>
          </h4>
          <p className="flex items-center gap-1 text-xs text-text-muted">
            {hint}
            {tip && (
              <CellTip inline text={tip.text} help={tip.help}>
                <InfoIcon aria-hidden className="size-3" />
              </CellTip>
            )}
          </p>
        </div>
        {/* ml-auto (M69): wrapped under the hint, the actions stay on the right like every other section. */}
        <div className="ml-auto flex shrink-0 flex-wrap items-center gap-2">{actions}</div>
      </div>
      {children}
    </section>
  )
}

/** D-77: an empty set's first step: what it runs, one row per kind, then a compose file. */
export function SetChooser({
  onContainer,
  onChart,
  onSoftware,
  onCompose,
}: {
  onContainer: () => void
  onChart: () => void
  onSoftware: () => void
  onCompose: () => void
}) {
  const rows = [
    {
      icon: <BoxIcon />,
      name: 'Container',
      line: 'A build of a catalog image, such as nginx:1.30.9. What is inside it comes with it.',
      add: 'Add container',
      onAdd: onContainer,
    },
    {
      icon: <ShipWheelIcon />,
      name: 'Helm chart',
      line: 'A release of a catalog chart. Its images come from the chart version you pick.',
      add: 'Add chart',
      onAdd: onChart,
    },
    {
      icon: <ServerIcon />,
      name: 'Installed directly',
      line: 'Software installed on the host or VM itself, not inside a container or chart.',
      add: 'Add software',
      onAdd: onSoftware,
    },
  ]
  return (
    <section aria-label="What does this service run?" className="space-y-4 p-4">
      <div className="space-y-1">
        <h4 className="text-sm font-semibold">What does this service run?</h4>
        <p className="text-xs text-text-muted">Add the first item. You can add more of any kind afterwards.</p>
      </div>
      <ul className="divide-y rounded-lg border">
        {rows.map((r) => (
          <li key={r.name} className="flex items-center gap-4 p-4">
            <span
              aria-hidden
              className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary-subtle text-primary [&_svg]:size-5"
            >
              {r.icon}
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold">{r.name}</p>
              <p className="text-xs text-text-muted">{r.line}</p>
            </div>
            <Button size="sm" variant="outline" onClick={r.onAdd}>
              <PlusIcon /> {r.add}
            </Button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-xs text-text-muted">Or read it from a file:</span>
        <Button size="sm" variant="outline" onClick={onCompose}>
          <FileCodeIcon /> Read a compose file…
        </Button>
      </div>
    </section>
  )
}
