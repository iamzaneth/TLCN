import { useContext } from 'react'
import { HistoryNavigation } from './historyNavigation'
import { useEffect, useMemo, useState } from 'react'
import { TrendChart } from '../analytics/TrendChart'
import { goldRead } from '../dashboard/api/goldApi'
import type { ChartPoint } from '../dashboard/types'
import { SourceAge } from './SourceAge'
import { displayValue, localTime, sourceLabels } from './model'
import type { ExplorerProvince } from './locationGroups'
import type { LiveLocation } from './types'
import { liveAqiColor, MISSING_AQI_COLOR } from './aqiColors'
import { bulletinSummary } from './bulletin'
import { PollutantHelp } from './PollutantHelp'

type Metric = 'aqi' | 'pm25' | 'pm10' | 'no2' | 'so2' | 'o3' | 'co'
type History = { key: string; metric: Metric; points: ChartPoint[]; error?: string; loading: boolean }
const metricLabels: Record<Metric, string> = { aqi: 'AQI mô hình', pm25: 'PM2.5', pm10: 'PM10', no2: 'NO₂', so2: 'SO₂', o3: 'O₃', co: 'CO' }
const historyRequests = new Map<string, Promise<{ metric: Metric; points: ChartPoint[] }>>()

function vietnamDate(offsetDays: number) {
  const now = new Date(Date.now() + 7 * 60 * 60 * 1000 + offsetDays * 24 * 60 * 60 * 1000)
  return `${now.getUTCFullYear()}-${String(now.getUTCMonth() + 1).padStart(2, '0')}-${String(now.getUTCDate()).padStart(2, '0')}`
}
function vnMidnight(date: string) { return `${date}T00:00:00+07:00` }
function asNumber(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) return value
  if (typeof value === 'string' && value.trim() && Number.isFinite(Number(value))) return Number(value)
  return null
}
function dayDistance(previous: string, next: string) {
  return (Date.parse(`${next.slice(0, 10)}T00:00:00Z`) - Date.parse(`${previous.slice(0, 10)}T00:00:00Z`)) / 86400000
}

async function loadHistory(code: string, metric: Metric, days: number): Promise<{ metric: Metric; points: ChartPoint[] }> {
  // CAMS may publish with a delay. Read a bounded recent year, then show the
  // latest 7/30 dates that actually contain the selected metric.
  const endDate = vietnamDate(1), startDate = vietnamDate(1 - 366)
  const bounds = { start: vnMidnight(startDate), end: vnMidnight(endDate), resolution: 'daily', admin_code: code }
  if (metric === 'aqi') {
    try {
      const params = new URLSearchParams(bounds)
      const response = await goldRead(`model-aqi?${params}`) as { rows?: Record<string, unknown>[] }
      const rows = Array.isArray(response.rows) ? response.rows : []
      const available = rows.flatMap(row => {
        const date = String(row.aqi_date_local ?? '')
        const value = asNumber(row.aqi)
        return /^\d{4}-\d{2}-\d{2}/.test(date) && value !== null ? [{ date, value }] : []
      }).sort((a, b) => a.date.localeCompare(b.date))
      const points = available.slice(-days)
      if (points.length) return { metric, points: points.map((point, index) => ({ label: point.date.slice(5), timestamp: point.date, value: point.value, breakBefore: index > 0 && dayDistance(points[index - 1].date, point.date) > 1 })) }
    } catch { /* Try the published CAMS concentration series below. */ }
    // Some published CAMS releases contain concentrations but no model-AQI table.
    // Fall back explicitly to PM2.5; never substitute a provider station series.
    metric = 'pm25'
  }
  const params = new URLSearchParams({ ...bounds, pollutant: metric, source: 'cams', limit: '1000' })
  const response = await goldRead(`history?${params}`) as { rows?: Record<string, unknown>[] }
  const rows = Array.isArray(response.rows) ? response.rows : []
  const available = rows.flatMap(row => {
    const date = String(row.aqi_date_local ?? '')
    const value = asNumber(row.value)
    return /^\d{4}-\d{2}-\d{2}/.test(date) && value !== null ? [{ date, value }] : []
  }).sort((a, b) => a.date.localeCompare(b.date))
  const points = available.slice(-days)
  return { metric, points: points.map((point, index) => ({ label: point.date.slice(5), timestamp: point.date, value: point.value, breakBefore: index > 0 && dayDistance(points[index - 1].date, point.date) > 1 })) }
}

function readHistory(code: string, metric: Metric, days: number) {
  const key = `${code}/${metric}/${days}/${vietnamDate(1)}`
  const existing = historyRequests.get(key)
  if (existing) return existing
  const pending = loadHistory(code, metric, days).finally(() => {
    if (historyRequests.get(key) === pending) historyRequests.delete(key)
  })
  historyRequests.set(key, pending)
  return pending
}

export function ProvinceHistoryPanel({ province, locations }: { province: ExplorerProvince; locations: LiveLocation[] }) {
  const historyNavigation = useContext(HistoryNavigation)
  const [days, setDays] = useState(7)
  const [metric, setMetric] = useState<Metric>('aqi')
  const [history, setHistory] = useState<History | null>(null)
  const proxy = locations.find(location => location.source === 'api_ninjas' && location.province_code === province.code && location.spatial_representation === 'city_proxy')
  const requestKey = `${province.code}/${metric}/${days}`
  useEffect(() => {
    const controller = new AbortController()
    readHistory(province.code, metric, days).then(result => {
      if (!controller.signal.aborted) setHistory({ key: requestKey, metric: result.metric, points: result.points, loading: false })
    }).catch(() => {
      if (!controller.signal.aborted) setHistory({ key: requestKey, metric, points: [], loading: false, error: 'Chưa tải được dữ liệu lịch sử của tỉnh. Vui lòng thử lại sau.' })
    })
    return () => controller.abort()
  }, [province.code, requestKey, metric, days])
  const current = useMemo(() => proxy ? liveAqiColor(proxy.overall_aqi) ?? MISSING_AQI_COLOR : MISSING_AQI_COLOR, [proxy])
  const result = history?.key === requestKey ? history : null
  const values = result?.points.map(point => point.value) ?? []
  const mean = values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null
  const bulletin = bulletinSummary(result?.points.flatMap(point => point.timestamp ? [{ timestamp: point.timestamp, value: point.value }] : []) ?? [])
  const fullHref = historyNavigation.province(province.code)
  return <section className="province-live-history mt-4 grid gap-4 rounded-card border border-border bg-surface p-4 shadow-card" aria-labelledby="province-live-history-heading">
    <header className="flex flex-wrap items-center justify-between gap-3">
          <div><p className="text-xs font-semibold text-accent">CHI TIẾT TỈNH</p><h2 id="province-live-history-heading" className="text-lg font-semibold text-heading">{province.name}</h2></div>
      <a className="text-sm text-accent underline" href={fullHref}>Xem lịch sử đầy đủ của tỉnh →</a>
    </header>
    <div className="grid min-w-0 gap-4 lg:grid-cols-2">
      <section className="min-w-0 rounded-lg border border-border p-4" aria-labelledby="province-current-heading">
        <h3 id="province-current-heading" className="font-semibold text-heading">Hiện tại · Live</h3>
        {proxy ? <>
          <p className="mt-2 text-xs text-muted">{locationHeading(proxy)} · {sourceLabels[proxy.source]}</p>
          <div className="my-3 flex flex-wrap items-center justify-between gap-3 border-y border-border py-3">
            <p className="text-xs text-secondary">AQI · {'label' in current ? current.label : 'Chưa có dữ liệu'}</p><strong className="rounded-lg px-4 py-2 text-2xl" style={{ backgroundColor: current.background, color: current.foreground }}>{displayValue(proxy.overall_aqi)}</strong>
          </div>
          <div className="mt-2 text-xs text-secondary"><SourceAge location={proxy} quality /></div>
          <p className="mt-2 text-xs text-muted">Quan trắc: {localTime(proxy.observed_at_utc)} · cập nhật: {localTime(proxy.collected_at_utc)}</p>
          {proxy.dominant_pollutant && <p className="mt-2 text-xs text-secondary">Chất ô nhiễm chính theo nguồn: {proxy.dominant_pollutant.toUpperCase()}</p>}
          {proxy.measurements?.length ? <dl className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">{proxy.measurements.map(item => <div key={item.pollutant} className="rounded bg-surface-subtle p-2"><dt className="text-muted">{item.pollutant === 'pm25' ? 'PM2.5' : item.pollutant.toUpperCase()}</dt><dd className="font-medium">AQI {displayValue(item.aqi)}{item.concentration_native != null ? ` · ${displayValue(item.concentration_native)} ${item.native_unit ?? ''}` : ''}</dd></div>)}</dl> : <p className="mt-3 text-xs text-muted">Nguồn chưa cung cấp chi tiết chất ô nhiễm.</p>}
        </> : <p role="status" className="mt-3 text-sm text-muted">Chưa có điểm đại diện API Ninjas hợp lệ cho tỉnh này.</p>}
      </section>
      <section className="min-w-0" aria-labelledby="province-history-heading">
        <div className="mb-2 flex flex-wrap items-end justify-between gap-3">
          <div><p className="text-xs font-semibold text-accent">BẢN TIN LỊCH SỬ · CAMS</p><h3 id="province-history-heading" className="font-semibold text-heading">{province.name}</h3></div>
          <div className="flex flex-wrap gap-2 text-xs">
            <label>Chỉ số<select className="ml-2 rounded border border-border bg-surface p-2" value={metric} onChange={event => setMetric(event.target.value as Metric)}>{Object.entries(metricLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>{metric !== 'aqi' && <PollutantHelp pollutant={metric} />}</label>
            <label>Khoảng<select className="ml-2 rounded border border-border bg-surface p-2" value={days} onChange={event => setDays(Number(event.target.value))}><option value={7}>7 ngày</option><option value={30}>30 ngày</option></select></label>
          </div>
        </div>
        {(!result || result.loading) && <p role="status" className="py-3 text-sm text-muted">Đang tải lịch sử CAMS…</p>}
        {result?.error && <p role="alert" className="py-3 text-sm text-danger">{result.error}</p>}
        {result && !result.loading && !result.error && <>
          {result.points.length ? <>
            <p className="mb-2 text-xs text-muted">{metricLabels[result.metric]} · {result.points.length} ngày có dữ liệu · {result.points[0].timestamp}–{result.points.at(-1)?.timestamp} · Nguồn: mô hình CAMS.</p>
            {result.metric !== metric && <p role="status" className="mb-2 text-xs text-highlight">Chưa có AQI mô hình; đang hiển thị PM2.5 từ CAMS.</p>}
            <TrendChart compact dataReady loading={false} title={`${metricLabels[result.metric]} · ${province.name} · CAMS`} description="Dữ liệu lịch sử CAMS theo ngày" points={result.points} resolution="daily" metricLabel={metricLabels[result.metric]} unit={result.metric === 'aqi' ? 'AQI' : 'µg/m³'} fileName={`lich-su-cams-${province.code}-${result.metric}`} />
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-secondary"><span>Trung bình: {displayValue(mean)}</span><span>Thấp nhất: {displayValue(values.length ? Math.min(...values) : null)}</span><span>Cao nhất: {displayValue(values.length ? Math.max(...values) : null)}</span></div>
            <p className="mt-2 text-xs text-secondary">{bulletin.trend}</p>
          </> : <p role="status" className="rounded border border-border p-4 text-sm text-muted">Không có điểm lịch sử {metricLabels[result.metric]} đã công bố trong khoảng này.</p>}
        </>}
      </section>
    </div>
  </section>
}

function locationHeading(location: LiveLocation) { return location.display_name }
