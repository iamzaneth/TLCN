import { PageHeader } from '../../components/ui/Workspace'
import { ExpertPointDetail } from './ExpertPointDetail'
import { PageLoading } from '../../components/ui/PageLoading'
import { lazy, Suspense, useState } from 'react'
import { useWorkspaceActive, useWorkspaceSearch, WorkspaceActivityContext } from '../../services/workspaceActivity'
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
  station: (station: LiveLocation) => '/expert/station?' + new URLSearchParams({ source_key: station.source_key, location_id: station.id, name: station.display_name, live_source: station.source, ...station.province_code ? { live_province: station.province_code } : {}, ...station.province_name ? { province_name: station.province_name } : {} }),
}
export default function ExpertBrowsing({ mode, code }: { mode: 'live' | 'history' | 'station' | 'province'; code?: string }) {
  const active = useWorkspaceActive(), search = useWorkspaceSearch()
  const providerView = new URLSearchParams(search).get('history_view') === 'provider'
  const [seenModel, setSeenModel] = useState(!providerView), [seenProvider, setSeenProvider] = useState(providerView)
  if (!providerView && !seenModel) setSeenModel(true)
  if (providerView && !seenProvider) setSeenProvider(true)
  const changeView = (provider: boolean) => { const url = new URL(location.href); if (provider) url.searchParams.set('history_view', 'provider'); else url.searchParams.delete('history_view'); history.pushState(null, '', url.pathname + url.search); window.dispatchEvent(new PopStateEvent('popstate')) }
  return <ExpertShell active={mode}>
    <div className="ex-browse">
      {(mode === 'live' || mode === 'history') && <PageHeader
        title={mode === 'live' ? 'Theo dõi không khí trực tiếp' : 'Tra cứu dữ liệu lịch sử'}
        description={mode === 'live' ? 'WAQI và API Ninjas · phân biệt trạm quan trắc và điểm đại diện.' : 'Tra cứu theo nguồn, địa điểm, thời gian và biến môi trường.'}
        actions={<a data-route-resume className="text-sm text-accent underline underline-offset-4" href={expertNavigation(mode === 'live' ? 'history' : 'live', search)}>{mode === 'live' ? 'Tra cứu lịch sử →' : '← Về Live / Streaming'}</a>}
      />}
      <Suspense fallback={<PageLoading overlay message={mode === 'live' ? 'Đang tải Live / Streaming…' : 'Đang tải dữ liệu lịch sử…'} />}>
        {mode === 'live' && <HistoryNavigation value={liveNavigation}>
          <LiveDashboard admin={false} active={active} expert />
        </HistoryNavigation>}
        {mode === 'history' && <>
          <div className="ex-source-tabs" role="tablist" aria-label="Nguồn lịch sử" onKeyDown={event => { if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) { event.preventDefault(); const provider = event.key === 'Home' ? false : event.key === 'End' ? true : !providerView; changeView(provider); document.getElementById(provider ? 'provider-history-tab' : 'cams-history-tab')?.focus() } }}><button id="cams-history-tab" type="button" role="tab" tabIndex={providerView ? -1 : 0} aria-selected={!providerView} aria-controls="cams-history-panel" onClick={() => changeView(false)}>CAMS Gold · Mô hình</button><button id="provider-history-tab" type="button" role="tab" tabIndex={providerView ? 0 : -1} aria-selected={providerView} aria-controls="provider-history-panel" onClick={() => changeView(true)}>WAQI / API Ninjas · Provider</button></div>
          <Suspense fallback={<PageLoading message="Đang tải nguồn lịch sử…" />}><section hidden={providerView} id="cams-history-panel" role="tabpanel" aria-labelledby="cams-history-tab"><WorkspaceActivityContext value={active && !providerView}>{seenModel && <HistoricalDashboard expert />}</WorkspaceActivityContext></section><section hidden={!providerView} id="provider-history-panel" role="tabpanel" aria-labelledby="provider-history-tab"><WorkspaceActivityContext value={active && providerView}>{seenProvider && <ProviderHistory expert />}</WorkspaceActivityContext></section></Suspense>
        </>}
        {mode === 'station' && (new URLSearchParams(search).get('live_source') === 'api_ninjas' ? <ExpertPointDetail /> : <StationDetail role="expert" />)}
        {mode === 'province' && code && <ProvinceDetail role="expert" code={code} />}
      </Suspense>
    </div>
  </ExpertShell>
}
