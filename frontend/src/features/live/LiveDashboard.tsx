import { useChatContext } from '../../services/chatContext'
import { AccountBar } from '../../auth/AccountBar'
import { InitialPageLoading } from '../../components/ui/PageLoading'
import { locationLabel, proxyCityLabel } from './locationLabels'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { loadVietnamProvinceMapData } from '../geography/provinceMapData'
import { AdminNavigation } from '../../pages/admin/AdminNavigation'
import { RelativeTime, SourceAge } from './SourceAge'
import { LiveCoverage, ProviderAges } from './LiveCoverage'
import { LiveWorkspace } from './LiveWorkspace'
import { useLiveData } from './useLiveData'
import { liveStore } from './transport'
import { verificationLabels } from './errors'
import { useWorkspaceActive, useWorkspaceRoute } from '../../services/workspaceActivity'
import { displayValue, filteredLocations, hasGeographicIssue, spatialStatusLabel, freshnessLabels, localTime, sourceLabels } from './model'

const connectionLabels = { connecting: 'Đang kết nối', connected: 'Đã kết nối', reconnecting: 'Đang kết nối lại', polling: 'Cập nhật tự động', paused: 'Tạm dừng khi ẩn trang' }
function initialFilters(search: string) { const p = new URLSearchParams(search); return { source: p.get('live_source') ?? '', province: p.get('live_province') ?? '', freshness: p.get('live_freshness') ?? '' } }

export function LiveDashboard({ admin, active, showAccount = true, expert = false }: { admin: boolean; active: boolean; showAccount?: boolean; expert?: boolean }) {
  const workspaceActive = useWorkspaceActive()
  const isActive = active && workspaceActive
  const state = useLiveData(isActive)
  const route = useWorkspaceRoute(), currentSearch = new URL(route, location.origin).search
  const filters = useMemo(() => initialFilters(currentSearch), [currentSearch])
  useChatContext({ ...filters, mode: 'live' }, isActive)
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const [sort, setSort] = useState('name')
  const [provinces, setProvinces] = useState<{ code: string; name: string }[]>([])
  useEffect(() => {
    let current = true
    loadVietnamProvinceMapData().then(data => {
      if (current) setProvinces(data.features.filter(f => f.properties.regionKind !== 'archipelago').map(f => ({ code: f.properties.code, name: f.properties.name })).sort((a,b) => a.name.localeCompare(b.name, 'vi')))
    }).catch(() => {})
    return () => { current = false }
  }, [])
  const change = useCallback((key: keyof typeof filters, value: string) => {
    const url = new URL(window.location.href)
    const name = `live_${key}`
    if (value) url.searchParams.set(name, value); else url.searchParams.delete(name)
    window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`); window.dispatchEvent(new Event('expert:scope'))
  }, [])
  const resetFilters = () => { setSearch(''); const url = new URL(window.location.href); ['source', 'province', 'freshness'].forEach(key => url.searchParams.delete(`live_${key}`)); window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`); window.dispatchEvent(new Event('expert:scope')) }
  const hasFilters = Boolean(search || filters.source || filters.province || filters.freshness)
  const selectProvince = useCallback((code: string) => { change('province', code); setSelected(null) }, [change])
  const clearProvince = useCallback(() => { change('province', ''); setSelected(null) }, [change])
  const visible = useMemo(() => filteredLocations(state.locations, filters.source, filters.province, filters.freshness, search).sort((a,b) => sort === 'aqi' ? a.source.localeCompare(b.source) || (b.overall_aqi ?? -1) - (a.overall_aqi ?? -1) : locationLabel(a).localeCompare(locationLabel(b), 'vi')), [state.locations, filters, search, sort])
  const selectedLocation = visible.find(l => l.id === selected) ?? null
  const selectedProvince = provinces.find(item => item.code === filters.province) ?? null
  const provinceCodes = useMemo(() => new Set(provinces.map(p => p.code)), [provinces])
  const close = () => { setSelected(null); setTimeout(() => document.querySelector<HTMLElement>('.live-explorer [role="tabpanel"]:not([hidden]) .live-location-row')?.focus(), 0) }
  return <main className="live-dashboard mx-auto max-w-[1800px] px-8 pb-6 max-md:px-4">
    <InitialPageLoading loading={state.loading && !state.cache} />
    <header className="mb-3 flex flex-wrap items-center justify-between gap-3">
      {!expert && <h1 className="text-xl font-semibold text-heading">{admin ? 'Giám sát vận hành' : 'Không khí quanh bạn'}</h1>}
      <div className="flex items-center gap-3"><p className="live-connection text-xs text-muted" role="status" data-status={state.connection}>{connectionLabels[state.connection]}</p>{showAccount && <AccountBar />}</div>
    </header>
    {admin && <AdminNavigation active={new URL(route, location.origin).pathname.replace(/\/+$/, '') === '/admin/operations' ? 'operations' : 'air'} />}
    {state.error && <div role="alert" className="mb-3 flex items-center justify-between gap-3 rounded-lg border border-danger/25 bg-danger-soft p-3 text-sm text-danger"><span>{state.error}</span><button onClick={() => liveStore.refresh()} className="min-h-9 shrink-0 rounded border px-3">Thử lại</button></div>}
    {Object.values(state.cache ?? {}).some(c => c.state === 'degraded') && <p role="status" className="mb-2 rounded-lg border border-highlight-border bg-highlight-soft p-2 text-xs text-highlight">Kết nối nguồn đang gián đoạn. Đang hiển thị dữ liệu gần nhất.</p>}
    {state.providers?.filter(p => p.status === 'unavailable' && !['loading','cold'].includes(state.cache?.[p.source]?.state ?? '')).map(p => <p role="status" key={p.source} className="mb-2 text-xs text-highlight">{p.source === 'waqi' ? 'WAQI' : 'API Ninjas'} chưa khả dụng.</p>)}
    <section data-filtered={hasFilters} className="live-toolbar" aria-label="Bộ lọc Live">
      <label>Nguồn<select aria-label="Nguồn" value={filters.source} onChange={e => change('source', e.target.value)}><option value="">Tất cả nguồn</option><option value="waqi">WAQI · Trạm</option><option value="api_ninjas">Điểm đại diện · API Ninjas</option></select></label>
      <label>Tỉnh / Thành phố<select aria-label="Tỉnh / Thành phố" value={filters.province} onChange={e => change('province', e.target.value)}><option value="">Toàn Việt Nam</option>{provinces.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}</select></label>
      <label>Độ mới<select aria-label="Độ mới" value={filters.freshness} onChange={e => change('freshness', e.target.value)}><option value="">Tất cả trạng thái</option>{Object.entries(freshnessLabels).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <label>Tìm địa điểm<input aria-label="Tìm địa điểm" type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Tên trạm, tỉnh/thành phố…" /></label>
      <div className="live-filter-actions">{hasFilters && <button className="live-reset" onClick={resetFilters}>Đặt lại</button>}<button className="live-refresh" onClick={() => liveStore.refresh()} disabled={state.loading}>{state.loading ? 'Đang tải…' : 'Cập nhật'}</button></div>
    </section>
    <div className="live-monitoring-status"><ProviderAges locations={state.locations} />{(hasFilters || state.loading) && <p className="text-xs text-muted" role="status">{state.loading ? 'Đang tải dữ liệu…' : `${visible.length} địa điểm`}</p>}</div>
    <LiveWorkspace expert={expert} admin={admin} active={isActive} locations={visible} allLocations={state.locations} provinces={provinces} province={filters.province} selected={selectedLocation} selectedProvince={admin ? null : selectedProvince}
      onSelect={setSelected} onProvince={selectProvince} onClearProvince={clearProvince} onClose={close} />
    {admin && <details className="live-diagnostics mt-4 rounded-card border border-border bg-surface p-3">
      <summary className="cursor-pointer text-sm font-semibold text-heading">Chẩn đoán vận hành</summary>
      <div className="pt-3">
      <div className="live-admin-kpis">{state.summary?.providers.map(p => <section key={p.source} className="rounded-card border border-border bg-surface p-3"><h2 className="mb-2 text-xs font-semibold text-accent">{sourceLabels[p.source]}</h2><div className="live-kpi-values">{[['Cấu hình',p.configured ?? '—'],['Có AQI hợp lệ',p.available],['Mới',p.fresh],['Cũ',p.stale],['Chưa có',p.unavailable],['Hợp lệ một phần',p.partially_valid],['Không hợp lệ',p.invalid],['Sai lệch địa lý',state.locations.filter(l => l.source === p.source && hasGeographicIssue(l)).length]].map(([name,value]) => <span key={name}><b>{value}</b><small>{name}</small></span>)}</div><details className="live-collector"><summary>Trạng thái thu thập</summary><p>Cron: {p.scheduler_status === 'failed' ? 'SQL lỗi' : p.scheduler_status === 'healthy' ? 'SQL đã thực thi' : 'Chưa xác minh'} · Lượt mới nhất: {p.latest_run_status ?? 'Không có'} · thu thập thành công {p.successful_records ?? '—'}/{p.expected_records ?? '—'} · kết thúc hợp lệ: <RelativeTime timestamp={p.latest_successful_collection_utc} /> ({localTime(p.latest_successful_collection_utc)})</p></details></section>)}</div>
    {state.providers?.filter(p => p.status !== 'available').map(p => <p role="status" key={p.source} className="mb-2 rounded-lg border border-highlight-border bg-highlight-soft p-2 text-xs text-highlight">{p.source === 'waqi' ? 'WAQI' : 'API Ninjas'} · {p.status === 'unavailable' ? 'Nguồn chưa khả dụng' : 'Chưa đủ dữ liệu'}{p.latest_run_status === 'failed' ? ' · Lượt thu thập mới nhất thất bại, giữ lần đọc hợp lệ trước' : ''}{p.issues.length > 0 ? ` · ${p.issues.map(code => verificationLabels[code] ?? 'Chưa xác minh được dữ liệu').join('; ')}` : ''}</p>)}
      <LiveCoverage locations={state.locations} codes={provinceCodes} />
      {state.cache && <div className="mt-3 flex flex-wrap gap-3 text-xs text-muted" aria-label="Trạng thái bộ nhớ Live">{Object.entries(state.cache).map(([source, cache]) => <span key={source}>{sourceLabels[source as keyof typeof sourceLabels]} · Cache: {cache.state} · {cache.locations} địa điểm · xác minh {cache.cache_age_seconds ?? '—'} giây trước{cache.persisted ? ' · đã lưu trên máy chủ' : ''}{cache.error_code ? ` · ${verificationLabels[cache.error_code] ?? 'Chưa kết nối được nguồn'}` : ''}</span>)}</div>}
      <section className="mt-4">
      <div className="mb-2 flex items-center justify-between gap-3"><h2 className="text-sm font-semibold text-heading">Địa điểm & chẩn đoán vị trí</h2><label className="text-xs text-muted">Sắp xếp <select className="rounded border border-border p-2" value={sort} onChange={e => setSort(e.target.value)}><option value="name">Tên địa điểm</option><option value="aqi">AQI trong từng nguồn</option></select></label></div>
      <div className="max-h-80 overflow-auto"><table className="live-admin-table"><thead><tr><th>Địa điểm</th><th>Nguồn</th><th data-align="right">AQI</th><th>Thời điểm dữ liệu / chất lượng</th><th>Tỉnh khai báo / vị trí</th><th>Kiểm tra vị trí</th><th>Thu thập</th></tr></thead><tbody>{visible.map(l => <tr key={l.id} data-selected={l.id === selected}><td><button className="text-left text-accent underline" onClick={() => { setSelected(l.id); document.querySelector('.live-detail')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }}>{locationLabel(l)}</button>{l.source === 'api_ninjas' && <small className="block text-muted">Điểm đại diện: {proxyCityLabel(l)}</small>}</td><td>{sourceLabels[l.source]}</td><td data-align="right">{displayValue(l.overall_aqi)}</td><td><SourceAge location={l} quality /></td><td>{l.declared_province_name ?? l.declared_province_code ?? '—'} / {l.province_name ?? (l.spatial_candidates.join(', ') || '—')}</td><td className={l.mapped ? 'text-success' : hasGeographicIssue(l) ? 'text-danger' : 'text-muted'}>{spatialStatusLabel(l)}</td><td><RelativeTime timestamp={l.collected_at_utc} /><small className="block">{localTime(l.collected_at_utc)}</small></td></tr>)}</tbody></table></div>
      {!visible.length && !state.loading && <p className="p-4 text-sm text-muted">Không có địa điểm phù hợp bộ lọc.</p>}
      </section>
      </div>
    </details>}
    <footer className="mt-3 text-[11px] text-muted">Nguồn: WAQI · API Ninjas</footer>
  </main>
}
