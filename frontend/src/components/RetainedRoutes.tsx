import { memo, Suspense, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { PageLoading } from './ui/PageLoading'
import { WorkspaceActivityContext, WorkspaceRouteContext } from '../services/workspaceActivity'
import { registerRouteRestore } from '../services/navigation'
import { mountedRoutes, retainRoute, restoreRouteURL, routeKey } from '../services/retainedRoutes'

/** Hidden screens retain maps, results and filters with a frozen URL. */
export function RetainedRoutes({ route, render }: { route: string; render: (url: string) => ReactNode }) {
  const [entries, setEntries] = useState(() => retainRoute([], route))
  const next = retainRoute(entries, route)
  if (next !== entries) setEntries(next)
  useEffect(() => registerRouteRestore((target, resume) => restoreRouteURL(target, entries, resume)), [entries])
  const current = routeKey(route)
  const positions = useRef(new Map<string, number>())
  const path = route.split('?')[0]
  useLayoutEffect(() => {
    const key = `${path}:${current}`
    const remember = () => {
      positions.current.delete(key)
      positions.current.set(key, window.scrollY)
      if (positions.current.size > 32) positions.current.delete(positions.current.keys().next().value!)
    }
    window.addEventListener('workspace:leaving', remember)
    const top = positions.current.get(key)
    const frame = top && !location.hash ? requestAnimationFrame(() => window.scrollTo({ top, behavior: 'instant' })) : undefined
    return () => {
      if (frame !== undefined) cancelAnimationFrame(frame)
      window.removeEventListener('workspace:leaving', remember)
    }
  }, [current, path])
  return mountedRoutes(next, current).map(entry => <RouteScreen key={entry.key} id={entry.key} url={entry.url} active={entry.key === current} render={render} />)
}

const RouteScreen = memo(function RouteScreen({ id, url, active, render }: { id: string; url: string; active: boolean; render: (url: string) => ReactNode }) {
  return <div hidden={!active} data-route-screen={id}>
    <WorkspaceActivityContext value={active}>
      <WorkspaceRouteContext value={url}>
        <Suspense fallback={<PageLoading message="Đang tải dashboard…" />}>{render(url)}</Suspense>
      </WorkspaceRouteContext>
    </WorkspaceActivityContext>
  </div>
})
