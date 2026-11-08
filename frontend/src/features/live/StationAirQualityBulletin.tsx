import { useEffect, useMemo, useState } from 'react'
import { TrendChart } from '../analytics/TrendChart'
import { goldRead } from '../dashboard/api/goldApi'
import type { ChartPoint } from '../dashboard/types'
import { displayValue } from './model'
import { bulletinSummary } from './bulletin'
import type { LiveLocation } from './types'

type Station = { series_id: string; station_name: string; start: string; end: string }
type Catalog = { published_timeline_id: string; stations: Station[] }
type Pollutant = 'aqi' | 'pm25' | 'pm10' | 'o3' | 'no2' | 'so2' | 'co'
type Row = { hour_start_utc?: string; aqi_date_local?: string; provider_aqi: number | null; sub_index?: number | null; value?: number | null; pollutant: string }
type History = { rows: Row[]; next_cursor: string | null }
function dateOffset(days: number) {
  const date = new Date(Date.now() + 7 * 3600000 + days * 86400000)
  return `${date.getUTCFullYear()}-${String(date.getUTCMonth()+1).padStart(2,'0')}-${String(date.getUTCDate()).padStart(2,'0')}`
}
function normalize(value: string) { return value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim() }
const pollutantLabels: Record<Pollutant, string> = { aqi: 'AQI tổng', pm25: 'PM2.5', pm10: 'PM10', o3: 'O₃', no2: 'NO₂', so2: 'SO₂', co: 'CO' }

export function StationAirQualityBulletin({ location }: { location: LiveLocation }) {
  const [days, setDays] = useState<7 | 30>(7)
  const [pollutant, setPollutant] = useState<Pollutant>('aqi')
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [stationId, setStationId] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState<{ key: string; rows: Row[]; error?: string } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    goldRead('provider/history/stations', controller.signal).then(raw => {
      const result = raw as Catalog
      if (!Array.isArray(result.stations) || typeof result.published_timeline_id !== 'string') throw new Error()
      if (!controller.signal.aborted) {
        setCatalog(result)
        const name = normalize(location.display_name)
        setStationId(result.stations.find(item => normalize(item.station_name) === name)?.series_id ?? '')
      }
    }).catch(() => { if (!controller.signal.aborted) setCatalog({ published_timeline_id: '', stations: [] }) })
    return () => controller.abort()
  }, [location.display_name])
  const station = catalog?.stations.find(item => item.series_id === stationId)
  const end = dateOffset(0), start = dateOffset(1 - days), next = dateOffset(1)
  const key = `${catalog?.published_timeline_id}/${stationId}/${days}/${pollutant}/${start}/${end}`
  useEffect(() => {
    if (!station || !catalog?.published_timeline_id) return
    const controller = new AbortController()
    const query = new URLSearchParams({ source: 'waqi', series_id: station.series_id, timeline_id: catalog.published_timeline_id,
      resolution: 'daily', pollutant: pollutant === 'aqi' ? 'pm25' : pollutant, start: `${start}T00:00:00+07:00`, end: `${next}T00:00:00+07:00`, limit: '1000' })
    goldRead(`provider/history?${query}`, controller.signal).then(raw => {
      const result = raw as History
      if (!Array.isArray(result.rows)) throw new Error()
      if (!controller.signal.aborted) setState({ key, rows: result.rows })
    }).catch(() => { if (!controller.signal.aborted) setState({ key, rows: [], error: 'Chưa tải được lịch sử WAQI đã công bố.' }) })
    return () => controller.abort()
  }, [station, catalog?.published_timeline_id, key, start, next, pollutant, attempt])
  const points = useMemo<ChartPoint[]>(() => (state?.key === key ? state.rows : []).flatMap(row => {
    const value = pollutant === 'aqi' ? row.provider_aqi : row.sub_index
    const day = row.aqi_date_local?.slice(0,10)
    return typeof value === 'number' && Number.isFinite(value) && day ? [{ timestamp: day, label: day, value }] : []
  }).sort((a,b) => a.timestamp.localeCompare(b.timestamp)).map((point,index,all) => ({ ...point, breakBefore: index > 0 && Date.parse(`${point.timestamp}T00:00:00Z`) - Date.parse(`${all[index-1].timestamp}T00:00:00Z`) > 86400000 })), [state,key,pollutant])
  const summary = bulletinSummary(points.map(point => ({ timestamp: point.timestamp!, value: point.value })))
  return <section className="mt-4 rounded-lg border border-border p-3" aria-labelledby="station-bulletin-title">
    <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold text-accent">LỊCH SỬ · WAQI</p><h3 id="station-bulletin-title" className="font-semibold text-heading">Bản tin chất lượng không khí</h3></div><div className="flex flex-wrap gap-2 text-xs"><label>Chỉ số<select className="ml-2 rounded border border-border bg-surface p-2" value={pollutant} onChange={event => setPollutant(event.target.value as Pollutant)}>{Object.entries(pollutantLabels).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></label><label>Phạm vi<select className="ml-2 rounded border border-border bg-surface p-2" value={days} onChange={event => setDays(Number(event.target.value) as 7 | 30)}><option value={7}>7 ngày lịch</option><option value={30}>30 ngày lịch</option></select></label></div></div>
    {!catalog && <p role="status" className="mt-2 text-xs text-muted">Đang tải lịch sử trạm…</p>}
    {catalog && !station && (catalog.stations.length ? <><p role="status" className="mt-2 text-xs text-muted">Không tìm thấy trạm cùng tên. Bạn có thể chọn chuỗi lịch sử của trạm phù hợp.</p><label className="mt-2 block text-xs">Trạm<select className="ml-2 max-w-full rounded border border-border bg-surface p-2" value={stationId} onChange={event => setStationId(event.target.value)}><option value="">Chọn trạm</option>{catalog.stations.map(item => <option key={item.series_id} value={item.series_id}>{item.station_name} · {item.start}–{item.end}</option>)}</select></label></> : <p role="status" className="mt-2 text-xs text-muted">Chưa có dữ liệu lịch sử WAQI cho trạm này.</p>)}
    {state?.key === key && state.error && <p role="alert" className="mt-2 text-xs text-danger">{state.error} <button className="text-accent underline" onClick={() => setAttempt(value => value + 1)}>Thử lại</button></p>}
    {station && state?.key !== key && <p role="status" className="mt-2 text-xs text-muted">Đang tải bản tin…</p>}
    {station && state?.key === key && !state.error && <>
      {points.length > 0 ? <>
        <p className="mt-2 text-xs text-muted">{pollutantLabels[pollutant]} WAQI · {points.length} ngày có dữ liệu trong {days} ngày gần đây ({summary.firstDay}–{summary.lastDay}).</p>
        <TrendChart compact dataReady loading={false} title={`Bản tin ${pollutantLabels[pollutant]} WAQI · ${location.display_name}`} description="Chỉ số WAQI theo ngày" points={points} resolution="daily" metricLabel={`${pollutantLabels[pollutant]} ${pollutant === 'aqi' ? 'AQI' : 'IAQI'}`} unit={pollutant === 'aqi' ? 'AQI' : 'IAQI'} fileName={`ban-tin-waqi-${station.series_id}-${pollutant}-${days}d`} />
        <p className="mt-2 text-xs font-medium">Trung bình {displayValue(summary.mean)} · thấp nhất {displayValue(summary.minimum)} · cao nhất {displayValue(summary.maximum)}</p><p className="mt-1 text-xs text-secondary">{summary.trend}</p>
      </> : <p role="status" className="mt-2 text-xs text-muted">Không có dữ liệu AQI WAQI trong {days} ngày gần đây.</p>}
    </>}
  </section>
}
