import type { OperationalAssessment } from '@/api/types'

/** Paths flagged for review (e.g. after Duplicate). Editing a field clears its flag. */
export interface ReviewMarks {
  has: (path: string) => boolean
  clear: (path: string) => void
}

export const NO_MARKS: ReviewMarks = { has: () => false, clear: () => {} }

export const EMPTY_ASSESSMENT: OperationalAssessment = {
  business_criticality: 'not_assessed',
  observability_coverage: 'not_assessed',
  documentation_coverage: 'not_assessed',
  staff_proficiency: 'not_assessed',
  single_point_of_failure: 'not_assessed',
  notes: null,
  assessed_at: null,
}

