import { useEffect, useId, useState } from 'react'
import { Button } from '../../components/ui/Button'
import { DashboardIcon } from '../../components/ui/DashboardIcon'
import { FilterToolbar, Masthead, PageHeader } from '../../components/ui/Workspace'
import { LiveWorkspace } from './LiveWorkspace'
import { ProviderAges } from './LiveCoverage'
import { freshnessLabels, sourceLabels } from './model'
import { liveStore } from './transport'
import { useLiveWorkspace } from './useLiveWorkspace'
import './publicMonitoring.css'

const connection = {
  connecting: 'Đang kết nối',
  connected: 'Đang cập nhật trực tiếp',
  reconnecting: 'Đang kết nối lại',
  polling: 'Cập nhật tự động',
  paused: 'Tạm dừng cập nhật',
}

export default function PublicMonitoring() {
  const { state, isActive, filters, search, setSearch, setSelected, provinces, change, resetFilters, hasFilters, selectProvince, clearProvince, visible, selectedLocation, selectedProvince, close } = useLiveWorkspace(true)
  const [showFilters, setShowFilters] = useState(false)
  const filterId = useId()
  const directoryId = useId()

  useEffect(() => {
    if (!isActive) return
    const url = new URL(window.location.href)
    const before = url.search
    // Retired public Historical links open Live and retain only their Live scope.
    for (const key of ['mode', 'source', 'timeline_id', 'compatibility_id', 'resolution', 'start', 'end', 'method_version', 'series_id', 'release_id']) url.searchParams.delete(key)
    if (url.search !== before) {
      window.history.replaceState(null, '', url)
      window.dispatchEvent(new Event('expert:scope'))
    }
  }, [isActive])

  return <div className="public-monitor">
    <Masthead><a className="product-header-link" href="#nguon-quan-trac">Nguồn dữ liệu</a></Masthead>
    <main className="public-content shell-width" data-live-active={isActive}>
      <PageHeader title="Chất lượng không khí hôm nay" description="Tra cứu chỉ số AQI theo tỉnh, thành phố hoặc trạm quan trắc."
        actions={<><span className="monitor-connection" role="status" data-status={state.connection}>{connection[state.connection]}</span><a className="public-directory-link" href={`#${directoryId}`}>{state.loading ? 'Danh sách địa điểm' : `${visible.length} địa điểm`} ↓</a></>} />
      <FilterToolbar className="public-map-filters" aria-label="Bộ lọc Live">
        <label className="public-search">
          <span className="sr-only">Tìm địa điểm</span>
          <DashboardIcon name="search" />
          <input className="ui-control" type="search" aria-label="Tìm địa điểm" value={search} onChange={event => setSearch(event.target.value)} placeholder="Tìm theo tên trạm hoặc tỉnh…" />
        </label>
        <label className="public-province">
          <span className="sr-only">Tỉnh / Thành phố</span>
          <DashboardIcon name="location" />
          <select className="ui-control" aria-label="Tỉnh / Thành phố" value={filters.province} onChange={event => event.target.value ? selectProvince(event.target.value) : clearProvince()}>
            <option value="">Toàn Việt Nam</option>
            {provinces.map(province => <option key={province.code} value={province.code}>{province.name}</option>)}
          </select>
        </label>
        <div className="public-filter-buttons">
          <Button aria-label="Bộ lọc" aria-controls={filterId} aria-expanded={showFilters} onClick={() => setShowFilters(open => !open)}>
            Bộ lọc{(filters.source || filters.freshness) && <span className="filter-applied-dot" aria-hidden="true" />}
          </Button>
          <Button variant="icon" title="Cập nhật dữ liệu" aria-label="Cập nhật dữ liệu" onClick={() => liveStore.refresh()} disabled={state.loading}>
            <DashboardIcon name="reset" />
          </Button>
        </div>
        <div className="public-advanced-filters" id={filterId} hidden={!showFilters}>
          <label>Nguồn<select className="ui-control" aria-label="Nguồn" value={filters.source} onChange={event => change('source', event.target.value)}>
            <option value="">Tất cả nguồn</option><option value="waqi">WAQI · Trạm</option><option value="api_ninjas">Điểm đại diện · API Ninjas</option>
          </select></label>
          <label>Độ mới<select className="ui-control" aria-label="Độ mới" value={filters.freshness} onChange={event => change('freshness', event.target.value)}>
            <option value="">Tất cả trạng thái</option>{Object.entries(freshnessLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></label>
          {hasFilters && <Button onClick={resetFilters}>Đặt lại bộ lọc</Button>}
        </div>
      </FilterToolbar>
      {state.error && <div className="monitor-notice" role="alert"><span>{state.error}</span><Button onClick={() => liveStore.refresh()}>Thử lại</Button></div>}
      {Object.values(state.cache ?? {}).some(cache => cache.state === 'degraded') && <p role="status" className="monitor-notice">Kết nối nguồn đang gián đoạn. Đang hiển thị dữ liệu gần nhất.</p>}
      {state.providers?.filter(provider => provider.status === 'unavailable' && !['loading', 'cold'].includes(state.cache?.[provider.source]?.state ?? '')).map(provider =>
        <p role="status" key={provider.source} className="monitor-notice">{sourceLabels[provider.source]} chưa khả dụng.</p>)}
      <LiveWorkspace variant="public" directoryId={directoryId} admin={false} active={isActive} loading={state.loading && !state.cache} locations={visible} allLocations={state.locations} provinces={provinces}
        province={filters.province} selected={selectedLocation} selectedProvince={selectedProvince} onSelect={setSelected} onProvince={selectProvince} onClearProvince={clearProvince} onClose={close} />
      <section className="public-source-footer" id="nguon-quan-trac" aria-label="Nguồn dữ liệu quan trắc">
        <div><h2>Nguồn dữ liệu</h2><p>Thời điểm gần nhất cho từng nguồn. Xem thông tin của trạm hoặc điểm đại diện để biết độ mới tại địa điểm.</p></div>
        <ProviderAges locations={state.locations} />
      </section>
    </main>
  </div>
}
