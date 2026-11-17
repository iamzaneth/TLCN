import { aqiBand, MISSING_AQI_COLOR } from '../../shared/aqiPalette'
import { useWorkspaceSearch } from '../../services/workspaceActivity'
import { useEffect, useState } from 'react'
import { liveRead } from '../live/transport'
import type { LiveDetail } from '../live/types'
import { localTime } from '../live/model'
import { num } from './formatting'
import { expertNavigation } from './navigation'
/** Representative points retain their provider identity; no WAQI name matching. */
export function ExpertPointDetail() {
  const search = useWorkspaceSearch()
  const params = new URLSearchParams(search), id = params.get('location_id') ?? '', name = params.get('name') ?? 'Điểm đại diện'
  const [detail, setDetail] = useState<LiveDetail | null>(null), [error, setError] = useState(''), [attempt, setAttempt] = useState(0)
  useEffect(() => { if (!id) return; const c = new AbortController(); liveRead<LiveDetail>(`live/locations/${encodeURIComponent(id)}`, c.signal).then(d => { if (d.source !== 'api_ninjas') throw new Error('Provider mismatch'); if (!c.signal.aborted) setDetail(d) }).catch(() => { if (!c.signal.aborted) setError('Chưa tải được điểm đại diện.') }); return () => c.abort() }, [id, attempt])
  const color = aqiBand(detail?.overall_aqi) ?? MISSING_AQI_COLOR
  return <main className="ex-analysis"><section className="ex-panel"><p className="ex-eyebrow">API NINJAS · ĐIỂM ĐẠI DIỆN</p><h2>{detail?.display_name ?? name}</h2><p className="ex-note">Giá trị tại điểm đại diện; không phải quan trắc trạm hoặc trung bình toàn tỉnh.</p>{error && <p role="alert">{error} <button onClick={() => { setError(''); setAttempt(n => n + 1) }}>Thử lại điểm đại diện</button></p>}{!id && <p>Liên kết chưa có mã địa điểm. Chọn lại điểm trong Live.</p>}{id && !detail && !error && <p role="status">Đang tải địa điểm…</p>}{detail && <><dl><dt>Vị trí</dt><dd>{detail.latitude}, {detail.longitude} · {detail.province_name ?? 'Chưa gán tỉnh'}</dd><dt>AQI nguồn</dt><dd><strong className="rounded px-2 py-1" style={{ backgroundColor: color.background, color: color.foreground }}>{num(detail.overall_aqi)}</strong> · {detail.aqi_scheme}</dd><dt>Quan trắc</dt><dd>{localTime(detail.observed_at_utc)}</dd><dt>Thu thập</dt><dd>{localTime(detail.collected_at_utc)}</dd><dt>Độ mới</dt><dd>{detail.freshness.status} · cơ sở: {detail.freshness.basis}</dd></dl><div className="ex-scroll"><table><caption>Đại lượng theo hợp đồng nguồn</caption><thead><tr><th>Chất</th><th>AQI nguồn</th><th>Nồng độ</th><th>Đơn vị nguồn</th></tr></thead><tbody>{detail.measurements.map(m => <tr key={m.pollutant}><th>{m.pollutant}</th><td>{num(m.aqi)}</td><td>{num(m.concentration_native)}</td><td>{m.native_unit ?? '—'}</td></tr>)}</tbody></table></div></>}
    <nav className="ex-workflow"><a href={expertNavigation('live', search)}>← Về Live cùng tỉnh</a><a href={expertNavigation('history', search) + '&history_view=provider'}>Tra cứu lịch sử provider →</a></nav><p className="ex-note">Chọn chuỗi đã công bố trong lịch sử provider. API lịch sử hiện chưa cung cấp ánh xạ tự động từ mã Live sang mã chuỗi; không thay bằng dữ liệu CAMS.</p></section></main>
}
