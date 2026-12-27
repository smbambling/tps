// Links to the record detail pages (D-29).
export const platformHref = (id: string) => `/platforms/${encodeURIComponent(id)}`
export const serviceHref = (id: string) => `/services/${encodeURIComponent(id)}`
export const productHref = (id: string) => `/products/${encodeURIComponent(id)}`
export const itemHref = (type: 'platform' | 'service' | 'software', id: string) =>
  type === 'platform' ? platformHref(id) : type === 'service' ? serviceHref(id) : productHref(id)

// Manage-area editors (D-30: everything opens in the main section).
export const catalogEditHref = (id: string, tab?: 'details' | 'sources' | 'advanced') =>
  `/catalog/${encodeURIComponent(id)}${tab && tab !== 'details' ? `?tab=${tab}` : ''}`
/** D-34: the Sources tab with Find sources already run. */
export const findSourcesHref = (id: string) => `${catalogEditHref(id, 'sources')}&find=1`
export const platformEditHref = (id: string) => `/edit/platform/${encodeURIComponent(id)}`
export const serviceEditHref = (id: string) => `/edit/service/${encodeURIComponent(id)}`

/** Home's view for a team (D-46); empty values clear what Home had stored. */
export function homeHref(team_id: string): string {
  // focus_all is reset too: the count on Overview is of the default suggestions (D-41).
  return `/?${new URLSearchParams({ team_id, focus_all: '', focus_page: '' })}`
}

/** An Overview tab filtered to a status and team (Home's summary line, D-46). */
export function overviewHref(tab: 'platforms' | 'services' | 'software', params: Record<string, string> = {}): string {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v))
  return `/overview/${tab}${q.size ? `?${q}` : ''}`
}
