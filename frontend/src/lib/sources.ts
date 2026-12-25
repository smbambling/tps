/** Splits a stored `provider[:key]` reference for editing; the backend validates it. */
export function splitSource(ref: string | null): [string, string] {
  if (!ref) return ['', '']
  const i = ref.indexOf(':')
  return i < 0 ? [ref, ''] : [ref.slice(0, i), ref.slice(i + 1)]
}
