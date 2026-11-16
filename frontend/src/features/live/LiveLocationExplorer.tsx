import { useId, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent } from 'react'
import { DashboardIcon } from '../../components/ui/DashboardIcon'
import { liveAqiColor, MISSING_AQI_COLOR } from './aqiColors'
import { locationLabel, proxyCityLabel } from './locationLabels'
import { groupLocationsByProvince, type ExplorerProvince } from './locationGroups'
import { displayValue, spatialStatusLabel } from './model'
import { proxyAqiColor } from './provinceModel'
import { SourceAge } from './SourceAge'
import type { LiveLocation, Source } from './types'

const explorerTabs = [{ source: 'waqi', label: 'Trạm quan trắc' }, { source: 'api_ninjas', label: 'Đại diện địa phương' }] as const

export function LiveLocationExplorer({ neutral = false, locations, provinces, source, onSourceChange, onSelect }: {
  neutral?: boolean; locations: LiveLocation[]; provinces: ExplorerProvince[]; source: Source
  onSourceChange: (source: Source) => void; onSelect: (id: string) => void
}) {
  const { stations, proxies, groups } = useMemo(() => {
    const stations = locations.filter(location => location.source === 'waqi')
    return { stations, proxies: locations.filter(location => location.source === 'api_ninjas'), groups: groupLocationsByProvince(stations, provinces) }
  }, [locations, provinces])
  const [collapsed, setCollapsed] = useState<ReadonlySet<string | null>>(() => new Set())
  const explorer = useRef<HTMLElement>(null)
  const groupId = useId()
  const counts = { waqi: stations.length, api_ninjas: proxies.length }
  // A source filter with results in only one provider should reveal that tab.
  const tab: Source = counts[source] || !locations.length ? source : source === 'waqi' ? 'api_ninjas' : 'waqi'
  const changeTab = (next: Source) => {
    onSourceChange(next)
    explorer.current?.scrollTo({ top: 0 })
  }
  const keyboard = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
    event.preventDefault()
    const enabled = explorerTabs.filter(item => counts[item.source] > 0 || !locations.length)
    const next = event.key === 'Home' ? enabled[0] : event.key === 'End' ? enabled.at(-1)! : enabled[(enabled.findIndex(item => item.source === tab) + 1) % enabled.length]
    changeTab(next.source)
    explorer.current?.querySelector<HTMLButtonElement>(`[role="tab"][data-source="${next.source}"]`)?.focus({ preventScroll: true })
  }
  const toggle = (code: string | null) => setCollapsed(previous => {
    const next = new Set(previous)
    if (next.has(code)) next.delete(code); else next.add(code)
    return next
  })
  return <aside ref={explorer} className="live-detail live-explorer" aria-label="Danh sách địa điểm">
    <header className="live-explore-header">
      <div className="live-explore-heading">
        <span className="live-explore-icon"><DashboardIcon name="location" /></span>
        <div><h2>Khám phá địa điểm</h2></div>
        <span className="live-explore-count" aria-label={`${locations.length} địa điểm trong bộ lọc`}>{locations.length}</span>
      </div>
      <div className="live-explore-tabs" role="tablist" aria-label="Loại dữ liệu địa điểm">
        {explorerTabs.map(item => <button key={item.source} type="button" role="tab" id={`${groupId}-tab-${item.source}`}
          data-source={item.source} aria-selected={tab === item.source} aria-controls={`${groupId}-panel-${item.source}`}
          tabIndex={tab === item.source ? 0 : -1} disabled={counts[item.source] === 0 && locations.length > 0}
          onClick={() => changeTab(item.source)} onKeyDown={keyboard}><span>{item.label}</span><b>{counts[item.source]}</b></button>)}
      </div>
    </header>
    <div role="tabpanel" id={`${groupId}-panel-waqi`} aria-labelledby={`${groupId}-tab-waqi`} hidden={tab !== 'waqi'} tabIndex={0}>
      {stations.length ? <>
      <div className="live-explore-group-tools"><span>{groups.filter(group => group.code !== null).length} tỉnh/thành phố</span><div><button type="button" onClick={() => setCollapsed(new Set())}>Mở tất cả</button><button type="button" onClick={() => setCollapsed(new Set(groups.map(group => group.code)))}>Thu gọn</button></div></div>
      <div className="live-province-groups">{groups.map(group => {
        const expanded = !collapsed.has(group.code)
        const id = `${groupId}-${group.code ?? 'unknown'}`
        return <section key={group.code ?? 'unknown'} className="live-province-group" aria-labelledby={`${id}-heading`}>
          <h3 id={`${id}-heading`}><button type="button" className="live-province-toggle" aria-expanded={expanded} aria-controls={id} onClick={() => toggle(group.code)}>
            <span className="live-province-icon"><DashboardIcon name="location" size="small" /></span>
            <span className="live-province-name">{group.name}<small>{group.stations.length} trạm quan trắc</small></span>
            <DashboardIcon name={expanded ? 'chevronUp' : 'chevronDown'} size="small" />
          </button></h3>
          <div id={id} hidden={!expanded} className="live-province-content">
            <ul className="live-location-list">{group.stations.map(location => <LocationRow neutral={neutral} key={location.id} location={location} onSelect={onSelect} />)}</ul>
          </div>
        </section>
      })}</div>
      </> : <ExplorerEmpty />}
    </div>
    <div role="tabpanel" id={`${groupId}-panel-api_ninjas`} aria-labelledby={`${groupId}-tab-api_ninjas`} hidden={tab !== 'api_ninjas'} tabIndex={0}>
      {proxies.length ? <ul className="live-location-list live-proxy-list" aria-label="Điểm đại diện địa phương">{proxies.map(location => <LocationRow neutral={neutral} key={location.id} location={location} onSelect={onSelect} />)}</ul> : <ExplorerEmpty />}
    </div>
  </aside>
}

function ExplorerEmpty() {
  return <div className="live-explore-empty"><DashboardIcon name="location" size="brand" /><h3>Không có địa điểm phù hợp</h3><p>Thử đổi tỉnh, nguồn hoặc từ khóa tìm kiếm.</p></div>
}

function LocationRow({ neutral = false, location, onSelect }: { neutral?: boolean; location: LiveLocation; onSelect: (id: string) => void }) {
  const proxy = location.source === 'api_ninjas'
  const color = neutral ? '#c4e0eb' : proxy ? proxyAqiColor(location.overall_aqi) : (liveAqiColor(location.overall_aqi) ?? MISSING_AQI_COLOR).background
  return <li>
    <button type="button" onClick={() => onSelect(location.id)} className="live-location-row" data-source={location.source}
      style={{ '--location-aqi-color': color } as CSSProperties}>
      <span className="live-location-body">
        <strong>{locationLabel(location)}</strong>
        {proxy && <span className="live-location-place">Điểm đại diện: {proxyCityLabel(location)}</span>}
        {!location.mapped && <span className="live-location-warning">{location.declared_province_code && !['valid', 'assigned'].includes(location.spatial_validation_status) ? 'Tỉnh khai báo · ' : ''}{spatialStatusLabel(location)}</span>}
      </span>
      <span className="live-location-score"><span>AQI</span><b>{displayValue(location.overall_aqi)}</b></span>
      <span className="live-location-footer"><SourceAge location={location} quality /><span className="live-location-action">Chi tiết<DashboardIcon name="chevronRight" size="tiny" /></span></span>
    </button>
  </li>
}
