import { Link } from 'react-router'

import { helpHref, helpTitle, type HelpSection } from './tooltips'

/**
 * A tooltip's body (D-49): the short text, then a link to the help page section with the
 * rest. The popup stays open while the pointer moves onto it, so the link can be clicked.
 */
export function TipBody({ text, help, note }: { text: string; help?: HelpSection; /** D-92: a fact for this view, such as a read date, on its own line. */ note?: string }) {
  if (!help && !note) return <>{text}</>
  return (
    <span className="flex flex-col items-start gap-1">
      <span>{text}</span>
      {note && <span>{note}</span>}
      {help && (
        <Link to={helpHref(help)} className="font-medium underline underline-offset-2">
          {helpTitle(help)}
        </Link>
      )}
    </span>
  )
}
