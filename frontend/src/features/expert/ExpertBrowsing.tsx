import { PageLoading } from '../../components/ui/PageLoading'
import { lazy, Suspense, useSyncExternalStore } from 'react'
import { ExpertShell } from './ExpertShell'
import { expertNavigation } from './navigation'
import { HistoryNavigation } from '../live/historyNavigation'
import type { LiveLocation } from '../live/types'

const LiveDashboard = lazy(() => import('../live/LiveDashboard').then(m => ({ default: m.LiveDashboard })))
const HistoricalDashboard = lazy(() => import('../../pages/user/UserDashboard'))
const ProviderHistory = lazy(() => import('../live/ProviderHistory').then(m => ({ default: m.ProviderHistory })))
const StationDetail = lazy(() => import('../../pages/StationDetail'))
const ProvinceDetail = lazy(() => import('../../pages/ProvinceDetail'))

const liveNavigation = {
  preferStation: true,
  province: (code: string) => {
    const p = new URLSearchParams()
    for (const key of ['live_source', 'live_freshness']) { const v = new URLSearchParams(location.search).get(key); if (v) p.set(key, v) }
    p.set('live_province', code); p.set('provinceCode', code); p.set('source', 'cams')
    return '/expert/history?' + p
  },
  station: (station: LiveLocation) => '/expert/station?' + new URLSearchParams({ source_key: station.source_key, name: station.display_name, live_source: station.source, ...station.province_code ? { live_province: station.province_code } : {} }),
}
const subscribe = (listener: () => void) => { window.addEventListener('expert:scope', listener); window.addEventListener('popstate', listener); return () => { window.removeEventListener('expert:scope', listener); window.removeEventListener('popstate', listener) } }
export default function ExpertBrowsing({ mode, code }: { mode: 'live' | 'history' | 'station' | 'province'; code?: string }) {
  const search = useSyncExternalStore(subscribe, () => location.search, () => '')
  return <ExpertShell active={mode}>
    <div className="ex-browse">
      <header className="ex-title">
        <div>
          <p className="ex-eyebrow">EXPERT / {mode === 'live' ? 'LIVE MONITORING' : 'HISTORICAL DATA'}</p>
          <h1>{mode === 'live' ? 'Theo dõi không khí trực tiếp' : mode === 'station' ? 'Lịch sử trạm quan trắc' : mode === 'province' ? 'Chi tiết lịch sử tỉnh' : 'Tra cứu dữ liệu lịch sử'}</h1>
          <p>{mode === 'live' ? 'WAQI và API Ninjas · cập nhật tự động, phân biệt trạm và điểm đại diện.' : 'Chọn nguồn, địa điểm và thời gian; giữ rõ dữ liệu provider và mô hình.'}</p>
        </div>
        <a className="rounded-lg border border-border-strong bg-surface px-4 py-2 text-sm text-accent" href={expertNavigation(mode === 'live' ? 'history' : 'live', search)}>{mode === 'live' ? 'Tra cứu lịch sử →' : '← Về Live / Streaming'}</a>
      </header>
      <Suspense fallback={<PageLoading overlay message={mode === 'live' ? 'Đang tải Live / Streaming…' : 'Đang tải dữ liệu lịch sử…'} />}>
        {mode === 'live' && <HistoryNavigation value={liveNavigation}>
          <LiveDashboard admin={false} active showAccount={false} />
        </HistoryNavigation>}
        {mode === 'history' && <>
          <section className="mb-4">
            <ProviderHistory expert />
          </section>
          <HistoricalDashboard expert />
        </>}
        {mode === 'station' && <StationDetail role="expert" />}
        {mode === 'province' && code && <ProvinceDetail role="expert" code={code} />}
      </Suspense>
    </div>
  </ExpertShell>
}
