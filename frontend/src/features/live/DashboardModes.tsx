import { Button, SegmentedControl } from '../../components/ui/Button'
import { PageLoading } from '../../components/ui/PageLoading'
import { lazy, Suspense, useState } from 'react'
import { dashboardMode, modeURL } from './model'
import { LiveDashboard } from './LiveDashboard'
import { ProviderHistory } from './ProviderHistory'
import { useWorkspaceActive, useWorkspaceSearch, WorkspaceActivityContext } from '../../services/workspaceActivity'

const AdminHistorical = lazy(() => import('../../pages/admin/AdminDashboard').then(m => ({ default: m.AdminDashboard })))
export function AdminDashboardModes() {
  const active = useWorkspaceActive()
  const currentSearch = useWorkspaceSearch()
  const mode = currentSearch ? dashboardMode(currentSearch) : 'historical'
  const [seenHistory, setSeenHistory] = useState(mode === 'historical')
  const [seenLive, setSeenLive] = useState(mode === 'live')
  // Preserve filters and Leaflet instances. Activity would disconnect MapContainer effects.
  if (mode === 'historical' && !seenHistory) setSeenHistory(true)
  if (mode === 'live' && !seenLive) setSeenLive(true)
  function select(next: 'live' | 'historical') {
    window.history.pushState(null, '', modeURL(window.location.href, next))
    window.dispatchEvent(new PopStateEvent('popstate'))
  }
  return <>
    <div className="shell-width admin-mode-bar">
      <SegmentedControl aria-label="Chế độ dữ liệu">
        <Button variant="segment" aria-pressed={mode === 'historical'} onClick={() => select('historical')}>Phân tích lịch sử</Button>
        <Button variant="segment" aria-pressed={mode === 'live'} onClick={() => select('live')}>Theo dõi trực tiếp</Button>
      </SegmentedControl>
    </div>
    <div hidden={mode !== 'live'}>{seenLive && <WorkspaceActivityContext value={active && mode === 'live'}><LiveDashboard admin active={active && mode === 'live'} /></WorkspaceActivityContext>}</div>
    <div hidden={mode !== 'historical'}>{seenHistory && <Suspense fallback={<PageLoading overlay message="Đang tải dữ liệu lịch sử…" />}>
      <WorkspaceActivityContext value={active && mode === 'historical'}>
        <AdminHistorical />
        <div className="shell-width pb-8"><ProviderHistory /></div>
      </WorkspaceActivityContext>
    </Suspense>}</div>
  </>
}
