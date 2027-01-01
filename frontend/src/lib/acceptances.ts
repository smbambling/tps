import type { AcceptanceState, FindingKey, RowAcceptance } from '@/api/types'
import { formatDate, plural } from '@/lib/format'

// Risk acceptance (D-96) wording helpers: the backend's values put into the hovers' sentences;
// nothing here computes a state, date or count.

/** "Renewed 2 times, first accepted 2026-12-01" or "First accepted 2026-12-01" (a header's facts). */
export function renewedPhrase(a: { renewals: number; first_accepted: string }): string {
  return a.renewals > 0
    ? `Renewed ${plural(a.renewals, 'time')}, first accepted ${formatDate(a.first_accepted)}`
    : `First accepted ${formatDate(a.first_accepted)}`
}

/** The same as a sentence, for hovers. */
export const renewedText = (a: { renewals: number; first_accepted: string }) => `${renewedPhrase(a)}.`

/** Where to focus's chip hover: the acceptance's name, reason, who, renewals and the other findings it covers. */
export function rowAcceptanceHover(a: RowAcceptance): string {
  const who = a.updated_by !== a.created_by ? `Accepted by ${a.created_by}, last saved by ${a.updated_by}.` : `Accepted by ${a.created_by}.`
  const parts = [`${a.name}: ${a.reason}`, who, renewedText(a)]
  if (a.covered.length) parts.push(`Covers here: ${a.covered.join('; ')}.`)
  if (a.others.length) parts.push(`Also covers: ${a.others.join('; ')}.`)
  return parts.join(' ')
}

const STATE_WORD: Record<AcceptanceState, string> = { active: 'Active', ended: 'Ended', closed: 'Closed' }
export const ACCEPTANCE_STATES: AcceptanceState[] = ['active', 'ended', 'closed']
export const stateWord = (s: AcceptanceState) => STATE_WORD[s]

/** A covered finding's key as one string (record, type, product, line). */
export const keyId = (k: FindingKey) => `${k.record_kind}:${k.record_id}:${k.finding_type}:${k.product_id}:${k.line}`
