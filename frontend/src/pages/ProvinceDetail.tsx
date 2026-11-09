import { InitialPageLoading } from '../components/ui/PageLoading'
import { AccountBar } from '../auth/AccountBar'
import { useEffect, useState } from 'react'
import { useDashboardData } from '../features/dashboard/hooks/useDashboardData'
import { ProvinceInformation } from '../features/dashboard/components/ProvinceInformation'
import { AQICalendarHeatmap } from '../features/dashboard/components/AQICalendarHeatmap'
import { buildMonitoringView, DEFAULT_FILTERS, metricOptions } from '../features/dashboard/model/dashboardSelectors'
import { TrendChart } from '../features/analytics/TrendChart'
import { goldRead, type EnvironmentalMetric } from '../features/dashboard/api/goldApi'
import type { Pollutant } from '../features/dashboard/types'
import { aggregationLabel, aqiOriginLabel, metricLabel, qualityLabel, sourceLabel, unitLabel, verticalSupportLabel } from '../utils/labels'
import { formatDate, formatDateTime } from '../utils/dates'

export default function ProvinceDetail({ code, role }: { code: string; role: string }) {
  const initial = new URLSearchParams(window.location.search)
  const [day, setDay] = useState('')
  const [dayTimeline, setDayTimeline] = useState('')
  const [metric, setMetric] = useState<Pollutant>('pm25')
  const [resolution, setResolution] = useState<'hourly' | 'daily'>('hourly')
  const params = new URLSearchParams({ resolution: day ? 'daily' : resolution })
  for (const name of ['source','compatibility_id','timeline_id','series_id','method_version']) {
    const value = initial.get(name)
    if (value) params.set(name, value)
  }
  if (day) { params.set('start', day); params.set('end', day); if (dayTimeline) params.set('timeline_id', dayTimeline) }
  const { data, error, loading, retry } = useDashboardData(params.toString())
  const ready = !!data && !error && !loading
  const province = ready ? data.provinceSnapshots.find(p => p.provinceCode === code) : undefined
  const filters = { ...DEFAULT_FILTERS, provinceCode: code, pollutant: metric, resolution: day ? 'daily' as const : resolution, startDate: day, endDate: day }
  const view = buildMonitoringView(ready ? data : null, filters, false)
  const release = province?.publishedReleaseId, at = data?.metadata?.snapshotDate
  const [environment, setEnvironment] = useState<{ key: string; rows: EnvironmentalMetric[]; error?: string }>()
  const envKey = `${release}/${at}/${code}`
  useEffect(() => {
    if (!ready || !release || !at || day || resolution !== 'hourly') return
    const controller = new AbortController()
    goldRead(`environmental?${new URLSearchParams({ admin_code: code, release_id: release, at })}`, controller.signal)
      .then(raw => {
        const value = raw as { rows?: EnvironmentalMetric[] }
        if (!Array.isArray(value.rows) || value.rows.some(r => typeof r.metric !== 'string' || typeof r.unit !== 'string' || (r.value !== null && typeof r.value !== 'number'))) throw new Error('Invalid environmental contract')
        if (!controller.signal.aborted) setEnvironment({ key: envKey, rows: value.rows })
      }).catch(() => { if (!controller.signal.aborted) setEnvironment({ key: envKey, rows: [], error: 'Chưa tải được dữ liệu môi trường. Vui lòng thử lại sau.' }) })
    return () => controller.abort()
  }, [ready, release, at, code, envKey, day, resolution])
  return <main className="mx-auto max-w-[1600px] p-4 md:p-8">
    <InitialPageLoading loading={loading} />
    <div className="flex items-center justify-between gap-3"><a className="inline-flex min-h-11 items-center text-accent underline" href={role === 'expert' ? '/expert/history' : role === 'admin' ? '/admin' : '/'}>← Về tổng quan</a>{role !== 'expert' && <AccountBar />}</div>
    <h1 className="my-3 text-2xl font-semibold text-heading">{province?.provinceName ?? 'Thông tin tỉnh'} · Chất lượng không khí</h1>
    {loading && <p role="status">Đang tải dữ liệu…</p>}
    {error && <p role="alert">{error} <button onClick={retry} className="text-accent underline">Thử lại</button></p>}
    {ready && !province && <p>Chưa có dữ liệu cho tỉnh này.</p>}
    {province && <>
      <ProvinceInformation province={province} metadata={data?.metadata} />
      <div className="my-4 flex flex-wrap items-center gap-3">
        <label>Chỉ số <select className="filter-select" value={metric} onChange={e => setMetric(e.target.value as Pollutant)}>{metricOptions(data, true).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></label>
        <label>Độ phân giải <select className="filter-select" value={day ? 'daily' : resolution} onChange={e => { setDay(''); setResolution(e.target.value as 'hourly' | 'daily') }}><option value="hourly">Giờ</option><option value="daily">Ngày</option></select></label>
        {day && <button className="text-accent underline" onClick={() => setDay('')}>Xóa ngày {formatDate(day)}</button>}
      </div>
      <TrendChart dataReady={ready} loading={loading} title={`${view.metric.label} · ${province.provinceName}`} description="Dữ liệu lịch sử · khoảng trống thể hiện dữ liệu thiếu" points={view.chartPoints} resolution={filters.resolution} metricLabel={view.metric.label} unit={view.metric.unit} fileName={`province-${code}`} />
      {data?.metadata && <AQICalendarHeatmap code={code} metadata={data.metadata} onDaySelect={date => { setDayTimeline(data.metadata?.publishedTimelineId ?? ''); setDay(date) }} />}
      {!day && resolution === 'hourly' && <section className="mt-4 rounded-card border border-border bg-surface p-4"><h2 className="font-semibold">Môi trường và khí quyển · cùng thời điểm</h2>
        {environment?.key === envKey ? environment.error ? <p className="text-sm text-muted">{environment.error}</p> : <dl className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">{environment.rows.map(r => <div key={`${r.dataset_id}/${r.metric}`}><dt className="text-xs text-muted">{metricLabel(r.metric)}</dt><dd>{r.value?.toLocaleString('vi-VN', { maximumFractionDigits: 3 }) ?? '—'} {unitLabel(r.unit)}</dd><dd className="text-xs text-muted">{verticalSupportLabel(r.vertical_support)} · {qualityLabel(r.quality_status)}</dd></div>)}</dl> : <p className="text-sm text-muted">Đang tải dữ liệu môi trường…</p>}
      </section>}
      <details className="mt-4 rounded-card border border-border bg-surface p-4"><summary className="cursor-pointer font-semibold">Nguồn và phương pháp</summary><dl className="mt-3 grid gap-2 text-xs">{[
        ['Nguồn dữ liệu', sourceLabel(province.source ?? data?.metadata?.source)],
        ['Phương pháp AQI', aqiOriginLabel(province.aqiOrigin, province.source ?? data?.metadata?.source)],
        ['Tổng hợp thời gian', aggregationLabel(data?.metadata?.temporalAggregation)],
        ['Thời điểm dữ liệu', formatDateTime(province.observationTime, false, true) || 'Chưa có thời điểm'],
        ['Chất lượng dữ liệu', qualityLabel(province.qualityStatus)],
      ].map(([label,value]) => <div key={label}><dt className="text-muted">{label}</dt><dd>{value}</dd></div>)}</dl></details>
    </>}
  </main>
}
