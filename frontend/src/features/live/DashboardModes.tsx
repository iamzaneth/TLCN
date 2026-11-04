import { lazy, Suspense, useState, useSyncExternalStore } from 'react'
import { dashboardMode, modeURL } from './model'
import { LiveDashboard } from './LiveDashboard'
import { ProviderHistory } from './ProviderHistory'
const UserHistorical = lazy(() => import('../../pages/user/UserDashboard'))
const AdminHistorical = lazy(() => import('../../pages/admin/AdminDashboard').then(m => ({ default: m.AdminDashboard })))
const subscribe = (listener: () => void) => { window.addEventListener('popstate', listener); return () => window.removeEventListener('popstate', listener) }
const search = () => window.location.search

export function DashboardModes({ admin = false }: { admin?: boolean }) {
  const mode = dashboardMode(useSyncExternalStore(subscribe, search, () => ''))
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
      <a className="text-sm text-accent underline" href={admin ? "/admin/exceedances" : "/user/exceedances"}>Vượt ngưỡng quy chuẩn</a>
    </div>
    <div hidden={mode !== 'live'}>{seenLive && <LiveDashboard admin={admin} active={mode === 'live'} />}</div>
    <div hidden={mode !== 'historical'}>{seenHistory && <Suspense fallback={<p role="status" className="p-8 text-muted">Đang tải Historical Analysis…</p>}>
      <div className="mx-auto max-w-[1800px] px-8 max-md:px-4"><ProviderHistory /></div>
      {admin ? <AdminHistorical /> : <UserHistorical />}
    </Suspense>}</div>
  </>
}
