import { useEffect, useState } from 'react'
import { loadAQICalendar, type AQICalendar } from '../api/goldApi'
import { aqiLevel, getMapColorScale } from '../../geography/mapColorScale'
import type { DashboardMetadata } from '../types'

export function AQICalendarHeatmap({ code, metadata, onDaySelect }: { code: string; metadata: DashboardMetadata; onDaySelect: (date: string) => void }) {
  const [state, setState] = useState<{ key: string; data?: AQICalendar; error?: string }>()
  const [retry, setRetry] = useState(0)
  const [method, setMethod] = useState<'reference' | 'model' | null>(null)
  const selectedMethod = metadata.source === 'cams' ? (method ?? 'model') : 'reference'
  const params = new URLSearchParams({ months: '12' })
  if (metadata.publishedTimelineId) params.set('timeline_id', metadata.publishedTimelineId)
  if (metadata.compatibilityId) params.set('compatibility_id', metadata.compatibilityId)
  if (metadata.source) params.set('source', metadata.source)
  if (selectedMethod !== 'reference') params.set('method_version', 'cams-model-aqi-trapezoidal-v2')
  const query = params.toString(), key = `${code}?${query}`
  useEffect(() => {
    const controller = new AbortController()
    loadAQICalendar(code, new URLSearchParams(query), controller.signal)
      .then(data => { if (!controller.signal.aborted) setState({ key, data }) })
      .catch((error: Error) => { if (!controller.signal.aborted) setState({ key, error: error.message }) })
    return () => controller.abort()
  }, [code, query, key, retry])
  const data = state?.key === key ? state.data : undefined
  const error = state?.key === key ? state.error : undefined
  const groups = new Map<string, AQICalendar['rows']>()
  for (const day of data?.rows ?? []) {
    const month = day.date.slice(0, 7)
    if (!groups.has(month)) groups.set(month, [])
    groups.get(month)!.push(day)
  }
  const scale = getMapColorScale('aqi')!
  return <section className="mt-4 rounded-card border border-border bg-surface p-4" aria-label="Lịch AQI 12 tháng">
    <h2 className="font-semibold text-heading">Lịch AQI · 12 tháng</h2>
    {metadata.source === 'cams' && <label className="my-2 block text-sm">Phương pháp AQI <select className="filter-select" value={selectedMethod} onChange={e => setMethod(e.target.value as 'reference' | 'model')}><option value="reference">VN_AQI tham chiếu</option><option value="model">CAMS EAC4 · AQI mô hình 6 chất</option></select></label>}
    {selectedMethod !== 'reference' && <p className="text-xs text-muted">Model-estimated AQI based on CAMS EAC4 · PM2.5, PM10, CO, NO2, SO2, O3; các khí giữ mức model level 60 · trung bình giờ ước tính hình thang; không phải quan trắc trạm.</p>}
    <p className="my-2 text-xs text-muted">Daily AQI đã công bố · Asia/Ho_Chi_Minh{data ? ` · ${data.valid_days}/${data.rows.length} ngày có AQI hợp lệ` : ''}</p>
    {error ? <p role="alert">{error} <button className="text-accent underline" onClick={() => setRetry(v => v + 1)}>Thử lại</button></p> : !data ? <p role="status">Đang đọc lịch Gold…</p> : <>
      {data.valid_days === 0 && <p className="mb-3 text-sm text-muted">Chưa có daily AQI đủ điều kiện trong khoảng này. Các ngày thiếu được giữ nguyên.</p>}
      <div className="aqi-calendar-grid">{[...groups].map(([month, days]) => <div key={month} className="min-w-0">
        <h3 className="mb-2 text-sm font-semibold">{month.slice(5)}/{month.slice(0, 4)}</h3>
        <div className="grid grid-cols-7 gap-1 text-center text-xs">
          {['T2','T3','T4','T5','T6','T7','CN'].map(d => <span key={d} className="text-muted">{d}</span>)}
          {Array.from({ length: (new Date(`${month}-01T00:00:00Z`).getUTCDay() + 6) % 7 }, (_, i) => <span key={`blank-${i}`} />)}
          {days.map(day => {
            const level = aqiLevel(day.aqi)
            const label = `${day.date} · AQI ${day.aqi ?? '—'} · ${level?.label ?? 'Chưa có dữ liệu'} · ${day.source ?? '—'} · ${day.method_version ?? 'Chưa có phương pháp'} · ${day.aqi_origin ?? '—'} · ${day.quality_status ?? '—'} · ${day.missing_reason ?? ''}`
            return <button key={day.date} title={label} aria-label={label} className={`aqi-history-day ${level ? '' : 'aqi-missing'}`} style={level ? { backgroundColor: level.color, color: level.foreground } : undefined} onClick={() => onDaySelect(day.date)}>{Number(day.date.slice(8))}</button>
          })}
        </div>
      </div>)}</div>
    </>}
    {data && <p className="mt-4 text-xs text-muted">{scale.labels.map(label => `${label}: ${data.rows.filter(day => aqiLevel(day.aqi)?.label === label).length} ngày`).join(' · ')}</p>}
    <div className="mt-4 flex flex-wrap gap-3 text-xs">{scale.labels.map((label, i) => <span key={label}><i className="mr-1 inline-block size-3 rounded-sm" style={{ backgroundColor: scale.colors[i] }} />{label} {scale.ranges[i]}</span>)}<span><i className="aqi-missing mr-1 inline-block size-3" />Thiếu dữ liệu</span></div>
  </section>
}
