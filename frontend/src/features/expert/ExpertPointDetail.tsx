import { PageHeader } from '../../components/ui/Workspace'
import { aqiBand, MISSING_AQI_COLOR } from '../../shared/aqiPalette'
import { useWorkspaceSearch } from '../../services/workspaceActivity'
import { useEffect, useState } from 'react'
import { liveRead } from '../live/transport'
import type { LiveDetail } from '../live/types'
import { localTime } from '../live/model'
import { num } from './formatting'
import { ExpertDataTable, type ExpertColumn } from './ExpertDataTable'
import { expertNavigation } from './navigation'
const measurementColumns: ExpertColumn<LiveDetail['measurements'][number]>[] = [
  { key: 'name', label: 'Chất', width: 130, rowHeader: true, value: m => m.pollutant },
  { key: 'aqi', label: 'AQI nguồn', width: 130, align: 'right', value: m => num(m.aqi) },
  { key: 'concentration', label: 'Nồng độ', width: 150, align: 'right', value: m => num(m.concentration_native) },
  { key: 'unit', label: 'Đơn vị nguồn', width: 160, value: m => m.native_unit ?? '—' },
]
/** Representative points retain their provider identity; no WAQI name matching. */
export function ExpertPointDetail() {
  const search = useWorkspaceSearch()
  const params = new URLSearchParams(search), id = params.get('location_id') ?? '', name = params.get('name') ?? 'Điểm đại diện'
  const [detail, setDetail] = useState<LiveDetail | null>(null), [error, setError] = useState(''), [attempt, setAttempt] = useState(0)
  useEffect(() => { if (!id) return; const c = new AbortController(); liveRead<LiveDetail>(`live/locations/${encodeURIComponent(id)}`, c.signal).then(d => { if (d.source !== 'api_ninjas') throw new Error('Provider mismatch'); if (!c.signal.aborted) setDetail(d) }).catch(() => { if (!c.signal.aborted) setError('Chưa tải được điểm đại diện.') }); return () => c.abort() }, [id, attempt])
  const color = aqiBand(detail?.overall_aqi) ?? MISSING_AQI_COLOR
  return <main className="ex-analysis"><PageHeader title={detail?.display_name ?? name} context="API Ninjas · Điểm đại diện" description="Giá trị tại điểm đại diện, không phải quan trắc trạm hoặc trung bình toàn tỉnh." /><section className="ex-panel">{error && <p role="alert">{error} <button onClick={() => { setError(''); setAttempt(n => n + 1) }}>Thử lại điểm đại diện</button></p>}{!id && <p>Liên kết chưa có mã địa điểm. Chọn lại điểm trong Live.</p>}{id && !detail && !error && <p role="status">Đang tải địa điểm…</p>}{detail && <><dl><dt>Vị trí</dt><dd>{detail.latitude}, {detail.longitude} · {detail.province_name ?? 'Chưa gán tỉnh'}</dd><dt>AQI nguồn</dt><dd><strong className="rounded px-2 py-1" style={{ backgroundColor: color.background, color: color.foreground }}>{num(detail.overall_aqi)}</strong> · {'label' in color ? color.label : 'Chưa có dữ liệu'} · {detail.aqi_scheme}</dd><dt>Quan trắc</dt><dd>{localTime(detail.observed_at_utc)}</dd><dt>Thu thập</dt><dd>{localTime(detail.collected_at_utc)}</dd><dt>Độ mới</dt><dd>{detail.freshness.status} · cơ sở: {detail.freshness.basis}</dd></dl><ExpertDataTable columns={measurementColumns} rows={detail.measurements} rowKey={m => m.pollutant} caption="Đại lượng theo hợp đồng nguồn · AQI và nồng độ được giữ riêng" /></>}
    <nav className="ex-workflow"><a href={expertNavigation('live', search)}>← Về Live cùng tỉnh</a><a href={expertNavigation('history', search) + '&history_view=provider'}>Tra cứu lịch sử provider →</a></nav><p className="ex-note">Chọn chuỗi đã công bố trong lịch sử provider. API lịch sử hiện chưa cung cấp ánh xạ tự động từ mã Live sang mã chuỗi; không thay bằng dữ liệu CAMS.</p></section></main>
}
