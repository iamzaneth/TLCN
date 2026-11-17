import { Suspense, useEffect, useState, type ReactNode } from 'react'
import { PageLoading } from './ui/PageLoading'
import { WorkspaceActivityContext, WorkspaceRouteContext } from '../services/workspaceActivity'
import { registerRouteRestore } from '../services/navigation'
import { retainRoute, restoreRouteURL, routeKey } from '../services/retainedRoutes'

/** Hidden screens retain maps, results and filters with a frozen URL. */
export function RetainedRoutes({ route, render }: { route: string; render: (url: string) => ReactNode }) {
  const [entries, setEntries] = useState(() => retainRoute([], route))
  const next = retainRoute(entries, route)
  if (next !== entries) setEntries(next)
  useEffect(() => registerRouteRestore((target, resume) => restoreRouteURL(target, entries, resume)), [entries])
  const current = routeKey(route)
  return next.map(entry => <div key={entry.key} hidden={entry.key !== current} data-route-screen={entry.key}>
    <WorkspaceActivityContext value={entry.key === current}>
      <WorkspaceRouteContext value={entry.url}>
        <Suspense fallback={<PageLoading message="Đang tải dashboard…" />}>{render(entry.url)}</Suspense>
      </WorkspaceRouteContext>
    </WorkspaceActivityContext>
  </div>)
}
