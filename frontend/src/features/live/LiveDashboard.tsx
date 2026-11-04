import { locationLabel, proxyCityLabel } from './locationLabels'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { loadVietnamProvinceMapData } from '../geography/provinceMapData'
import { AdminNavigation } from '../../pages/admin/AdminNavigation'
import { RelativeTime, SourceAge } from './SourceAge'
import { LiveCoverage, ProviderAges } from './LiveCoverage'
import { LiveMap } from './LiveMap'
import { LiveDetailPanel } from './LiveDetailPanel'
import { useLiveData } from './useLiveData'
import { liveStore } from './transport'
import { verificationLabels } from './errors'
import { displayValue, filteredLocations, hasGeographicIssue, spatialStatusLabel, freshnessLabels, localTime, sourceLabels } from './model'

const connectionLabels = { connecting: 'Đang kết nối Realtime', connected: 'Realtime đã kết nối', reconnecting: 'Đang kết nối lại · kiểm tra định kỳ', polling: 'Realtime chưa cấu hình · kiểm tra mỗi 60 giây', paused: 'Tạm dừng khi ẩn trang' }
function initialFilters() { const p = new URLSearchParams(window.location.search); return { source: p.get('live_source') ?? '', province: p.get('live_province') ?? '', freshness: p.get('live_freshness') ?? '' } }

export function LiveDashboard({ admin, active }: { admin: boolean; active: boolean }) {
  const state = useLiveData(active)
  const [filters, setFilters] = useState(initialFilters)
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const [sort, setSort] = useState('name')
  const [provinces, setProvinces] = useState<{ code: string; name: string }[]>([])
  useEffect(() => {
    let current = true
    loadVietnamProvinceMapData().then(data => {
      if (current) setProvinces(data.features.filter(f => f.properties.regionKind !== 'archipelago').map(f => ({ code: f.properties.code, name: f.properties.name })).sort((a,b) => a.name.localeCompare(b.name, 'vi')))
    }).catch(() => {})
    const navigate = () => setFilters(initialFilters())
    window.addEventListener('popstate', navigate)
    return () => { current = false; window.removeEventListener('popstate', navigate) }
  }, [])
  const change = useCallback((key: keyof typeof filters, value: string) => {
    setFilters(old => ({ ...old, [key]: value }))
    const url = new URL(window.location.href)
    const name = `live_${key}`
    if (value) url.searchParams.set(name, value); else url.searchParams.delete(name)
    window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`)
  }, [])
  const resetFilters = () => { setSearch(''); setFilters({ source: '', province: '', freshness: '' }); const url = new URL(window.location.href); ['source', 'province', 'freshness'].forEach(key => url.searchParams.delete(`live_${key}`)); window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`) }
  const hasFilters = Boolean(search || filters.source || filters.province || filters.freshness)
  const selectProvince = useCallback((code: string) => change('province', code), [change])
  const visible = useMemo(() => filteredLocations(state.locations, filters.source, filters.province, filters.freshness, search).sort((a,b) => sort === 'aqi' ? a.source.localeCompare(b.source) || (b.overall_aqi ?? -1) - (a.overall_aqi ?? -1) : locationLabel(a).localeCompare(locationLabel(b), 'vi')), [state.locations, filters, search, sort])
  const selectedLocation = visible.find(l => l.id === selected) ?? null
  const mapped = visible.filter(l => l.mapped).length
  const fresh = visible.filter(l => l.freshness.status === 'fresh').length
  const provinceCodes = useMemo(() => new Set(provinces.map(p => p.code)), [provinces])
  const close = () => { setSelected(null); setTimeout(() => document.querySelector<HTMLElement>('.live-location-row')?.focus(), 0) }
  return <main className="live-dashboard mx-auto max-w-[1800px] px-8 pb-6 max-md:px-4">
    <header className="mb-3 flex flex-wrap items-center justify-between gap-3">
      <div><p className="text-[.7rem] font-semibold tracking-wider text-accent">VIỆT NAM · CẬP NHẬT ĐỊNH KỲ THEO GIỜ</p><h1 className="mt-1 text-xl font-semibold text-heading">{admin ? 'Giám sát vận hành' : 'Không khí quanh bạn'}</h1></div>
      <div className="text-right text-xs text-muted"><p className="live-connection" role="status" data-status={state.connection}>{connectionLabels[state.connection]}</p>{state.connection === 'connected' && <p className="mt-1">{state.lastEvent ? `Thông báo gần nhất: ${localTime(state.lastEvent)}` : 'Đã kết nối · chờ lượt thu thập mới'}</p>}<p className="mt-1">Thời điểm dữ liệu được hiển thị riêng theo nguồn</p></div>
    </header>
    {admin && <AdminNavigation active="air" />}
    {state.error && <div role="alert" className="mb-3 flex items-center justify-between gap-3 rounded-lg border border-danger/25 bg-danger-soft p-3 text-sm text-danger"><span>{state.error}</span><button onClick={() => liveStore.refresh()} className="min-h-9 shrink-0 rounded border px-3">Thử lại</button></div>}
    {Object.values(state.cache ?? {}).some(c => c.state === 'degraded') && <p role="status" className="mb-2 rounded-lg border border-highlight-border bg-highlight-soft p-2 text-xs text-highlight">Đang giữ snapshot đã xác minh trước đó. Máy chủ đang thử kết nối lại nguồn; thời gian quan trắc và thu thập được giữ nguyên.</p>}
    {state.providers?.filter(p => p.status !== 'available').map(p => <p role="status" key={p.source} className="mb-2 rounded-lg border border-highlight-border bg-highlight-soft p-2 text-xs text-highlight">{sourceLabels[p.source]} · {p.status === 'unavailable' ? 'Nguồn chưa khả dụng' : 'Dữ liệu có một phần'}{p.latest_run_status === 'failed' ? ' · Lượt thu thập mới nhất thất bại, giữ lần đọc hợp lệ trước' : p.latest_run_status === 'partial' ? ' · Thu thập một phần' : ''}{p.issues.length > 0 ? ` · ${p.issues.map(code => verificationLabels[code] ?? 'Chưa xác minh được dữ liệu').join('; ')}` : ''}</p>)}
    <section data-filtered={hasFilters} className="live-toolbar" aria-label="Bộ lọc Live">
      <label>Nguồn<select aria-label="Nguồn" value={filters.source} onChange={e => change('source', e.target.value)}><option value="">Tất cả nguồn</option><option value="waqi">WAQI · Trạm</option><option value="api_ninjas">API Ninjas · City proxy</option></select></label>
      <label>Tỉnh / Thành phố<select aria-label="Tỉnh / Thành phố" value={filters.province} onChange={e => change('province', e.target.value)}><option value="">Toàn Việt Nam</option>{provinces.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}</select></label>
      <label>Độ mới<select aria-label="Độ mới" value={filters.freshness} onChange={e => change('freshness', e.target.value)}><option value="">Tất cả trạng thái</option>{Object.entries(freshnessLabels).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <label>Tìm địa điểm<input aria-label="Tìm địa điểm" type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Tên trạm, UID, thành phố…" /></label>
      <div className="live-filter-actions">{hasFilters && <button className="live-reset" onClick={resetFilters}>Đặt lại</button>}<button className="live-refresh" onClick={() => liveStore.refresh()} disabled={state.loading}>{state.loading ? 'Đang tải…' : 'Cập nhật'}</button></div>
    </section>
    {admin && <>
      <div className="live-admin-kpis">{state.summary?.providers.map(p => <section key={p.source} className="rounded-card border border-border bg-surface p-3"><h2 className="mb-2 text-xs font-semibold text-accent">{sourceLabels[p.source]}</h2><div className="live-kpi-values">{[['Cấu hình',p.configured ?? '—'],['Có AQI hợp lệ',p.available],['Mới',p.fresh],['Cũ',p.stale],['Chưa có',p.unavailable],['Hợp lệ một phần',p.partially_valid],['Không hợp lệ',p.invalid],['Sai lệch địa lý',state.locations.filter(l => l.source === p.source && hasGeographicIssue(l)).length]].map(([name,value]) => <span key={name}><b>{value}</b><small>{name}</small></span>)}</div><details className="live-collector"><summary>Trạng thái thu thập</summary><p>Cron: {p.scheduler_status === 'failed' ? 'SQL lỗi' : p.scheduler_status === 'healthy' ? 'SQL đã thực thi' : 'Chưa xác minh'} · Lượt mới nhất: {p.latest_run_status ?? 'Không có'} · thu thập thành công {p.successful_records ?? '—'}/{p.expected_records ?? '—'} · kết thúc hợp lệ: <RelativeTime timestamp={p.latest_successful_collection_utc} /> ({localTime(p.latest_successful_collection_utc)})</p></details></section>)}</div>
    </>}
    <ProviderAges locations={state.locations} />
    {admin && <LiveCoverage locations={state.locations} codes={provinceCodes} />}
    <div className="mb-2 flex flex-wrap justify-between gap-2 text-xs text-muted" aria-live="polite"><span>{state.loading ? 'Đang tải snapshot từ Supabase…' : `${visible.length} địa điểm · ${mapped} vị trí hợp lệ · ${fresh} mới cập nhật`}</span><span>WAQI: trạm · API Ninjas: đại diện thành phố</span></div>
    <div className={`live-workspace ${admin ? 'live-workspace-admin' : ''}`}>
      <LiveMap active={active} locations={visible} province={filters.province} selected={selectedLocation?.id ?? null} onSelect={setSelected} onProvince={selectProvince} />
      <LiveDetailPanel selected={selectedLocation} locations={visible} onSelect={setSelected} onClose={close} active={active} />
    </div>
    {admin && state.cache && <div className="mt-3 flex flex-wrap gap-3 text-xs text-muted" aria-label="Trạng thái bộ nhớ Live">{Object.entries(state.cache).map(([source, cache]) => <span key={source}>{sourceLabels[source as keyof typeof sourceLabels]} · Cache: {cache.state} · {cache.locations} địa điểm · xác minh {cache.cache_age_seconds ?? '—'} giây trước{cache.persisted ? ' · đã lưu trên máy chủ' : ''}{cache.error_code ? ` · ${verificationLabels[cache.error_code] ?? 'Chưa kết nối được nguồn'}` : ''}</span>)}</div>}
    {admin && <section className="live-diagnostics mt-4 rounded-card border border-border bg-surface p-3">
      <div className="mb-2 flex items-center justify-between gap-3"><h2 className="text-sm font-semibold text-heading">Địa điểm & chẩn đoán vị trí</h2><label className="text-xs text-muted">Sắp xếp <select className="rounded border border-border p-2" value={sort} onChange={e => setSort(e.target.value)}><option value="name">Tên địa điểm</option><option value="aqi">AQI trong từng nguồn</option></select></label></div>
      <div className="max-h-80 overflow-auto"><table className="live-admin-table"><thead><tr><th>Địa điểm</th><th>Nguồn</th><th>AQI</th><th>Thời điểm dữ liệu / chất lượng</th><th>Tỉnh khai báo / vị trí</th><th>Kiểm tra vị trí</th><th>Thu thập · UTC+7</th></tr></thead><tbody>{visible.map(l => <tr key={l.id} data-selected={l.id === selected}><td><button className="text-left text-accent underline" onClick={() => { setSelected(l.id); document.querySelector('.live-detail')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }}>{locationLabel(l)}</button>{l.source === 'api_ninjas' && <small className="block text-muted">Điểm đại diện: {proxyCityLabel(l)}</small>}</td><td>{sourceLabels[l.source]}</td><td>{displayValue(l.overall_aqi)}</td><td><SourceAge location={l} quality /></td><td>{l.declared_province_name ?? l.declared_province_code ?? '—'} / {l.province_name ?? (l.spatial_candidates.join(', ') || '—')}</td><td className={l.mapped ? 'text-success' : hasGeographicIssue(l) ? 'text-danger' : 'text-muted'}>{spatialStatusLabel(l)}</td><td><RelativeTime timestamp={l.collected_at_utc} /><small className="block">{localTime(l.collected_at_utc)}</small></td></tr>)}</tbody></table></div>
      {!visible.length && !state.loading && <p className="p-4 text-sm text-muted">Không có địa điểm phù hợp bộ lọc.</p>}
    </section>}
    <footer className="mt-3 text-[11px] text-muted">Nguồn: WAQI / API Ninjas · AQI theo phương pháp của từng nguồn · Không tính trung bình AQI toàn quốc. — = không có dữ liệu.</footer>
  </main>
}
