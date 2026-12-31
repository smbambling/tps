import { Link } from 'react-router'

import { helpHref, helpTitle, type HelpSection } from './tooltips'

/**
 * A tooltip's body (D-49): the short text, then a link to the help page section with the
 * rest. The popup stays open while the pointer moves onto it, so the link can be clicked.
 */
export function TipBody({ text, help }: { text: string; help?: HelpSection }) {
  if (!help) return <>{text}</>
  return (
    <span className="flex flex-col items-start gap-1">
      <span>{text}</span>
      <Link to={helpHref(help)} className="font-medium underline underline-offset-2">
        {helpTitle(help)}
      </Link>
    </span>
  )
}
