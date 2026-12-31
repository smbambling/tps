import { useId } from 'react'

import { cn } from '@/lib/utils'

/** The TPS mark (DESIGN.md §2): a report page with three rows in the portfolio's tones
 *  (primary, success, warning) beside a radar target, its sweep line out to the top right
 *  and an error-tone blip on the outer ring (the "Where to focus"). Line art on the 32
 *  grid; the page is cut round the target and the rings round the blip. Flat, token colours
 *  only; `public/favicon.svg` is the same drawing on a white tile. */
export function AppMark({ className }: { className?: string }) {
  const blip = `tps-blip-${useId().replace(/:/g, '')}`
  return (
    <svg
      // Cropped to the drawing (x 2.5–31.5, y 2–31) so it fills the box.
      viewBox="2.5 2 29 29"
      aria-hidden
      fill="none"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn('size-12 shrink-0', className)}
    >
      <defs>
        {/* Mask luminance, not a colour: white keeps, black cuts. */}
        <mask id={blip} maskUnits="userSpaceOnUse" x="0" y="0" width="32" height="32">
          <rect width="32" height="32" fill="white" />
          <circle cx="27.95" cy="27.95" r="3.6" fill="black" />
        </mask>
      </defs>
      <path d="M20 12.5V5a2 2 0 0 0-2-2h-8L4 9v16a2 2 0 0 0 2 2h7" className="stroke-text" />
      <path d="M10 3v4a2 2 0 0 1-2 2H4" className="stroke-text" />
      <path d="M8 12h8.5" className="stroke-primary" />
      <path d="M8 15.5h6.5" className="stroke-success" />
      <path d="M8 19h4" className="stroke-warning" />
      <g strokeWidth={1.75} mask={`url(#${blip})`} className="stroke-text">
        <circle cx="23" cy="23" r="7" />
        <circle cx="23" cy="23" r="3.5" />
      </g>
      <path d="M23 23l6-6" strokeWidth={1.75} className="stroke-text" />
      <circle cx="23" cy="23" r="1.5" stroke="none" className="fill-text" />
      <circle cx="27.95" cy="27.95" r="2.1" stroke="none" className="fill-error" />
    </svg>
  )
}
