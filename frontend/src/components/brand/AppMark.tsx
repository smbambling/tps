import { cn } from '@/lib/utils'

// The matrix's bands, row by row from the top: likelihood up, consequence across, so Low runs
// along the bottom and left and Extreme sits at the top right (the mark's own colours).
const L = 'fill-mark-low'
const M = 'fill-mark-moderate'
const H = 'fill-mark-high'
const E = 'fill-mark-extreme'
const BANDS = [
  [M, H, E, E],
  [L, M, H, E],
  [L, M, M, H],
  [L, L, L, M],
]
const CELL = 3.3
const STEP = CELL + 0.6

/** The TPS mark (DESIGN.md §3): a report page with a folded corner holding a 4×4 risk matrix
 *  below the fold, its cells in the mark's four bands (green, yellow, orange, red) from the
 *  bottom left to the top right. Outline in `text`; flat colours only. `public/favicon.svg` is
 *  the same drawing. */
export function AppMark({ className }: { className?: string }) {
  return (
    <svg
      // A square box round the page (x 4.4–27.6, y 1.4–30.6).
      viewBox="1 1 30 30"
      aria-hidden
      fill="none"
      className={cn('size-12 shrink-0', className)}
    >
      <g strokeWidth={2.25} strokeLinecap="round" strokeLinejoin="round" className="stroke-text">
        <path d="M7.5 2.5H20L26.5 9V27.5A2 2 0 0 1 24.5 29.5H7.5A2 2 0 0 1 5.5 27.5V4.5A2 2 0 0 1 7.5 2.5Z" />
        <path d="M20 2.5V7A2 2 0 0 0 22 9H26.5" />
      </g>
      {BANDS.map((row, r) =>
        row.map((band, c) => (
          <rect
            key={`${r}-${c}`}
            x={8.5 + c * STEP}
            y={11.5 + r * STEP}
            width={CELL}
            height={CELL}
            rx={0.6}
            className={band}
          />
        )),
      )}
    </svg>
  )
}
