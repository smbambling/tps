import { useId } from 'react'

import { cn } from '@/lib/utils'

/** The TPS mark (DESIGN.md §3): a report page with a folded corner, a radar at the top (two
 *  rings, a sweep line to the top right with a faint primary trail, an error-tone blip set
 *  into the outer ring: the finding) and two report rows under it in primary and success.
 *  Line art on the 32 grid, outlines in `text`; the ring is cut round the blip. Flat, token
 *  colours only; `public/favicon.svg` is the same drawing. */
export function AppMark({ className }: { className?: string }) {
  const blip = `tps-blip-${useId().replace(/:/g, '')}`
  return (
    <svg
      // A square box round the page (x 4.4–27.6, y 1.4–30.6).
      viewBox="1 1 30 30"
      aria-hidden
      fill="none"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn('size-12 shrink-0', className)}
    >
      <defs>
        {/* Mask luminance, not a colour: white keeps, black cuts. */}
        <mask id={blip} maskUnits="userSpaceOnUse" x="0" y="0" width="32" height="32">
          <rect width="32" height="32" fill="white" />
          <circle cx="16.96" cy="8.08" r="1.95" fill="black" />
        </mask>
      </defs>
      <g strokeWidth={2.25} className="stroke-text">
        <path d="M7.5 2.5H20L26.5 9V27.5A2 2 0 0 1 24.5 29.5H7.5A2 2 0 0 1 5.5 27.5V4.5A2 2 0 0 1 7.5 2.5Z" />
        <path d="M20 2.5V7A2 2 0 0 0 22 9H26.5" />
      </g>
      <path d="M16 13.5L16 8A5.5 5.5 0 0 1 19.89 9.61Z" stroke="none" opacity={0.2} className="fill-primary" />
      <g mask={`url(#${blip})`} className="stroke-text">
        <circle cx="16" cy="13.5" r="5.5" strokeWidth={2} />
        <circle cx="16" cy="13.5" r="2.5" strokeWidth={1.6} />
      </g>
      <path d="M16 13.5L19.89 9.61" strokeWidth={1.9} className="stroke-text" />
      <circle cx="16" cy="13.5" r="1" stroke="none" className="fill-text" />
      <circle cx="16.96" cy="8.08" r="1.05" stroke="none" className="fill-error" />
      <path d="M10 23H22" strokeWidth={2} className="stroke-primary" />
      <path d="M10 26H16.5" strokeWidth={2} className="stroke-success" />
    </svg>
  )
}
