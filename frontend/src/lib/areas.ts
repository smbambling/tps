// The two areas of the app (D-30): Report (read) and Manage (edit). Read-only roles
// (later) simply don't see Manage.
export type Area = 'report' | 'manage'

const MANAGE = [/^\/acceptances/, /^\/inventory/, /^\/catalog/, /^\/jira/, /^\/missing-data/, /^\/edit\//, /^\/settings/, /^\/teams/]

export function areaOf(pathname: string): Area {
  return MANAGE.some((re) => re.test(pathname)) ? 'manage' : 'report'
}

export const AREA_HOME: Record<Area, string> = { report: '/', manage: '/inventory' }

const lastKey = (a: Area) => `tps:area:${a}`

export function rememberPage(pathname: string, search: string) {
  // D-49: the help page belongs to neither area, so switching areas never returns to it.
  if (pathname === '/help') return
  sessionStorage.setItem(lastKey(areaOf(pathname)), pathname + search)
}

/** The area's last visited page, so switching areas returns to it. */
export function lastPage(a: Area): string {
  return sessionStorage.getItem(lastKey(a)) ?? AREA_HOME[a]
}
