import { createContext, useContext, useSyncExternalStore } from 'react'
export const WorkspaceActivityContext = createContext(true)
export function useWorkspaceActive() { return useContext(WorkspaceActivityContext) }
export const WorkspaceRouteContext = createContext<string | null>(null)
export const subscribeWorkspaceRoute = (listener: () => void) => {
  window.addEventListener('popstate', listener); window.addEventListener('expert:scope', listener)
  return () => { window.removeEventListener('popstate', listener); window.removeEventListener('expert:scope', listener) }
}
const idle = () => () => {}
export function useWorkspaceRoute() {
  const retained = useContext(WorkspaceRouteContext)
  return useSyncExternalStore(retained === null ? subscribeWorkspaceRoute : idle,
    () => retained ?? window.location.pathname + window.location.search, () => retained ?? '/')
}
export function useWorkspaceSearch() { const route = useWorkspaceRoute(); return route.includes('?') ? route.slice(route.indexOf('?')) : '' }
