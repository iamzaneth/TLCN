export interface RetainedRoute { key: string; url: string }

export function routeKey(route: string) {
  const url = new URL(route, 'http://local'), path = url.pathname.replace(/\/+$/, '') || '/'
  if (path === '/expert/exceedances/qcvn') return '/expert/standards'
  if (/^\/expert(?:\/|$)/.test(path) && !/^\/expert\/(live|history|station|province|exceedances|standards)(?:\/|$)/.test(path)) return 'expert-analysis'
  if (/\/station$/.test(path)) return `${path}:${url.searchParams.get('location_id') || url.searchParams.get('source_key') || url.searchParams.get('name') || ''}`
  return path
}

/** Keep only URLs here. mountedRoutes separately bounds the React trees. */
export function retainRoute(entries: RetainedRoute[], url: string, limit = 32): RetainedRoute[] {
  const key = routeKey(url), last = entries.at(-1)
  if (last?.key === key && last.url === url) return entries
  return [...entries.filter(entry => entry.key !== key), { key, url }].slice(-limit)
}

const workspaces = new Set(['/', '/admin', '/expert/live', '/expert/history', 'expert-analysis'])

export function mountedRoutes(entries: RetainedRoute[], current: string) {
  const recentDetail = entries.findLast(entry => !workspaces.has(entry.key))
  return entries.filter(entry => entry.key === current || workspaces.has(entry.key) || entry === recentDetail)
}

export function restoreRouteURL(target: URL, entries: RetainedRoute[], resume = false) {
  if (target.hash || (target.search && !resume)) return target
  const entry = entries.find(entry => entry.key === routeKey(target.pathname + target.search))
  if (!entry) return target
  const restored = new URL(target)
  restored.search = new URL(entry.url, target.origin).search
  return restored
}
