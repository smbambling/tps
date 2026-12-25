import { ApiError } from '@/api/client'

export const isStatus = (error: unknown, status: number) => error instanceof ApiError && error.status === status

/** Which result page an error calls for (DESIGN.md §7), or null for other failures. */
export function resultKind(error: unknown): 'not-found' | 'unavailable' | null {
  if (isStatus(error, 404)) return 'not-found'
  if (isStatus(error, 502)) return 'unavailable'
  return null
}
