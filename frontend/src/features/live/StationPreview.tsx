import { useContext } from 'react'
import { HistoryNavigation } from './historyNavigation'
import { locationHeading, locationLabel, proxyCityLabel } from './locationLabels'
import { LivePreviewCard, type PreviewPointer } from './LivePreviewCard'
import { displayValue } from './model'
import { SourceAge } from './SourceAge'
import { liveAqiColor, MISSING_AQI_COLOR } from './aqiColors'
import type { LiveLocation } from './types'

const pollutants: Record<string, string> = { pm25: 'PM2.5', pm10: 'PM10', co: 'CO', no2: 'NO₂', so2: 'SO₂', o3: 'O₃' }

/** Public snapshot fields only. Opening this card never starts a request. */
export function StationPreview({ neutral = false, location, onEnter, onLeave, onClose, provinceName, pointerAnchor, followPointer }: {
  neutral?: boolean; pointerAnchor?: PreviewPointer | null; followPointer?: boolean; provinceName?: string; location: LiveLocation; onEnter: () => void; onLeave: () => void; onClose: () => void
}) {
  const historyNavigation = useContext(HistoryNavigation)
  const waqi = location.source === 'waqi'
  const colors = neutral ? { background: '#d8eaf2', foreground: '#234d62' } : liveAqiColor(location.overall_aqi) ?? MISSING_AQI_COLOR
  const measurements = (location.measurements ?? []).filter(m => m.aqi !== null || m.concentration_native !== null)
  return <LivePreviewCard label={`Thông tin ${locationLabel(location)}`} locationId={location.id}
    anchor={location.latitude !== null && location.longitude !== null ? [location.latitude, location.longitude] : undefined}
    pointerAnchor={pointerAnchor} followPointer={followPointer} onEnter={onEnter} onLeave={onLeave}>
    <div className="live-preview-heading"><div><strong>{provinceName ?? locationHeading(location)}</strong>{waqi && <p className="live-station-address">{location.display_name}</p>}<small>{waqi ? 'WAQI' : `Điểm đại diện: ${proxyCityLabel(location)} · API Ninjas`}</small></div><button aria-label="Đóng thông tin trên bản đồ" onClick={onClose}>×</button></div>
    <div className="live-preview-aqi"><span>AQI</span><b style={{ backgroundColor: colors.background, color: colors.foreground }}>{displayValue(location.overall_aqi)}</b><SourceAge location={location} quality /></div>
    {measurements.length > 0 ? <div className="live-preview-pollutants" aria-label={waqi ? 'Chỉ số IAQI' : 'Chỉ số và nồng độ'}>{measurements.map(m => <div key={m.pollutant}><span>{pollutants[m.pollutant] ?? m.pollutant.toUpperCase()} <small>{waqi ? 'IAQI' : 'AQI'}</small></span><b>{displayValue(m.aqi)}</b>{!waqi && m.concentration_native !== null && <small className="live-preview-concentration">{displayValue(m.concentration_native)} {m.native_unit ?? 'chưa rõ đơn vị'}</small>}</div>)}</div> : <p className="live-preview-dominant">Chưa có chỉ số từng chất.</p>}
    {historyNavigation.preferStation && waqi ? <a className="live-preview-history" href={historyNavigation.station(location)}>Xem lịch sử trạm →</a> : (provinceName && location.province_code) ? <a className="live-preview-history" href={historyNavigation.province(location.province_code)}>Xem lịch sử →</a>
      : waqi && <a className="live-preview-history" href={historyNavigation.station(location)}>Xem lịch sử →</a>}
  </LivePreviewCard>
}
