export interface RetainedRoute { key: string; url: string }

export function routeKey(route: string) {
  const url = new URL(route, 'http://local'), path = url.pathname.replace(/\/+$/, '') || '/'
  if (path === '/expert/exceedances/qcvn') return '/expert/standards'
  if (/^\/expert(?:\/|$)/.test(path) && !/^\/expert\/(live|history|station|province|exceedances|standards)(?:\/|$)/.test(path)) return 'expert-analysis'
  if (/\/station$/.test(path)) return `${path}:${url.searchParams.get('location_id') || url.searchParams.get('source_key') || url.searchParams.get('name') || ''}`
  return path
}

/** Query changes update a screen in place; recently used screens stay mounted. */
export function retainRoute(entries: RetainedRoute[], url: string, limit = 12): RetainedRoute[] {
  const key = routeKey(url), last = entries.at(-1)
  if (last?.key === key && last.url === url) return entries
  return [...entries.filter(entry => entry.key !== key), { key, url }].slice(-limit)
}

export function restoreRouteURL(target: URL, entries: RetainedRoute[], resume = false) {
  if (target.hash || (target.search && !resume)) return target
  const entry = entries.find(entry => entry.key === routeKey(target.pathname + target.search))
  if (!entry) return target
  const restored = new URL(target)
  restored.search = new URL(entry.url, target.origin).search
  return restored
}
