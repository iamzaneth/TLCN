import { useEffect, useMemo, useState } from 'react'
import { TrendChart } from '../features/analytics/TrendChart'
import { goldRead } from '../features/dashboard/api/goldApi'
import type { ChartPoint } from '../features/dashboard/types'
import { displayValue } from '../features/live/model'
import { normalizeLocationSearch } from '../features/live/locationLabels'

type Pollutant = 'aqi' | 'pm25' | 'pm10' | 'o3' | 'no2' | 'so2' | 'co'
type Station = { station_id: string; station_name: string; location_label: string; source_station_key: string; first_date: string; last_date: string; observed_days: number }
type Row = { observation_date: string; pollutant: Pollutant; provider_aqi: number | null; aqi_origin: string; aqi_scheme: string; quality_status: string; missing_reason: string | null }
type Catalog = { release_id: string; stations: Station[] }
type History = { release_id: string; rows: Row[] }
type SyncedStation = { series_id: string; location_id: string; station_name: string; start: string; end: string }
type SyncedCatalog = { published_timeline_id: string; stations: SyncedStation[] }
type SyncedRow = { series_id: string; location_id: string; hour_start_utc: string; observation_time: string | null; pollutant: string; value: number | null; provider_aqi: number | null; unit: string; quality_status: string; missing_reason: string | null }
type SyncedHistory = { published_timeline_id: string; rows: SyncedRow[]; next_cursor: string | null }
const labels: Record<Pollutant, string> = { aqi: 'AQI tổng', pm25: 'PM2.5', pm10: 'PM10', o3: 'O₃', no2: 'NO₂', so2: 'SO₂', co: 'CO' }
function distance(a: string, b: string) { return (Date.parse(`${b.slice(0, 10)}T00:00:00Z`) - Date.parse(`${a.slice(0, 10)}T00:00:00Z`)) / 86400000 }
function dateOffset(days: number) {
  const value = new Date(Date.now() + 7 * 3600000 + days * 86400000)
  return `${value.getUTCFullYear()}-${String(value.getUTCMonth() + 1).padStart(2, '0')}-${String(value.getUTCDate()).padStart(2, '0')}`
}
function dateOffsetFrom(day: string, days: number) {
  const value = new Date(Date.parse(`${day}T00:00:00Z`) + days * 86400000)
  return `${value.getUTCFullYear()}-${String(value.getUTCMonth() + 1).padStart(2, '0')}-${String(value.getUTCDate()).padStart(2, '0')}`
}
function stationMatch(stations: Station[], sourceKey: string, name: string) {
  const source = normalizeLocationSearch(sourceKey.replace(/\.csv$/i, ''))
  const wanted = normalizeLocationSearch(name)
  return stations.map(station => {
    const key = normalizeLocationSearch(station.source_station_key.replace(/\.csv$/i, ''))
    const stationName = normalizeLocationSearch(station.station_name)
    const location = normalizeLocationSearch(station.location_label)
    let score = source && key === source ? 100 : 0
    if (wanted && stationName === wanted) score = Math.max(score, 90)
    if (wanted && (stationName.includes(wanted) || wanted.includes(stationName))) score = Math.max(score, 70)
    if (wanted && location && (location.includes(wanted) || wanted.includes(location))) score = Math.max(score, 50)
    return { station, score }
  }).filter(item => item.score > 0).sort((a, b) => b.score - a.score)[0]?.station ?? null
}
function chartPoints(rows: Row[]): ChartPoint[] {
  const values = rows.flatMap(row => typeof row.provider_aqi === 'number' && Number.isFinite(row.provider_aqi)
    ? [{ date: String(row.observation_date).slice(0, 10), value: row.provider_aqi }] : []).sort((a, b) => a.date.localeCompare(b.date))
  return values.map((point, index) => ({ label: point.date, timestamp: point.date, value: point.value,
    breakBefore: index > 0 && distance(values[index - 1].date, point.date) > 1 }))
}
function syncedMatch(stations: SyncedStation[], name: string) {
  const wanted = normalizeLocationSearch(name)
  if (!wanted) return null
  return stations.map(station => {
    const candidate = normalizeLocationSearch(station.station_name)
    const score = candidate === wanted ? 100 : candidate.includes(wanted) || wanted.includes(candidate) ? 70 : 0
    return { station, score }
  }).filter(item => item.score > 0).sort((a, b) => b.score - a.score)[0]?.station ?? null
}
function syncedPoints(rows: SyncedRow[], pollutant: Pollutant) {
  const values = rows.flatMap(row => {
    const time = String(row.hour_start_utc)
    const value = pollutant === 'aqi' ? row.provider_aqi : row.value
    return typeof value === 'number' && Number.isFinite(value) ? [{ time, value }] : []
  }).sort((a, b) => a.time.localeCompare(b.time))
  return values.map((point, index) => {
    const date = new Date(point.time)
    const gap = index > 0 ? Date.parse(point.time) - Date.parse(values[index - 1].time) > 3600000 : false
    return { label: date.toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit' }), timestamp: point.time, value: point.value, breakBefore: gap }
  })
}
async function loadSyncedHistory(params: URLSearchParams, signal: AbortSignal): Promise<SyncedHistory> {
  const rows: SyncedRow[] = []
  let cursor: string | null = null
  for (let page = 0; page < 32; page++) {
    const query = new URLSearchParams(params)
    if (cursor) query.set('cursor', cursor)
    const result = await goldRead(`provider/history?${query}`, signal) as SyncedHistory
    if (!Array.isArray(result.rows) || typeof result.published_timeline_id !== 'string') throw new Error('Invalid provider history')
    rows.push(...result.rows)
    cursor = result.next_cursor
    if (!cursor) return { published_timeline_id: result.published_timeline_id, rows, next_cursor: null }
  }
  throw new Error('Provider history range is too large')
}

export default function StationDetail({ role }: { role: string }) {
  const params = new URLSearchParams(window.location.search)
  const sourceKey = params.get('source_key') ?? ''
  const liveName = params.get('name') ?? ''
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [catalogError, setCatalogError] = useState('')
  const [manualStationId, setManualStationId] = useState('')
  const [pollutant, setPollutant] = useState<Pollutant>('aqi')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [history, setHistory] = useState<{ key: string; data: History } | null>(null)
  const [historyError, setHistoryError] = useState<{ key: string; message: string } | null>(null)
  const [syncedCatalog, setSyncedCatalog] = useState<SyncedCatalog | null>(null)
  const [syncedCatalogError, setSyncedCatalogError] = useState('')
  const [manualSyncedSeries, setManualSyncedSeries] = useState('')
  const [syncedPollutant, setSyncedPollutant] = useState<Pollutant>('aqi')
  const [syncedStart, setSyncedStart] = useState('')
  const [syncedEnd, setSyncedEnd] = useState('')
  const [syncedHistory, setSyncedHistory] = useState<{ key: string; data: SyncedHistory } | null>(null)
  const [syncedHistoryError, setSyncedHistoryError] = useState<{ key: string; message: string } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    goldRead('native/waqi/stations', controller.signal).then(raw => {
      const data = raw as Catalog
      if (!Array.isArray(data.stations) || typeof data.release_id !== 'string') throw new Error('Invalid station catalog')
      if (!controller.signal.aborted) { setCatalog(data); setCatalogError('') }
    }).catch(() => { if (!controller.signal.aborted) setCatalogError('Chưa tải được danh sách trạm có lịch sử CSV đã publish.') })
    return () => controller.abort()
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    goldRead('provider/history/stations', controller.signal).then(raw => {
      const data = raw as SyncedCatalog
      if (!Array.isArray(data.stations) || typeof data.published_timeline_id !== 'string') throw new Error('Invalid provider station catalog')
      if (!controller.signal.aborted) { setSyncedCatalog(data); setSyncedCatalogError('') }
    }).catch(() => { if (!controller.signal.aborted) setSyncedCatalogError('Chưa tải được danh sách lịch sử WAQI đã sync từ Supabase.') })
    return () => controller.abort()
  }, [])
  const matched = useMemo(() => catalog ? stationMatch(catalog.stations, sourceKey, liveName) : null, [catalog, sourceKey, liveName])
  const stationId = manualStationId || matched?.station_id || ''
  const station = catalog?.stations.find(item => item.station_id === stationId) ?? null
  const queryKey = `${catalog?.release_id}/${stationId}/${pollutant}/${start}/${end}`
  const invalidRange = Boolean(start && end && start > end)
  useEffect(() => {
    if (!station || !catalog || invalidRange) return
    const controller = new AbortController()
    const query = new URLSearchParams({ pollutant, release_id: catalog.release_id, limit: '25000' })
    if (start) query.set('start', start)
    if (end) query.set('end', end)
    goldRead(`native/waqi/stations/${encodeURIComponent(station.station_id)}/history?${query}`, controller.signal)
      .then(raw => { if (!controller.signal.aborted) { setHistory({ key: queryKey, data: raw as History }); setHistoryError(null) } })
      .catch(() => { if (!controller.signal.aborted) { setHistory(null); setHistoryError({ key: queryKey, message: 'Chưa tải được lịch sử của trạm đã chọn.' }) } })
    return () => controller.abort()
  }, [station, catalog, queryKey, pollutant, start, end, invalidRange])
  const rows = useMemo(() => history?.key === queryKey ? history.data.rows : [], [history, queryKey])
  const points = useMemo(() => chartPoints(rows), [rows])
  const values = points.map(point => point.value)
  const currentHistoryError = historyError?.key === queryKey ? historyError.message : ''
  const matchedSynced = useMemo(() => syncedCatalog ? syncedMatch(syncedCatalog.stations, liveName) : null, [syncedCatalog, liveName])
  const syncedSeriesId = manualSyncedSeries || matchedSynced?.series_id || ''
  const syncedStation = syncedCatalog?.stations.find(item => item.series_id === syncedSeriesId) ?? null
  const syncedEndValue = syncedEnd || (syncedStation && syncedStation.end < dateOffset(0) ? syncedStation.end : dateOffset(0))
  const defaultSyncedStart = dateOffsetFrom(syncedEndValue, -29)
  const syncedStartValue = syncedStart || (syncedStation && syncedStation.start > defaultSyncedStart ? syncedStation.start : defaultSyncedStart)
  const syncedKey = `${syncedCatalog?.published_timeline_id}/${syncedSeriesId}/${syncedPollutant}/${syncedStartValue}/${syncedEndValue}`
  const syncedInvalidRange = Boolean(syncedStartValue && syncedEndValue && syncedStartValue > syncedEndValue)
  useEffect(() => {
    if (!syncedCatalog || !syncedStation || syncedInvalidRange || !syncedStartValue || !syncedEndValue) return
    const controller = new AbortController()
    const query = new URLSearchParams({
      source: 'waqi', series_id: syncedStation.series_id, timeline_id: syncedCatalog.published_timeline_id,
      resolution: 'hourly', pollutant: syncedPollutant === 'aqi' ? 'pm25' : syncedPollutant,
      start: `${syncedStartValue}T00:00:00+07:00`, end: `${dateOffsetFrom(syncedEndValue, 1)}T00:00:00+07:00`, limit: '1000',
    })
    loadSyncedHistory(query, controller.signal).then(data => {
      if (!controller.signal.aborted) { setSyncedHistory({ key: syncedKey, data }); setSyncedHistoryError(null) }
    }).catch(() => {
      if (!controller.signal.aborted) { setSyncedHistory(null); setSyncedHistoryError({ key: syncedKey, message: 'Chưa tải được lịch sử đồng bộ của trạm. Thử thu hẹp khoảng ngày.' }) }
    })
    return () => controller.abort()
  }, [syncedCatalog, syncedStation, syncedSeriesId, syncedPollutant, syncedStartValue, syncedEndValue, syncedKey, syncedInvalidRange])
  const syncedRows = useMemo(() => syncedHistory?.key === syncedKey ? syncedHistory.data.rows : [], [syncedHistory, syncedKey])
  const syncedChart = useMemo(() => syncedPoints(syncedRows, syncedPollutant), [syncedRows, syncedPollutant])
  const syncedValues = syncedChart.map(point => point.value)
  const currentSyncedError = syncedHistoryError?.key === syncedKey ? syncedHistoryError.message : ''
  return <main className="mx-auto max-w-[1600px] px-4 py-6 md:px-8">
    <a className="inline-flex min-h-11 items-center text-accent underline" href={`/${role}`}>← Về tổng quan</a>
    <p className="mt-4 text-xs font-semibold text-accent">WAQI · LỊCH SỬ THEO TRẠM</p>
    <h1 className="my-2 text-2xl font-semibold text-heading">Lịch sử quan trắc theo trạm</h1>
    <p className="max-w-4xl text-sm text-secondary">Xem riêng lịch sử native từ CSV và lịch sử provider đã sync từ Supabase. Các chỉ số là AQI gốc, không phải nồng độ µg/m³ hay dữ liệu CAMS.</p>
    {catalogError && <p role="alert" className="my-4 text-sm text-danger">{catalogError}</p>}
    {!catalog && !catalogError && <p role="status" className="my-4 text-sm text-muted">Đang tải danh sách trạm…</p>}
    {catalog && <>
      <section className="my-5 grid gap-4 rounded-card border border-border bg-surface p-4 shadow-card md:grid-cols-2">
        <label className="text-sm font-medium">Trạm có dữ liệu lịch sử<select className="filter-select mt-2 w-full" value={stationId} onChange={event => setManualStationId(event.target.value)}><option value="">Chọn trạm CSV…</option>{catalog.stations.map(item => <option key={item.station_id} value={item.station_id}>{item.station_name} · {item.location_label} · {item.first_date}–{item.last_date}</option>)}</select></label>
        <div className="self-end text-xs text-muted">Trạm Live: {liveName || sourceKey || 'Chưa xác định'}{matched ? <span className="block text-success">Đã ghép với dữ liệu CSV: {matched.station_name}</span> : <span className="block">Nếu tên khác tên trong CSV, chọn trạm tương ứng trong danh sách.</span>}</div>
      </section>
      {!catalog.stations.length && <p role="status" className="rounded-lg border border-border p-4 text-sm text-muted">Release Gold hiện tại chưa có lịch sử trạm WAQI. Kiểm tra batch CSV đã publish native Gold chưa.</p>}
      {station && <>
        <section className="rounded-card border border-border bg-surface p-5 shadow-card">
          <div className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-xs font-semibold text-accent">{station.location_label}</p><h2 className="mt-1 text-xl font-semibold text-heading">{station.station_name}</h2><p className="mt-1 text-xs text-muted">Dữ liệu: {station.first_date} – {station.last_date} · {station.observed_days} ngày có bản ghi · Release {catalog.release_id}</p></div><a className="text-sm text-accent underline" href={`/${role}`}>← Về bản đồ Live</a></div>
          <div className="my-4 flex flex-wrap items-end gap-3 border-y border-border py-4">
            <label className="text-sm">Chỉ số<select className="filter-select mt-1 block" value={pollutant} onChange={event => setPollutant(event.target.value as Pollutant)}>{Object.entries(labels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            <label className="text-sm">Từ ngày<input className="filter-select mt-1 block" type="date" min={station.first_date} max={station.last_date} value={start} onChange={event => setStart(event.target.value)} /></label>
            <label className="text-sm">Đến ngày<input className="filter-select mt-1 block" type="date" min={station.first_date} max={station.last_date} value={end} onChange={event => setEnd(event.target.value)} /></label>
            {(start || end) && <button className="min-h-10 text-sm text-accent underline" onClick={() => { setStart(''); setEnd('') }}>Xóa khoảng ngày</button>}
          </div>
          {invalidRange && <p role="alert" className="text-sm text-danger">Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.</p>}
          {currentHistoryError && <p role="alert" className="text-sm text-danger">{currentHistoryError}</p>}
          {history?.key !== queryKey && !currentHistoryError && !invalidRange && station && <p role="status" className="py-4 text-sm text-muted">Đang tải chuỗi lịch sử…</p>}
          {history?.key === queryKey && !invalidRange && <>
            {points.length ? <>
              <div className="mb-3 flex flex-wrap gap-4 text-sm text-secondary"><span>Trung bình AQI: <b>{displayValue(values.reduce((sum, value) => sum + value, 0) / values.length)}</b></span><span>Thấp nhất: <b>{displayValue(Math.min(...values))}</b></span><span>Cao nhất: <b>{displayValue(Math.max(...values))}</b></span><span>{points.length} ngày hợp lệ</span></div>
              <TrendChart dataReady loading={false} title={`${labels[pollutant]} · ${station.station_name} · WAQI CSV`} description="Lịch sử nguồn gốc theo trạm · khoảng thiếu được giữ nguyên" points={points} resolution="daily" metricLabel={labels[pollutant]} unit="AQI" fileName={`waqi-${station.station_id}-${pollutant}`} />
              <details className="mt-5 rounded-lg border border-border p-4"><summary className="cursor-pointer font-semibold">Chất lượng và các ngày thiếu dữ liệu</summary><p className="mt-3 text-sm text-muted">Bản ghi lịch sử native từ CSV. Giá trị thiếu không được thay bằng 0 hoặc nội suy.</p><div className="mt-3 max-h-96 overflow-auto"><table className="live-admin-table"><thead><tr><th>Ngày</th><th>AQI</th><th>Chất lượng</th><th>Lý do thiếu</th></tr></thead><tbody>{rows.slice(-100).reverse().map((row, index) => <tr key={`${row.observation_date}-${index}`}><td>{String(row.observation_date).slice(0, 10)}</td><td>{displayValue(row.provider_aqi)}</td><td>{row.quality_status}</td><td>{row.missing_reason ?? '—'}</td></tr>)}</tbody></table></div>{rows.length > 100 && <p className="mt-2 text-xs text-muted">Bảng hiển thị 100 bản ghi mới nhất trong phạm vi đã chọn.</p>}</details>
            </> : <p role="status" className="rounded-lg border border-border p-5 text-sm text-muted">Không có dữ liệu {labels[pollutant]} trong khoảng thời gian đã chọn.</p>}
          </>}
        </section>
        <details className="mt-4 rounded-card border border-border bg-surface p-4"><summary className="cursor-pointer font-semibold">Nguồn và phương pháp</summary><p className="mt-3 text-sm text-secondary">Nguồn: CSV lịch sử WAQI đã ingest vào Silver và publish vào <code>fact_waqi_station_daily_native</code>. Biến là AQI tổng hoặc IAQI theo chất; không quy đổi sang nồng độ. Release Gold: {catalog.release_id}.</p></details>
      </>}
    </>}
    <section className="mt-6 rounded-card border border-border bg-surface p-5 shadow-card" aria-labelledby="synced-waqi-heading">
      <p className="text-xs font-semibold text-accent">LỊCH SỬ ĐỒNG BỘ SUPABASE</p>
      <h2 id="synced-waqi-heading" className="mt-1 text-xl font-semibold text-heading">WAQI · chuỗi quan trắc đã sync</h2>
      <p className="mt-1 text-sm text-secondary">Dữ liệu provider được publish riêng theo trạm và thời gian quan trắc. Chuỗi này không gộp với CSV native hay CAMS.</p>
      {syncedCatalogError && <p role="status" className="mt-3 text-sm text-muted">{syncedCatalogError}</p>}
      {!syncedCatalog && !syncedCatalogError && <p role="status" className="mt-3 text-sm text-muted">Đang tìm lịch sử WAQI đã sync…</p>}
      {syncedCatalog && <>
        <div className="my-4 grid gap-3 md:grid-cols-2">
        <label className="text-sm font-medium">Trạm trong lịch sử Supabase<select className="filter-select mt-2 w-full" value={syncedSeriesId} onChange={event => { setManualSyncedSeries(event.target.value); setSyncedStart(''); setSyncedEnd('') }}><option value="">Chọn trạm…</option>{syncedCatalog.stations.map(item => <option key={item.series_id} value={item.series_id}>{item.station_name} · {item.start}–{item.end}</option>)}</select></label>
          <p className="self-end text-xs text-muted">{matchedSynced ? `Đã ghép theo tên trạm: ${matchedSynced.station_name}` : 'Nếu tên Live và tên trong Supabase khác nhau, hãy chọn trạm phù hợp.'}</p>
        </div>
        {syncedCatalog.stations.length === 0 && <p role="status" className="rounded border border-border p-4 text-sm text-muted">Timeline provider chưa có chuỗi WAQI đã publish.</p>}
        {syncedStation && <>
          <div className="mb-4 flex flex-wrap items-end gap-3 border-y border-border py-4">
            <label className="text-sm">Chỉ số<select className="filter-select mt-1 block" value={syncedPollutant} onChange={event => setSyncedPollutant(event.target.value as Pollutant)}>{Object.entries(labels).map(([value, label]) => <option key={value} value={value}>{value === 'aqi' ? 'AQI tổng · WAQI' : `${label} · IAQI`}</option>)}</select></label>
            <label className="text-sm">Từ ngày<input className="filter-select mt-1 block" type="date" min={syncedStation.start} max={syncedStation.end} value={syncedStartValue} onChange={event => setSyncedStart(event.target.value)} /></label>
            <label className="text-sm">Đến ngày<input className="filter-select mt-1 block" type="date" min={syncedStation.start} max={syncedStation.end} value={syncedEndValue} onChange={event => setSyncedEnd(event.target.value)} /></label>
          </div>
          {syncedInvalidRange && <p role="alert" className="text-sm text-danger">Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.</p>}
          {currentSyncedError && <p role="alert" className="text-sm text-danger">{currentSyncedError}</p>}
          {syncedHistory?.key !== syncedKey && !currentSyncedError && !syncedInvalidRange && <p role="status" className="py-4 text-sm text-muted">Đang tải lịch sử đồng bộ…</p>}
          {syncedHistory?.key === syncedKey && !syncedInvalidRange && <>
            {syncedChart.length ? <>
              <div className="mb-3 flex flex-wrap gap-4 text-sm text-secondary"><span>Trung bình: <b>{displayValue(syncedValues.reduce((sum, value) => sum + value, 0) / syncedValues.length)}</b></span><span>Thấp nhất: <b>{displayValue(Math.min(...syncedValues))}</b></span><span>Cao nhất: <b>{displayValue(Math.max(...syncedValues))}</b></span><span>{syncedChart.length} giờ có dữ liệu</span></div>
              <TrendChart dataReady loading={false} title={`${labels[syncedPollutant]} · ${syncedStation.station_name} · Supabase sync`} description="AQI provider theo giờ · khoảng trống được giữ nguyên" points={syncedChart} resolution="hourly" metricLabel={syncedPollutant === 'aqi' ? 'AQI tổng · WAQI' : `${labels[syncedPollutant]} · IAQI`} unit="AQI" fileName={`waqi-supabase-${syncedStation.series_id}-${syncedPollutant}`} />
              <p className="mt-2 text-xs text-muted">Timeline đã publish: {syncedCatalog.published_timeline_id}. Đây là AQI tổng hoặc chỉ số AQI của chất, không phải nồng độ.</p>
            </> : <p role="status" className="rounded border border-border p-4 text-sm text-muted">Không có dữ liệu cho trạm và khoảng ngày đã chọn.</p>}
          </>}
        </>}
      </>}
    </section>
  </main>
}
