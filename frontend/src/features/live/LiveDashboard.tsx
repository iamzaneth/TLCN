import { useRef } from 'react'
import { FilterToolbar, PageHeader } from '../../components/ui/Workspace'
import { LocationDiagnostics, ProviderOperations } from './LiveOperations'
import { InitialPageLoading } from '../../components/ui/PageLoading'
import { ProviderAges } from './LiveCoverage'
import { LiveWorkspace } from './LiveWorkspace'
import { liveStore } from './transport'
import { useLiveWorkspace } from './useLiveWorkspace'
import { freshnessLabels, sourceLabels } from './model'

const connectionLabels = { connecting: 'Đang kết nối', connected: 'Đã kết nối', reconnecting: 'Đang kết nối lại', polling: 'Cập nhật tự động', paused: 'Tạm dừng khi ẩn trang' }
export function LiveDashboard({ admin, active, operations = false, expert = false }: { admin: boolean; active: boolean; operations?: boolean; expert?: boolean }) {
  const { state, isActive, filters, search, setSearch, selected, setSelected, sort, setSort, provinces, change, resetFilters, hasFilters, selectProvince, clearProvince, visible, selectedLocation, selectedProvince, provinceCodes, close } = useLiveWorkspace(active)
  const page = useRef<HTMLElement>(null)
  const inspect = (id: string) => {
    setSelected(id)
    requestAnimationFrame(() => page.current?.querySelector('.live-detail')?.scrollIntoView({ block: 'nearest' }))
  }
  const status = <p className="live-connection text-xs text-muted" role="status" data-status={state.connection}>{connectionLabels[state.connection]}</p>
  return <main ref={page} data-live-active={isActive} className={`live-dashboard ${admin ? 'shell-width admin-page' : ''}`}>
    <InitialPageLoading loading={state.loading && !state.cache} />
    {expert ? <div className="mb-3">{status}</div> : <PageHeader title={operations ? 'Giám sát vận hành' : 'Chất lượng không khí trực tiếp'}
      description={operations ? 'Theo dõi độ mới, lượt thu thập và kiểm tra vị trí từ từng nguồn.' : 'Quan trắc theo trạm và điểm đại diện tại Việt Nam.'} actions={status} />}
    {state.error && <div role="alert" className="mb-3 flex items-center justify-between gap-3 rounded-lg border border-danger/25 bg-danger-soft p-3 text-sm text-danger"><span>{state.error}</span><button onClick={() => liveStore.refresh()} className="min-h-9 shrink-0 rounded border px-3">Thử lại</button></div>}
    {Object.values(state.cache ?? {}).some(c => c.state === 'degraded') && <p role="status" className="mb-2 rounded-lg border border-highlight-border bg-highlight-soft p-2 text-xs text-highlight">Kết nối nguồn đang gián đoạn. Đang hiển thị dữ liệu gần nhất.</p>}
    {state.providers?.filter(p => p.status === 'unavailable' && !['loading','cold'].includes(state.cache?.[p.source]?.state ?? '')).map(p => <p role="status" key={p.source} className="mb-2 text-xs text-highlight">{sourceLabels[p.source]} chưa khả dụng.</p>)}
    {operations && <ProviderOperations state={state} codes={provinceCodes} />}
    <FilterToolbar data-filtered={hasFilters} className="live-toolbar" aria-label="Bộ lọc Live">
      <label>Nguồn<select aria-label="Nguồn" value={filters.source} onChange={e => change('source', e.target.value)}><option value="">Tất cả nguồn</option><option value="waqi">WAQI · Trạm</option><option value="api_ninjas">Điểm đại diện · API Ninjas</option></select></label>
      <label>Tỉnh / Thành phố<select aria-label="Tỉnh / Thành phố" value={filters.province} onChange={e => e.target.value ? selectProvince(e.target.value) : clearProvince()}><option value="">Toàn Việt Nam</option>{provinces.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}</select></label>
      <label>Độ mới<select aria-label="Độ mới" value={filters.freshness} onChange={e => change('freshness', e.target.value)}><option value="">Tất cả trạng thái</option>{Object.entries(freshnessLabels).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <label>Tìm địa điểm<input aria-label="Tìm địa điểm" type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Tên trạm, tỉnh/thành phố…" /></label>
      <div className="live-filter-actions">{hasFilters && <button className="live-reset" onClick={resetFilters}>Đặt lại</button>}<button className="live-refresh" onClick={() => liveStore.refresh()} disabled={state.loading}>{state.loading ? 'Đang tải…' : 'Cập nhật'}</button></div>
    </FilterToolbar>
    <div className="live-monitoring-status"><ProviderAges locations={state.locations} />{(hasFilters || state.loading) && <p className="text-xs text-muted" role="status">{state.loading ? 'Đang tải dữ liệu…' : `${visible.length} địa điểm`}</p>}</div>
    <LiveWorkspace expert={expert} admin={admin} active={isActive} locations={visible} allLocations={state.locations} provinces={provinces} province={filters.province} selected={selectedLocation} selectedProvince={admin ? null : selectedProvince}
      onSelect={setSelected} loading={state.loading && !state.cache} onProvince={selectProvince} onClearProvince={clearProvince} onClose={close} />
    {admin && !operations && <details className="mt-4">
      <summary className="cursor-pointer text-sm font-semibold text-heading">Chẩn đoán vận hành</summary>
      <ProviderOperations state={state} codes={provinceCodes} />
    </details>}
    {admin && <LocationDiagnostics locations={visible} selected={selected} onSelect={inspect} sort={sort} onSort={setSort} />}
  </main>
}
