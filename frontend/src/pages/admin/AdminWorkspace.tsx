import { lazy, Suspense, useState } from 'react'
import { useWorkspaceActive, WorkspaceActivityContext } from '../../services/workspaceActivity'
import { PageLoading } from '../../components/ui/PageLoading'

const Overview = lazy(() => import('../../features/live/DashboardModes').then(m => ({ default: m.DashboardModes })))
const Emissions = lazy(() => import('./AdminEmissions'))
const Operations = lazy(() => import('./AdminOperations'))
const pages = ['/admin', '/admin/emissions', '/admin/operations'] as const

export default function AdminWorkspace({ path }: { path: string }) {
  const active = useWorkspaceActive()
  const [visited, setVisited] = useState(() => new Set([path]))
  if (!visited.has(path)) setVisited(new Set([...visited, path]))
  return pages.filter(page => visited.has(page)).map(page => <div key={page} hidden={page !== path}>
    <WorkspaceActivityContext value={active && page === path}>
      <Suspense fallback={<PageLoading message="Đang tải dashboard…" />}>
        {page === '/admin' ? <Overview admin /> : page === '/admin/emissions' ? <Emissions /> : <Operations />}
      </Suspense>
    </WorkspaceActivityContext>
  </div>)
}
