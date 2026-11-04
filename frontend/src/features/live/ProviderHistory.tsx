import { useEffect, useState } from 'react'
import { goldRead } from '../dashboard/api/goldApi'
import { displayValue, localTime } from './model'
interface Scope { compatibility_id: string; method_version: string; start: string; end: string; withdrawn?: boolean; series: { source_system: string; series_id: string; applicability_profile: string }[] }
interface Catalog { published_timeline_id: string; segments: Scope[] }
interface History { published_timeline_id: string; published_release_ids: string[]; missing_scopes: unknown[]; next_cursor: string | null; rows: { series_id: string; location_id: string; source: string; provider_aqi: number | null; sub_index: number | null; provider_aqi_scheme: string; observation_time: string | null; hour_start_utc: string | null; aqi_date_local?: string; pollutant: string }[] }
export function ProviderHistory() {
  const [open, setOpen] = useState(false)
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [selection, setSelection] = useState('')
  const [pollutant, setPollutant] = useState('pm25')
  const [result, setResult] = useState<{ key: string; data: History } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [cursor, setCursor] = useState('')
  const options = [...new Map(catalog?.segments.filter(s => !s.withdrawn).flatMap(s => s.series.map(series => {
    const value = { source: series.source_system, series_id: series.series_id, method_version: s.method_version, applicability_profile: series.applicability_profile, compatibility_id: s.compatibility_id }
    return [JSON.stringify(value), value] as const
  })) ?? []).entries()]
  const params = new URLSearchParams({ ...selection ? JSON.parse(selection) as Record<string,string> : {}, pollutant, limit: '250' })
  if (catalog) params.set('timeline_id', catalog.published_timeline_id)
  if (cursor) params.set('cursor', cursor)
  const key = params.toString()
  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    goldRead('provider/history/catalog', controller.signal).then(data => { if (!controller.signal.aborted) { setCatalog(data as Catalog); setError(null) } }, () => { if (!controller.signal.aborted) setError('Lịch sử provider Gold chưa có publication hợp lệ hoặc chưa kết nối được Trino.') })
    return () => controller.abort()
  }, [open])
  useEffect(() => {
    if (!open || !catalog || !selection) return
    const controller = new AbortController()
    goldRead(`provider/history?${key}`, controller.signal).then(data => { if (!controller.signal.aborted) { setResult({ key, data: data as History }); setError(null) } }, () => { if (!controller.signal.aborted) { setResult(null); setError('Chưa tải được phạm vi provider Gold đã chọn.') } })
    return () => controller.abort()
  }, [open, catalog, selection, key])
  const data = result?.key === key ? result.data : null
  return <section className="rounded-card border border-border bg-surface p-3">
    <button aria-expanded={open} className="min-h-9 text-sm font-semibold text-accent" onClick={() => setOpen(v => !v)}>Lịch sử AQI WAQI / API Ninjas · Gold {open ? '−' : '+'}</button>
    {open && <div className="mt-2">
      <p className="mb-2 text-xs text-muted">Kênh provider_air_quality · Snapshot đã công bố · Tách biệt với CAMS / VN_AQI.</p>
      {error && <p role="alert" className="my-2 text-sm text-danger">{error}</p>}
      {!catalog && !error && <p role="status" className="text-xs text-muted">Đang kiểm tra timeline…</p>}
      {catalog && <><div className="flex flex-wrap gap-3 text-xs"><label>Phạm vi đã công bố <select className="ml-2 max-w-full rounded border border-border p-2" value={selection} onChange={e => { setSelection(e.target.value); setCursor('') }}><option value="">Chọn nguồn / series / phương pháp</option>{options.map(([value,scope]) => <option key={value} value={value}>{scope.source} · {scope.applicability_profile} · {scope.method_version} · {scope.series_id}</option>)}</select></label><label>Chất <select value={pollutant} className="ml-2 rounded border border-border p-2" onChange={e => { setPollutant(e.target.value); setCursor('') }}>{['pm25','pm10','o3','no2','so2','co'].map(p => <option key={p}>{p}</option>)}</select></label></div><p className="mt-2 break-all text-[11px] text-muted">Timeline: {catalog.published_timeline_id}</p></>}
      {selection && !data && !error && <p role="status" className="my-3 text-xs text-muted">Đang tải snapshot đã công bố…</p>}
      {data && <><p className="my-2 text-xs text-muted">{data.rows.length} bản ghi · {data.published_release_ids.length} release · {data.missing_scopes.length} khoảng chưa công bố</p><div className="max-h-72 overflow-auto"><table className="live-admin-table"><thead><tr><th>Địa điểm Gold</th><th>Nguồn</th><th>Giờ snapshot · UTC+7</th><th>Giờ quan trắc · UTC+7</th><th>AQI nguồn</th><th>AQI chất</th><th>Phương pháp nguồn</th></tr></thead><tbody>{data.rows.map((r,i) => <tr key={`${r.series_id}:${r.hour_start_utc}:${i}`}><td className="max-w-40 truncate" title={r.location_id}>{r.location_id}</td><td>{r.source}</td><td>{localTime(r.hour_start_utc)}</td><td>{localTime(r.observation_time)}</td><td>{displayValue(r.provider_aqi)}</td><td>{displayValue(r.sub_index)}</td><td>{r.provider_aqi_scheme}</td></tr>)}</tbody></table></div>{!data.rows.length && <p className="p-3 text-xs text-muted">Không có dữ liệu đã công bố trong phạm vi này.</p>}{data.next_cursor && <button className="mt-2 min-h-9 rounded border border-border px-3 text-xs text-accent" onClick={() => setCursor(data.next_cursor!)}>Trang tiếp theo</button>}</>}
    </div>}
  </section>
}
