import { ABBREVIATIONS, abbreviation, type AbbreviationId } from './terms'

/** An abbreviation in a label or header, with its full name (D-50). */
export function Abbr({ id }: { id: AbbreviationId }) {
  const t = abbreviation(id)
  return (
    <abbr title={t.full} className="no-underline">
      {t.term}
    </abbr>
  )
}

/** A label that may be an abbreviation ("EOL"): wrapped in `<abbr>` when it is one. */
export function AbbrText({ text }: { text: string }) {
  const t = ABBREVIATIONS.find((a) => a.term === text)
  return t ? <Abbr id={t.id} /> : <>{text}</>
}
