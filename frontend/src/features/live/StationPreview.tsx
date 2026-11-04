import { locationLabel, proxyCityLabel } from './locationLabels'
import { LivePreviewCard, type PreviewPointer } from './LivePreviewCard'
import { displayValue, localTime, sourceLabels } from './model'
import { RelativeTime, SourceAge } from './SourceAge'
import type { LiveLocation } from './types'

const pollutants: Record<string, string> = { pm25: 'PM2.5', pm10: 'PM10', co: 'CO', no2: 'NO₂', so2: 'SO₂', o3: 'O₃' }

/** Public snapshot fields only. Opening this card never starts a request. */
export function StationPreview({ location, onEnter, onLeave, onClose, onDetails, provinceName, pointerAnchor, followPointer }: {
  pointerAnchor?: PreviewPointer | null; followPointer?: boolean; provinceName?: string; location: LiveLocation; onEnter: () => void; onLeave: () => void; onClose: () => void; onDetails: () => void
}) {
  const waqi = location.source === 'waqi'
  const measurements = (location.measurements ?? []).filter(m => m.aqi !== null || m.concentration_native !== null)
  return <LivePreviewCard label={`Thông tin ${locationLabel(location)}`} locationId={location.id}
    anchor={location.latitude !== null && location.longitude !== null ? [location.latitude, location.longitude] : undefined}
    pointerAnchor={pointerAnchor} followPointer={followPointer} onEnter={onEnter} onLeave={onLeave}>
    <div className="live-preview-heading"><div><strong>{provinceName ?? locationLabel(location)}</strong><small>{provinceName ? `Điểm đại diện: ${proxyCityLabel(location)}` : location.province_name ?? location.declared_province_name ?? 'Chưa xác định tỉnh'} · {sourceLabels[location.source]}</small></div><button aria-label="Đóng thông tin trên bản đồ" onClick={onClose}>×</button></div>
    <div className="live-preview-aqi"><span>AQI nguồn báo cáo</span><b>{displayValue(location.overall_aqi)}</b><SourceAge location={location} quality /></div>
    {provinceName && <p className="live-preview-dominant">AQI tại điểm đại diện, không phải trung bình toàn tỉnh.</p>}
    {location.dominant_pollutant && <p className="live-preview-dominant">Chất chi phối: {pollutants[location.dominant_pollutant] ?? location.dominant_pollutant.toUpperCase()}</p>}
    {measurements.length > 0 ? <div className="live-preview-pollutants" aria-label={waqi ? 'Chỉ số IAQI' : 'Chỉ số và nồng độ'}>{measurements.map(m => <div key={m.pollutant}><span>{pollutants[m.pollutant] ?? m.pollutant.toUpperCase()} <small>{waqi ? 'IAQI' : 'AQI'}</small></span><b>{displayValue(m.aqi)}</b>{!waqi && m.concentration_native !== null && <small className="live-preview-concentration">{displayValue(m.concentration_native)} {m.native_unit ?? 'đơn vị chưa xác minh'}</small>}</div>)}</div> : <p className="live-preview-dominant">Chưa có chỉ số từng chất.</p>}
    <dl className="live-preview-times">{waqi ? <><dt>Quan trắc</dt><dd><RelativeTime timestamp={location.observed_at_utc} /><small>{localTime(location.observed_at_utc)}</small></dd></> : <><dt>Giờ snapshot</dt><dd>{localTime(location.scheduled_at_utc)}</dd></>}<dt>Thu thập</dt><dd><RelativeTime timestamp={location.collected_at_utc} /><small>{localTime(location.collected_at_utc)}</small></dd></dl>
    <div className="live-preview-footer"><small>Giờ Việt Nam · UTC+7</small><button onClick={onDetails}>Xem chi tiết →</button></div>
  </LivePreviewCard>
}
