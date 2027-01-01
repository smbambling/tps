// Links to the record detail pages (D-29).
export const platformHref = (id: string) => `/platforms/${encodeURIComponent(id)}`
export const serviceHref = (id: string) => `/services/${encodeURIComponent(id)}`
export const productHref = (id: string) => `/products/${encodeURIComponent(id)}`
export const itemHref = (type: 'platform' | 'service' | 'software', id: string) =>
  type === 'platform' ? platformHref(id) : type === 'service' ? serviceHref(id) : productHref(id)

// Manage-area editors (D-30: everything opens in the main section).
export const catalogEditHref = (id: string, tab?: 'details' | 'sources' | 'builds' | 'versions' | 'advanced') =>
  `/catalog/${encodeURIComponent(id)}${tab && tab !== 'details' ? `?tab=${tab}` : ''}`
/** D-34: the Sources tab with Find sources already run. */
export const findSourcesHref = (id: string) => `${catalogEditHref(id, 'sources')}&find=1`
export const platformEditHref = (id: string) => `/edit/platform/${encodeURIComponent(id)}`
export const serviceEditHref = (id: string) => `/edit/service/${encodeURIComponent(id)}`

/** A record's editor at one tab (D-48: Missing data's fixes). */
export const recordEditHref = (kind: 'platform' | 'service', id: string, tab?: 'assessment' | 'software') =>
  `${kind === 'service' ? serviceEditHref(id) : platformEditHref(id)}${tab ? `?tab=${tab}` : ''}`
export const MISSING_DATA = '/missing-data'

export const PRIORITIES = '/priorities'

/**
 * Priorities for a team (D-53), at Where to focus; empty values clear what Priorities had
 * stored. Show all, Kind, the search, the rule chip and Exploited in range are reset too: the counts that link
 * here are of every record with a rule across platforms and services (D-41, D-54, D-58, D-61).
 */
export function prioritiesHref(team_id: string, hash = '#where-to-focus'): string {
  return `${PRIORITIES}?${new URLSearchParams({ team_id, focus_page: '', focus_expanded: '', focus_kind: '', focus_q: '', focus_rule: '', focus_exploited: '' })}${hash}`
}

export type ListPage = 'platforms' | 'services' | 'software'

/**
 * A list page (D-47) filtered to a status (none: all), team and, on Platforms and Services, a
 * business criticality or software (D-53), from Summary and Priorities; Upgrades due on each (D-53,
 * D-54: per version on Software, per record on Platforms and Services). The search and page are cleared so the list holds
 * what Summary counted; the team is the list pages' shared one.
 */
export function listHref(
  page: ListPage,
  params: {
    status?: string
    team_id?: string
    criticality?: string
    software?: string
    version?: string
    /** Upgrades due (D-53, D-54), from Priorities. */
    upgrades?: boolean
    /** Platforms only: a category (D-65); links clear it when not given. */
    category?: string
    /** D-80: same release line or newer release line; links clear it when not given. */
    updates?: string
    /** Services only: Yes, No or Not assessed; links clear it when not given. */
    customer_facing?: string
  } = {},
): string {
  // Empty values clear what the page had stored (usePreservedViewState).
  const q = new URLSearchParams({ status: params.status ?? '', team_id: params.team_id ?? '', q: '', page: '' })
  if (page !== 'software') {
    q.set('criticality', params.criticality ?? '')
    q.set('software', params.software ?? '')
    q.set('version', params.version ?? '')
  }
  if (page === 'platforms') q.set('category', params.category ?? '')
  q.set('upgrades', params.upgrades ? '1' : '')
  q.set('updates', params.updates ?? '')
  if (page === 'software') q.set('kind', '')
  if (page === 'services') q.set('customer_facing', params.customer_facing ?? '')
  return `/${page}?${q}`
}

/**
 * Priorities for a team at the Support roadmap (D-53), from Roadmap at a glance: a quarter
 * tile opens it with that column picked (D-62), the panel's link with every column.
 */
export const roadmapHref = (team_id: string, quarter = '') =>
  `${PRIORITIES}?${new URLSearchParams({ team_id, roadmap_quarters: quarter })}#support-roadmap`

/** Completed work for a team (D-53), from Summary's Unplanned work: its search and work type cleared. */
/** D-91 §5: the Vulnerabilities page narrowed to one record (`service:irrd`, `hosts:irrd`),
 *  every other filter off (Show outside range stays off); `#not-checked` for Not checked. */
export const vulnerabilitiesHref = (where: string, hash = '') =>
  `/vulnerabilities?${new URLSearchParams({ where, q: '', exploited: '', critical: '', outside: '', open: '' })}${hash}`
export const workHref = (team_id: string) => `/work?${new URLSearchParams({ team_id, q: '', work_type: 'all' })}`

// --- D-96: risk acceptances (Manage) ---
export const ACCEPTANCES = '/acceptances'
export const acceptanceHref = (id: string, tab?: 'findings' | 'history') =>
  `${ACCEPTANCES}/${encodeURIComponent(id)}${tab ? `?tab=${tab}` : ''}`
/**
 * The create steps, started on records (`platform:x`; a folded row's members and a list's
 * selection repeat it). `product`: only that product's findings start ticked (a list filtered
 * to one Software).
 */
export const newAcceptanceHref = (records: { kind: 'platform' | 'service'; id: string }[], product?: string) => {
  const q = new URLSearchParams()
  for (const r of records) q.append('record', `${r.kind}:${r.id}`)
  if (product) q.set('product', product)
  return `${ACCEPTANCES}/new?${q}`
}
/** Priorities at the Accepted risk panel for a team. */
export const acceptedRiskHref = (team_id: string) => `${PRIORITIES}?${new URLSearchParams({ team_id })}#accepted-risk`
