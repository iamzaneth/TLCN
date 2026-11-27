import { PageLoading } from '../../components/ui/PageLoading'
import { lazy, Suspense, useEffect, useState } from 'react'
import { dashboardMode, modeURL } from './model'
import { LiveDashboard } from './LiveDashboard'
import { ProviderHistory } from './ProviderHistory'
import { useWorkspaceActive, useWorkspaceSearch, WorkspaceActivityContext } from '../../services/workspaceActivity'

const AdminHistorical = lazy(() => import('../../pages/admin/AdminDashboard').then(m => ({ default: m.AdminDashboard })))
function PublicDashboard() {
  const active = useWorkspaceActive()
  useEffect(() => {
    if (!active) return
    const url = new URL(window.location.href)
    // Old public Historical bookmarks now open Live. Keep Live filters, remove
    // only the retired historical scope so it cannot leak into later requests.
    for (const key of ['mode', 'source', 'timeline_id', 'compatibility_id', 'resolution', 'start', 'end', 'method_version', 'series_id', 'release_id']) url.searchParams.delete(key)
    const next = `${url.pathname}${url.search}${url.hash}`
    if (next !== `${window.location.pathname}${window.location.search}${window.location.hash}`) {
      window.history.replaceState(null, '', next)
      window.dispatchEvent(new Event('expert:scope'))
    }
  }, [active])
  return <LiveDashboard admin={false} active />
}

function AdminDashboardModes() {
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
    <div className="mx-auto flex max-w-[1800px] flex-wrap items-center justify-between gap-3 px-8 pt-5 pb-4 max-md:px-4">
      <nav className="live-mode-selector" aria-label="Chế độ dữ liệu"><button aria-pressed={mode === 'live'} onClick={() => select('live')}>Live Monitoring</button><button aria-pressed={mode === 'historical'} onClick={() => select('historical')}>Historical Analysis</button></nav>
      <a className="text-sm text-accent underline" href="/admin/exceedances">Phân tích vượt ngưỡng</a>
    </div>
    <div hidden={mode !== 'live'}>{seenLive && <LiveDashboard admin active={active && mode === 'live'} />}</div>
    <div hidden={mode !== 'historical'}>{seenHistory && <Suspense fallback={<PageLoading overlay message="Đang tải dữ liệu lịch sử…" />}>
      <WorkspaceActivityContext value={active && mode === 'historical'}>
        <div className="mx-auto max-w-[1800px] px-8 max-md:px-4"><ProviderHistory /></div>
        <AdminHistorical />
      </WorkspaceActivityContext>
    </Suspense>}</div>
  </>
}

export function DashboardModes({ admin = false }: { admin?: boolean }) {
  return admin ? <AdminDashboardModes /> : <PublicDashboard />
}
