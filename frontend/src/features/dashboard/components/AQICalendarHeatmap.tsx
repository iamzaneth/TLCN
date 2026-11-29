import { useEffect, useState } from 'react'
import { loadAQICalendar, type AQICalendar } from '../api/goldApi'
import { aqiLevel, getMapColorScale } from '../../geography/mapColorScale'
import type { DashboardMetadata } from '../types'
import { aqiOriginLabel, missingReasonLabel, qualityLabel, sourceLabel } from '../../../utils/labels'
import { formatDate } from '../../../utils/dates'

export function AQICalendarHeatmap({ code, metadata, onDaySelect }: { code: string; metadata: DashboardMetadata; onDaySelect: (date: string) => void }) {
  const [state, setState] = useState<{ key: string; data?: AQICalendar; error?: string }>()
  const [retry, setRetry] = useState(0)
  const [method, setMethod] = useState<'reference' | 'model' | null>(null)
  const [year, setYear] = useState<number | null>(null)
  const latestYear = Number((metadata.snapshotDate ?? metadata.end).slice(0, 4))
  const selectedYear = year ?? latestYear
  const firstYear = Number((metadata.observationStart ?? metadata.start).slice(0, 4))
  const years = metadata.availableYears?.length
    ? [...metadata.availableYears].sort((a, b) => b - a)
    : Array.from({ length: Math.max(1, latestYear - firstYear + 1) }, (_, index) => latestYear - index)
  if (!years.includes(selectedYear)) years.unshift(selectedYear)
  const selectedMethod = metadata.source === 'cams' ? (method ?? 'model') : 'reference'
  const params = new URLSearchParams({ months: '12', end: `${selectedYear}-12-31` })
  if (metadata.publishedTimelineId) params.set('timeline_id', metadata.publishedTimelineId)
  if (metadata.compatibilityId) params.set('compatibility_id', metadata.compatibilityId)
  if (metadata.source) params.set('source', metadata.source)
  if (selectedMethod !== 'reference') params.set('method_version', 'cams-model-aqi-trapezoidal-v2')
  const query = params.toString(), key = `${code}?${query}`
  useEffect(() => {
    const controller = new AbortController()
    loadAQICalendar(code, new URLSearchParams(query), controller.signal)
      .then(data => { if (!controller.signal.aborted) setState({ key, data }) })
      .catch(() => { if (!controller.signal.aborted) setState({ key, error: 'Chưa tải được lịch AQI. Vui lòng thử lại.' }) })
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
  return <section className="mt-4 rounded-card border border-border bg-surface p-4" aria-label={`Lịch AQI năm ${selectedYear}`}>
    <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold text-heading">Lịch AQI · năm {selectedYear}</h2><label className="text-sm">Chọn năm <select className="filter-select ml-2" value={selectedYear} onChange={event => setYear(Number(event.target.value))}>{years.map(option => <option key={option} value={option}>{option}</option>)}</select></label></div>
    {metadata.source === 'cams' && <label className="my-2 block text-sm">Phương pháp AQI <select className="filter-select" value={selectedMethod} onChange={e => setMethod(e.target.value as 'reference' | 'model')}><option value="reference">AQI Việt Nam · tham chiếu</option><option value="model">AQI ước tính từ mô hình CAMS</option></select></label>}
    {selectedMethod !== 'reference' && <p className="text-xs text-muted">AQI ước tính từ mô hình CAMS EAC4 với sáu chất ô nhiễm, không phải số đo trực tiếp từ trạm quan trắc.</p>}
    <p className="my-2 text-xs text-muted">AQI theo ngày · giờ Việt Nam (UTC+7){data ? ` · ${data.valid_days}/${data.rows.length} ngày có AQI hợp lệ` : ''}</p>
    {error ? <p role="alert">{error} <button className="text-accent underline" onClick={() => setRetry(v => v + 1)}>Thử lại</button></p> : !data ? <p role="status">Đang tải lịch AQI…</p> : <>
      {data.valid_days === 0 && <p className="mb-3 text-sm text-muted">Chưa có AQI ngày đủ điều kiện trong khoảng này. Các ngày thiếu được giữ nguyên.</p>}
      <div className="aqi-calendar-grid">{[...groups].map(([month, days]) => <div key={month} className="min-w-0">
        <h3 className="mb-2 text-sm font-semibold">{month.slice(5)}/{month.slice(0, 4)}</h3>
        <div className="grid grid-cols-7 gap-1 text-center text-xs">
          {['T2','T3','T4','T5','T6','T7','CN'].map(d => <span key={d} className="text-muted">{d}</span>)}
          {Array.from({ length: (new Date(`${month}-01T00:00:00Z`).getUTCDay() + 6) % 7 }, (_, i) => <span key={`blank-${i}`} />)}
          {days.map(day => {
            const level = aqiLevel(day.aqi)
            const label = [formatDate(day.date), `AQI ${day.aqi ?? '—'}`, level?.label ?? 'Chưa có dữ liệu', sourceLabel(day.source), aqiOriginLabel(day.aqi_origin, day.source), qualityLabel(day.quality_status), day.aqi == null ? missingReasonLabel(day.missing_reason) : null].filter(Boolean).join(' · ')
            return <button key={day.date} title={label} aria-label={label} className={`aqi-history-day ${level ? '' : 'aqi-missing'}`} style={level ? { backgroundColor: level.color, color: level.foreground } : undefined} onClick={() => onDaySelect(day.date)}>{Number(day.date.slice(8))}</button>
          })}
        </div>
      </div>)}</div>
    </>}
    {data && <p className="mt-4 text-xs text-muted">{scale.labels.map(label => `${label}: ${data.rows.filter(day => aqiLevel(day.aqi)?.label === label).length} ngày`).join(' · ')}</p>}
    <div className="mt-4 flex flex-wrap gap-3 text-xs">{scale.labels.map((label, i) => <span key={label}><i className="mr-1 inline-block size-3 rounded-sm" style={{ backgroundColor: scale.colors[i] }} />{label} {scale.ranges[i]}</span>)}<span><i className="aqi-missing mr-1 inline-block size-3" />Thiếu dữ liệu</span></div>
  </section>
}
