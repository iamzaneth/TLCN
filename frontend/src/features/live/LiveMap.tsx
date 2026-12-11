import { MapFrame } from '../../components/ui/Workspace'
import { useContext } from 'react'
import { HistoryNavigation } from './historyNavigation'
import { memo, useCallback, useEffect, useLayoutEffect, useImperativeHandle, useMemo, useRef, useState, type Ref } from 'react'
import { divIcon, latLngBounds, type Marker as LeafletMarker } from 'leaflet'
import { AttributionControl, Circle, MapContainer, Marker, Pane, Popup, Tooltip, useMap, ZoomControl } from 'react-leaflet'
import { Button } from '../../components/ui/Button'
import { DashboardIcon } from '../../components/ui/DashboardIcon'
import { MapSizeSync } from '../geography/VietnamProvinceMap'
import { MapBackgroundReset } from '../geography/MapBackgroundReset'
import { WorldBasemap } from '../geography/WorldBasemap'
import { provinceProxies, proxyAqiColor, PROXY_NO_DATA } from './provinceModel'
import { currentFreshness } from './relativeTime'
import { VIETNAM_MAP_CENTER, VIETNAM_MAP_BOUNDS, VIETNAM_MIN_ZOOM } from '../geography/vietnamMapViewport'
import { ProvinceBoundaryLayer } from '../geography/ProvinceBoundaryLayer'
import { loadVietnamProvinceMapData, type ProvinceFeatureCollection } from '../geography/provinceMapData'
import type { ProvinceSnapshot } from '../dashboard/types'
import type { LiveLocation } from './types'
import { LivePreviewCard, type PreviewPointer } from './LivePreviewCard'
import { StationPreview } from './StationPreview'
import { clusterLocations } from './clusters'
import { LIVE_AQI_BANDS, liveAqiColor, MISSING_AQI_COLOR } from './aqiColors'
import { displayValue, sourceLabels } from './model'
import type { ClimateTraceSource } from './EmissionContextPanel'
import { sourceName, emissionSectorLabel, emissionSubsectorLabel } from '../emissions/presentation'

const AQI_GUIDANCE = [
  'Không khí trong lành, an toàn cho sức khỏe hầu hết mọi người.',
  'Không khí ở mức chấp nhận được, một số nhóm nhạy cảm có thể bị ảnh hưởng nhẹ.',
  'Không khí ô nhiễm vừa phải, nhóm nhạy cảm cần hạn chế ra ngoài.',
  'Không khí ô nhiễm nghiêm trọng, mọi người nên hạn chế các hoạt động ngoài trời.',
  'Nguy cơ sức khỏe cao, cần có biện pháp bảo vệ đặc biệt, hạn chế ra ngoài.',
  'Không khí rất độc hại, có thể ảnh hưởng nghiêm trọng đến sức khỏe, mọi người nên ở trong nhà và sử dụng các thiết bị lọc không khí.',
] as const

type AqiInspection = { name: string; aqi: number | null } | null

const StationMarker = memo(function StationMarker({ location, selected, onHover, onLeave, onPin }: { location: LiveLocation; selected: boolean; onHover: (id: string, pointer?: PreviewPointer) => void; onLeave: () => void; onPin: (id: string) => void }) {
  const marker = useRef<LeafletMarker>(null)
  useEffect(() => {
    const element = marker.current?.getElement()
    if (!element) return
    const focus = () => onHover(location.id), blur = () => onLeave()
    const activate = (event: KeyboardEvent) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); event.stopPropagation(); onPin(location.id) } }
    element.addEventListener('focus', focus); element.addEventListener('blur', blur); element.addEventListener('keydown', activate)
    return () => { element.removeEventListener('focus', focus); element.removeEventListener('blur', blur); element.removeEventListener('keydown', activate) }
  }, [location.id, onHover, onLeave, onPin])
  const icon = useMemo(() => location.source === 'waqi'
    ? divIcon({ className: 'live-marker-wrapper live-station-wrapper', iconSize: [44, 50], iconAnchor: [22, 50],
      html: '<span class="live-station-sign"><span class="live-marker live-station">—</span><span class="live-station-pole" aria-hidden="true"></span></span>' })
    : divIcon({ className: 'live-marker-wrapper', iconSize: [44, 44], iconAnchor: [22, 22], html: '<span class="live-marker live-proxy">—</span>' }), [location.source])
  useEffect(() => {
    // Leaflet adds its icon in an effect, so paint after that lifecycle.
    // Keep Leaflet's marker element and keyboard focus during value updates.
    const label = marker.current?.getElement()?.querySelector<HTMLElement>('.live-marker')
    if (label) {
      const colors = liveAqiColor(location.overall_aqi) ?? MISSING_AQI_COLOR
      label.textContent = displayValue(location.overall_aqi)
      label.style.setProperty('--live-aqi-background', colors.background)
      label.style.setProperty('--live-aqi-foreground', colors.foreground)
      label.classList.toggle('live-marker-selected', selected)
    }
  }, [location.overall_aqi, location.source, selected, icon])
  return <Marker ref={marker} position={[location.latitude!, location.longitude!]} icon={icon} keyboard autoPanOnFocus={false}
    title={`${location.display_name} · ${sourceLabels[location.source]}`} bubblingMouseEvents={false}
    eventHandlers={{ mouseover: event => onHover(location.id, { x: event.originalEvent.clientX, y: event.originalEvent.clientY }), mouseout: onLeave, click: () => onPin(location.id) }} />
})

const emissionSourceIcon = divIcon({ className: 'emission-marker-wrapper', iconSize: [26, 32], iconAnchor: [13, 30], html: '<span class="emission-marker" aria-hidden="true">◆</span>' })

export interface LiveMapControls { closePreview: () => void }

function LiveMarkers({ controlsRef, active, locations, selected, onSelect, onInspect, geography, province, onProvince, onClearProvince, emissionSources, emissionCenter, emissionRadius }: { controlsRef?: Ref<LiveMapControls>; showGuidance?: boolean; active: boolean; locations: LiveLocation[]; selected: string | null; onSelect: (id: string) => void; onInspect: (value: AqiInspection) => void; geography: ProvinceFeatureCollection | null; province: string; onProvince: (code: string) => void; onClearProvince: () => void; emissionSources: ClimateTraceSource[]; emissionCenter?: [number, number]; emissionRadius?: number }) {
  const historyNavigation = useContext(HistoryNavigation)
  const map = useMap()
  const [zoom, setZoom] = useState(() => map.getZoom())
  const [hovered, setHovered] = useState<string | null>(null)
  const [pinned, setPinned] = useState<string | null>(null)
  const [hoverAnchor, setHoverAnchor] = useState<PreviewPointer | null>(null)
  const [pinnedAnchor, setPinnedAnchor] = useState<PreviewPointer | null>(null)
  const interaction = useRef({ hovered, hoverAnchor, pinned, pinnedAnchor })
  useLayoutEffect(() => { interaction.current = { hovered, hoverAnchor, pinned, pinnedAnchor } }, [hovered, hoverAnchor, pinned, pinnedAnchor])
  const latestPointer = useRef<PreviewPointer | null>(null)
  const opening = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const closing = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const cancel = useCallback(() => { clearTimeout(opening.current); clearTimeout(closing.current) }, [])
  const dismiss = useCallback(() => { cancel(); setHovered(null); setPinned(null); setHoverAnchor(null); setPinnedAnchor(null) }, [cancel])
  useImperativeHandle(controlsRef, () => ({ closePreview: dismiss }), [dismiss])
  const enter = useCallback((id: string, pointer?: PreviewPointer) => { cancel(); if (pointer) latestPointer.current = pointer; opening.current = setTimeout(() => { setHoverAnchor(pointer ? latestPointer.current : null); setHovered(id) }, 40) }, [cancel])
  const leave = useCallback(() => { cancel(); closing.current = setTimeout(() => setHovered(null), 180) }, [cancel])
  const keep = useCallback(() => cancel(), [cancel])
  const pin = useCallback((id: string) => {
    const current = interaction.current
    cancel(); setPinnedAnchor(id === current.hovered ? current.hoverAnchor : id === current.pinned ? current.pinnedAnchor : null)
    setHovered(null); setPinned(id); onSelect(id)
  }, [cancel, onSelect])
  useEffect(() => {
    if (!active) return
    const changed = () => setZoom(map.getZoom())
    const track = (event: PointerEvent) => { if (['mouse', 'pen'].includes(event.pointerType)) latestPointer.current = { x: event.clientX, y: event.clientY } }
    map.getContainer().addEventListener('pointermove', track, { passive: true })
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') dismiss() }
    map.on('zoomend', changed); map.on('click', dismiss); window.addEventListener('keydown', escape)
    return () => { map.getContainer().removeEventListener('pointermove', track); cancel(); map.off('zoomend', changed); map.off('click', dismiss); window.removeEventListener('keydown', escape) }
  }, [map, cancel, dismiss, active])
  const stations = useMemo(() => locations.filter(l => l.source === 'waqi' && l.verification_status === 'verified'), [locations])
  const proxies = useMemo(() => provinceProxies(locations, new Set(geography?.features.filter(f => f.properties.regionKind !== 'archipelago').map(f => f.properties.code) ?? [])), [locations, geography])
  const provinces = useMemo(() => new Map<string, ProvinceSnapshot>(geography?.features.filter(f => f.properties.regionKind !== 'archipelago').map(f => [f.properties.code, { provinceCode: f.properties.code, provinceName: f.properties.name, aqi: proxies.get(f.properties.code)?.overall_aqi ?? null, status: null, pm25: null, pm10: null }]) ?? []), [geography, proxies])
  const clusters = useMemo(() => clusterLocations(stations, position => map.project(position, zoom)), [stations, map, zoom])
  // Resolve from the current shared snapshot, never from the mouse event's old record.
  const inspected = hovered ?? pinned
  const provinceCode = inspected?.startsWith('province:') ? inspected.slice(9) : null
  const provinceInfo = provinceCode ? provinces.get(provinceCode) : null
  const preview = provinceCode ? proxies.get(provinceCode) : locations.find(l => l.id === inspected && l.mapped)
  useEffect(() => { if (active) onInspect(inspected ? { name: provinceInfo?.provinceName ?? preview?.display_name ?? '', aqi: preview?.overall_aqi ?? null } : null) }, [active, inspected, provinceInfo?.provinceName, preview?.display_name, preview?.overall_aqi, onInspect])
  const provincePin = useCallback((code: string) => {
    if (province === code) {
      cancel(); setHovered(null); setPinned(null); setHoverAnchor(null); setPinnedAnchor(null)
      onClearProvince()
      return
    }
    const current = interaction.current
    cancel(); setPinnedAnchor(current.hovered === `province:${code}` ? current.hoverAnchor : null)
    setHovered(null); setPinned(`province:${code}`); onProvince(code)
    const proxy = proxies.get(code); if (proxy) onSelect(proxy.id)
  }, [cancel, onClearProvince, onProvince, onSelect, province, proxies])
  const hoverProvince = useCallback((p: ProvinceSnapshot, x: number, y: number, input?: 'pointer' | 'keyboard') => enter(`province:${p.provinceCode}`, input === 'keyboard' ? undefined : { x, y }), [enter])
  const selectProvince = useCallback((p: ProvinceSnapshot) => provincePin(p.provinceCode), [provincePin])
  const provinceStyle = useCallback((code: string) => {
    const proxy = proxies.get(code)
    return { fillColor: proxyAqiColor(proxy?.overall_aqi), fillOpacity: .9, color: 'var(--color-map-province-border)', weight: .8, opacity: .9, dashArray: proxy && currentFreshness(proxy) === 'stale' ? '4 3' : undefined, smoothFactor: 0, className: 'live-province-shape' }
  }, [proxies])
  const stationLayer = useMemo(() => clusters.map(group => {
    const first = group[0]
    if (group.length === 1) return <StationMarker key={first.location.id} location={first.location} selected={first.location.id === selected} onHover={enter} onLeave={leave} onPin={pin} />
    const selectedGroup = group.some(item => item.location.id === selected)
    const icon = divIcon({ className: 'live-marker-wrapper', iconSize: [42, 42], iconAnchor: [21, 21], html: `<span class="live-marker live-cluster ${selectedGroup ? 'live-marker-selected' : ''}">${group.length}</span>` })
    return <Marker key={group.map(p => p.location.id).join('|')} position={first.position} icon={icon} keyboard autoPanOnFocus={false} title={`${group.length} địa điểm riêng biệt`} bubblingMouseEvents={false}
      eventHandlers={{ click: () => { dismiss(); map.fitBounds(latLngBounds(group.map(p => p.position)), { maxZoom: Math.min(18, zoom + 2), padding: [60, 60] }) } }}>
      <Tooltip direction="top" offset={[0, -23]} className="live-cluster-tooltip" opacity={1}><strong>Có {group.length} địa điểm</strong><span>Nhấn để phóng to và chọn địa điểm</span></Tooltip>
      <Popup minWidth={240} maxWidth={320} className="live-cluster-popup"><div className="live-cluster-list"><strong>Có {group.length} địa điểm</strong>{group.map(({ location: item }) => <button key={item.id} className="live-cluster-location" onClick={() => { pin(item.id); map.closePopup() }}>{item.display_name}<br /><small>{sourceLabels[item.source]} · AQI {displayValue(item.overall_aqi)}</small></button>)}</div></Popup>
    </Marker>
  }), [clusters, selected, enter, leave, pin, dismiss, map, zoom])
  return <>
    {emissionCenter && emissionRadius && <Circle center={emissionCenter} radius={emissionRadius * 1000} pathOptions={{ color: '#7a4bb7', weight: 1.5, dashArray: '5 5', fillOpacity: 0.04 }} />}
    {emissionSources.map(source => <Marker key={`${source.source_id}/${source.sector}`} position={[source.latitude, source.longitude]}
      icon={emissionSourceIcon} bubblingMouseEvents={false}>
      <Popup><div className="max-w-64 text-xs"><strong>{sourceName(source.source_id, false, source.subsector, source.province_name)}</strong><p className="mt-1">{emissionSectorLabel(source.sector)} · {emissionSubsectorLabel(source.subsector)}</p>{source.distance_km != null && <p>Khoảng cách: {source.distance_km} km</p>}<p>Năm ghi nhận vị trí: {source.location_recorded_from_year}</p>{source.quantity != null && source.unit ? <p>Phát thải {source.quantity.toLocaleString('vi-VN')} {source.unit}</p> : <p>Chưa có đơn vị</p>}</div></Popup>
    </Marker>)}
    {geography && <ProvinceBoundaryLayer stopClickPropagation data={geography} selectedProvinceCode={province} metric="aqi" metricUnit="" colorScale={null} layerVisible metricsByProvince={provinces}
      styleForProvince={provinceStyle} onProvinceHover={hoverProvince} onProvinceLeave={leave} onProvinceSelect={selectProvince} />}
    {stationLayer}{active && preview && <StationPreview pointerAnchor={hovered ? hoverAnchor : pinnedAnchor} followPointer={!!hovered && !!hoverAnchor} provinceName={provinceInfo?.provinceName} location={preview} onEnter={keep} onLeave={leave} onClose={dismiss} />}
    {active && !preview && provinceInfo && <LivePreviewCard pointerAnchor={hovered ? hoverAnchor : pinnedAnchor} followPointer={!!hovered && !!hoverAnchor}
      label={`Thông tin ${provinceInfo.provinceName}`} className="live-province-empty" onEnter={keep} onLeave={leave}>
      <div className="live-preview-heading"><strong>{provinceInfo.provinceName}</strong><button aria-label="Đóng thông tin trên bản đồ" onClick={dismiss}>×</button></div><p>Chưa có dữ liệu đại diện địa phương trong bộ lọc hiện tại.</p>
      <a className="live-preview-history" href={historyNavigation.province(provinceInfo.provinceCode)}>Xem lịch sử →</a>
    </LivePreviewCard>}
  </>
}

export const LiveMap = memo(function LiveMap({ publicLayout = false, fullscreen = false, onToggleFullscreen, controlsRef, showGuidance = false, active, locations, province, selected, onSelect, onProvince, onClearProvince, emissionSources = [], emissionCenter, emissionRadius }: { publicLayout?: boolean; fullscreen?: boolean; onToggleFullscreen?: () => void; controlsRef?: Ref<LiveMapControls>; showGuidance?: boolean; active: boolean; locations: LiveLocation[]; province: string; selected: string | null; onSelect: (id: string) => void; onProvince: (code: string) => void; onClearProvince: () => void; emissionSources?: ClimateTraceSource[]; emissionCenter?: [number, number]; emissionRadius?: number }) {
  const [geography, setGeography] = useState<ProvinceFeatureCollection | null>(null)
  const [error, setError] = useState(false)
  const [inspection, setInspection] = useState<AqiInspection>(null)
  const band = liveAqiColor(inspection?.aqi)
  const guidance = band ? AQI_GUIDANCE[LIVE_AQI_BANDS.indexOf(band)] : null
  useEffect(() => { let active = true; loadVietnamProvinceMapData().then(data => { if (active) setGeography(data) }, () => { if (active) setError(true) }); return () => { active = false } }, [])
  return <MapFrame className="live-map-panel" aria-label="Bản đồ địa điểm quan trắc">
    {publicLayout && !fullscreen && <header className="monitor-map-heading"><h2>Bản đồ chất lượng không khí</h2></header>}
    {onToggleFullscreen && <Button className="live-map-expand" data-fullscreen-toggle aria-label={fullscreen ? 'Thoát bản đồ toàn màn hình' : 'Mở bản đồ toàn màn hình'}
      title={fullscreen ? 'Thoát bản đồ toàn màn hình' : 'Mở bản đồ toàn màn hình'} aria-pressed={fullscreen} onClick={onToggleFullscreen}>
      <DashboardIcon name={fullscreen ? 'collapse' : 'expand'} /><span>{fullscreen ? 'Thu nhỏ' : 'Toàn màn hình'}</span>
    </Button>}
    {error && <p role="alert" className="absolute top-2 left-12 z-[500] rounded bg-surface p-2 text-xs text-danger">Chưa tải được ranh giới tỉnh.</p>}
    <div className="live-map-canvas">
    <MapContainer center={VIETNAM_MAP_CENTER} maxBounds={VIETNAM_MAP_BOUNDS} maxBoundsViscosity={1} zoom={5.35} minZoom={VIETNAM_MIN_ZOOM} zoomSnap={0.25} zoomDelta={0.5} bounceAtZoomLimits={false} maxZoom={19} zoomControl={false} scrollWheelZoom="center" attributionControl={false} className="live-map vietnam-basemap live-province-map">
      <ZoomControl zoomInTitle="Phóng to" zoomOutTitle="Thu nhỏ" />
      <MapSizeSync />
      <MapBackgroundReset onReset={onClearProvince} />
      <WorldBasemap tone="neutral" /><AttributionControl position={fullscreen ? 'bottomleft' : 'bottomright'} prefix={false} />
      <Pane name="province-selection" className="pointer-events-none z-[450]" />
      <LiveMarkers controlsRef={controlsRef} onInspect={setInspection} active={active} geography={geography} province={province} onProvince={onProvince} onClearProvince={onClearProvince} locations={locations} selected={selected} onSelect={onSelect} emissionSources={emissionSources} emissionCenter={emissionCenter} emissionRadius={emissionRadius} />
    </MapContainer>
    {showGuidance && (!publicLayout || inspection) && <aside className="live-aqi-guidance" aria-label="Ý nghĩa mức AQI tại địa điểm">
      <span className="live-aqi-guidance-swatch" style={{ backgroundColor: band?.background ?? MISSING_AQI_COLOR.background }} aria-hidden="true" />
      <div><strong>{inspection?.name ? `${inspection.name} · ` : ''}{band ? `AQI ${displayValue(inspection?.aqi)} · ${band.label}` : inspection ? 'Chưa có dữ liệu AQI' : 'Ý nghĩa chỉ số AQI'}</strong>
        <p>{guidance ?? (inspection ? 'Địa điểm này chưa có giá trị AQI để xác định mức ảnh hưởng sức khỏe.' : 'Di chuột hoặc chọn tỉnh, trạm trên bản đồ để xem mức chất lượng không khí và khuyến nghị sức khỏe.')}</p>
      </div>
    </aside>}
    </div>
    <div className="live-map-legend">
      <div className="live-source-legend"><span><i className="legend-province" /> Điểm đại diện · API Ninjas</span><span><i className="legend-station" /> Trạm · WAQI</span><span><i style={{ background: PROXY_NO_DATA }} />Chưa có dữ liệu</span><span>Viền đứt: dữ liệu cũ</span></div>
      {<div className="live-aqi-legend" role="group" aria-label="Thang màu AQI chung"><span className="font-medium">AQI</span>{LIVE_AQI_BANDS.map(band => <span key={band.range}><i style={{ backgroundColor: band.background }} />{band.range} {band.label}</span>)}<details className="live-map-info"><summary>Về dữ liệu</summary><p>Màu thể hiện các khoảng AQI; số liệu và cách tính tùy nguồn. AQI API Ninjas là giá trị tại điểm đại diện địa phương. Cụm trạm hiển thị số địa điểm; — là chưa có dữ liệu.</p></details></div>}
    </div>
  </MapFrame>
})
