import { useEffect, useState } from 'react'
import { goldRead } from '../dashboard/api/goldApi'
import { aqiLevel } from '../geography/mapColorScale'

type NativeStation = { station_id: string; first_date: string; last_date: string }
type ProviderStation = { series_id: string; start: string; end: string }
type CalendarRow = { observation_date?: string; provider_aqi: number | null; quality_status?: string | null }
type CalendarHistory = { rows: CalendarRow[] }

function previousDay(value: string) {
  return new Date(Date.parse(`${value.slice(0, 10)}T00:00:00Z`) - 86400000).toISOString().slice(0, 10)
}

export function StationAQICalendar({ stationName, nativeStation, nativeReleaseId, providerStation, providerTimelineId }: {
  stationName: string
  nativeStation: NativeStation | null
  nativeReleaseId?: string
  providerStation: ProviderStation | null
  providerTimelineId?: string
}) {
  const currentYear = new Date().getFullYear()
  const starts = [providerStation?.start, nativeStation?.first_date].filter((value): value is string => Boolean(value)).map(value => Number(value.slice(0, 4)))
  const ends = [providerStation ? previousDay(providerStation.end) : null, nativeStation?.last_date].filter((value): value is string => Boolean(value)).map(value => Number(value.slice(0, 4)))
  const firstYear = starts.length ? Math.min(...starts) : currentYear
  const lastYear = ends.length ? Math.max(...ends) : currentYear
  const [year, setYear] = useState<number | null>(null)
  const selectedYear = year ?? lastYear
  const years = Array.from({ length: Math.max(1, lastYear - firstYear + 1) }, (_, index) => lastYear - index)
  if (!years.includes(selectedYear)) years.unshift(selectedYear)
  const providerYear = providerStation && selectedYear >= Number(providerStation.start.slice(0, 4)) && selectedYear <= Number(previousDay(providerStation.end).slice(0, 4))
  const sourceKey = providerYear && providerTimelineId ? `provider/${providerTimelineId}/${providerStation.series_id}`
    : nativeStation && nativeReleaseId ? `native/${nativeReleaseId}/${nativeStation.station_id}` : 'none'
  const key = `${sourceKey}/${selectedYear}`
  const [state, setState] = useState<{ key: string; rows?: CalendarRow[]; error?: string } | null>(null)
  useEffect(() => {
    if (sourceKey === 'none') return
    const controller = new AbortController()
    const start = `${selectedYear}-01-01`
    const next = `${selectedYear + 1}-01-01`
    const path = providerYear && providerTimelineId
      ? `provider/history?${new URLSearchParams({ source: 'waqi', series_id: providerStation.series_id, timeline_id: providerTimelineId, resolution: 'daily', pollutant: 'aqi', start: `${start}T00:00:00+07:00`, end: `${next}T00:00:00+07:00`, limit: '1000' })}`
      : `native/waqi/stations/${encodeURIComponent(nativeStation!.station_id)}/history?${new URLSearchParams({ pollutant: 'aqi', start, end: `${selectedYear}-12-31`, release_id: nativeReleaseId!, limit: '1000' })}`
    goldRead(path, controller.signal).then(raw => {
      const result = raw as CalendarHistory
      if (!Array.isArray(result.rows)) throw new Error('Invalid station history')
      if (!controller.signal.aborted) setState({ key, rows: result.rows })
    }).catch(() => { if (!controller.signal.aborted) setState({ key, error: 'Chưa tải được lịch AQI của trạm.' }) })
    return () => controller.abort()
  }, [key, sourceKey, selectedYear, providerYear, providerStation, providerTimelineId, nativeStation, nativeReleaseId])
  const rows = state?.key === key ? state.rows : undefined
  const byDate = new Map(rows?.map(row => [row.observation_date?.slice(0, 10), row.provider_aqi]) ?? [])
  const validDays = [...byDate.values()].filter(value => typeof value === 'number' && Number.isFinite(value)).length
  return <section className="mt-5 rounded-card border border-border bg-surface p-4 shadow-card" aria-label={`Lịch AQI trạm ${stationName} năm ${selectedYear}`}>
    <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="font-semibold text-heading">Lịch AQI · {stationName}</h2><p className="mt-1 text-xs text-muted">{sourceKey.startsWith('provider/') ? 'Lịch sử WAQI đồng bộ' : sourceKey.startsWith('native/') ? 'Lịch sử WAQI CSV' : 'Chưa có dữ liệu lịch sử'} · ngày không có dữ liệu để trống màu</p></div><label className="text-sm">Năm <select className="filter-select ml-2" value={selectedYear} onChange={event => setYear(Number(event.target.value))}>{years.map(option => <option key={option} value={option}>{option}</option>)}</select></label></div>
    {state?.key === key && state.error && <p role="alert" className="mt-3 text-sm text-danger">{state.error}</p>}
    {sourceKey !== 'none' && state?.key !== key && <p role="status" className="mt-3 text-sm text-muted">Đang tải lịch AQI…</p>}
    {rows && <p className="mt-3 text-xs text-muted">{validDays} ngày có AQI trong năm {selectedYear}{validDays === 0 && sourceKey.startsWith('native/') ? ' · CSV không có AQI tổng năm này; xem IAQI theo chất ở phần bên dưới.' : ''}</p>}
    <div className="aqi-calendar-grid mt-4">{Array.from({ length: 12 }, (_, monthIndex) => {
      const month = monthIndex + 1
      const first = new Date(Date.UTC(selectedYear, monthIndex, 1))
      const length = new Date(Date.UTC(selectedYear, month, 0)).getUTCDate()
      return <div key={month} className="min-w-0"><h3 className="mb-2 text-sm font-semibold">{String(month).padStart(2, '0')}/{selectedYear}</h3><div className="grid grid-cols-7 gap-1 text-center text-xs">
        {['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'].map(day => <span key={day} className="text-muted">{day}</span>)}
        {Array.from({ length: (first.getUTCDay() + 6) % 7 }, (_, index) => <span key={`blank-${index}`} />)}
        {Array.from({ length }, (_, index) => {
          const date = `${selectedYear}-${String(month).padStart(2, '0')}-${String(index + 1).padStart(2, '0')}`
          const value = byDate.get(date)
          const level = aqiLevel(value)
          return <span key={date} title={`${date} · AQI ${level ? `${value} · ${level.label}` : 'Chưa có dữ liệu'}`} className="flex min-h-8 items-center justify-center rounded border border-border text-xs tabular-nums" style={level ? { backgroundColor: level.color, color: level.foreground } : undefined}>{index + 1}</span>
        })}
      </div></div>
    })}</div>
  </section>
}
