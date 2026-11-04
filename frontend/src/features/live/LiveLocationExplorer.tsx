import type { CSSProperties } from 'react'
import { DashboardIcon } from '../../components/ui/DashboardIcon'
import { liveAqiColor, MISSING_AQI_COLOR } from './aqiColors'
import { locationLabel, proxyCityLabel } from './locationLabels'
import { displayValue } from './model'
import { proxyAqiColor } from './provinceModel'
import { SourceAge } from './SourceAge'
import type { LiveLocation } from './types'

export function LiveLocationExplorer({ locations, onSelect }: {
  locations: LiveLocation[]; onSelect: (id: string) => void
}) {
  const stations = locations.filter(location => location.source === 'waqi').length
  const proxies = locations.length - stations
  return <aside className="live-detail live-explorer" aria-label="Danh sách địa điểm">
    <header className="live-explore-header">
      <div className="live-explore-heading">
        <span className="live-explore-icon"><DashboardIcon name="location" /></span>
        <div><h2>Khám phá địa điểm</h2><p>Chọn địa điểm để xem chi tiết.</p></div>
        <span className="live-explore-count" aria-label={`${locations.length} địa điểm trong bộ lọc`}>{locations.length}</span>
      </div>
      <div className="live-explore-sources" aria-label="Số địa điểm theo nguồn">
        {stations > 0 && <span data-source="waqi"><DashboardIcon name="location" size="tiny" />WAQI <b>{stations}</b></span>}
        {proxies > 0 && <span data-source="api_ninjas"><DashboardIcon name="layers" size="tiny" />API Ninjas <b>{proxies}</b></span>}
      </div>
    </header>
    {locations.length ? <ul className="live-location-list" aria-label="Các địa điểm theo bộ lọc">{locations.map(location => {
      const proxy = location.source === 'api_ninjas'
      const color = proxy ? proxyAqiColor(location.overall_aqi) : (liveAqiColor(location.overall_aqi) ?? MISSING_AQI_COLOR).background
      return <li key={location.id}>
        <button type="button" onClick={() => onSelect(location.id)} className="live-location-row" data-source={location.source}
          style={{ '--location-aqi-color': color } as CSSProperties}>
          <span className="live-location-body">
            <span className="live-location-source"><DashboardIcon name={proxy ? 'layers' : 'location'} size="tiny" />{proxy ? 'API Ninjas' : 'WAQI · Trạm'}</span>
            <strong>{locationLabel(location)}</strong>
            <span className="live-location-place">{proxy ? `Điểm đại diện: ${proxyCityLabel(location)}` : location.province_name ?? location.declared_province_name ?? 'Chưa xác định tỉnh'}</span>
          </span>
          <span className="live-location-score"><span>AQI</span><b>{displayValue(location.overall_aqi)}</b></span>
          <span className="live-location-footer"><SourceAge location={location} quality /><span className="live-location-action">Chi tiết<DashboardIcon name="chevronRight" size="tiny" /></span></span>
        </button>
      </li>
    })}</ul> : <div className="live-explore-empty"><DashboardIcon name="location" size="brand" /><h3>Không có địa điểm phù hợp</h3><p>Thử đổi tỉnh, nguồn hoặc từ khóa tìm kiếm.</p></div>}
  </aside>
}
