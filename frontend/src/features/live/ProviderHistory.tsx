import { DataTable, TableRegion } from '../../components/ui/DataTable'
import { useEffect, useState } from 'react'
import { goldRead } from '../dashboard/api/goldApi'
import { useWorkspaceActive, useWorkspaceRoute } from '../../services/workspaceActivity'
import { displayValue, localTime } from './model'
import { utcInput, vietnamInput } from '../../utils/dates'
interface Scope { compatibility_id: string; method_version: string; start: string; end: string; withdrawn?: boolean; series: { source_system: string; series_id: string; applicability_profile: string }[] }
interface Catalog { published_timeline_id: string; segments: Scope[] }
interface History { published_timeline_id: string; published_release_ids: string[]; missing_scopes: unknown[]; next_cursor: string | null; rows: { series_id: string; location_id: string; source: string; provider_aqi: number | null; sub_index: number | null; provider_aqi_scheme: string; observation_time: string | null; hour_start_utc: string | null; aqi_date_local?: string; pollutant: string }[] }
function scopeSelection(value: string) {
  try { const row = JSON.parse(value); if (row && ['waqi', 'api_ninjas'].includes(row.source) && ['series_id', 'method_version', 'applicability_profile', 'compatibility_id'].every(k => typeof row[k] === 'string')) return JSON.stringify({ source: row.source, series_id: row.series_id, method_version: row.method_version, applicability_profile: row.applicability_profile, compatibility_id: row.compatibility_id }) } catch {/* Invalid shared selection is ignored. */ }
  return ''
}
function validBound(value: string | null) { if (!value) return ''; const normalized = /[Zz]|[+-]\d{2}:\d{2}$/.test(value) ? value : value + 'Z'; return Number.isFinite(Date.parse(normalized)) ? new Date(normalized).toISOString() : '' }
export function ProviderHistory({ expert = false }: { expert?: boolean }) {
  const active = useWorkspaceActive()
  const route = useWorkspaceRoute(), routeURL = new URL(route, location.origin), search = routeURL.search, initial = new URLSearchParams(search)
  const pathname = routeURL.pathname
  const [open, setOpen] = useState(expert)
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [selection, setSelection] = useState(() => expert ? scopeSelection(initial.get('provider_scope') ?? '') : '')
  const [pollutant, setPollutant] = useState(() => expert && ['pm25', 'pm10', 'o3', 'no2', 'so2', 'co'].includes(initial.get('provider_metric') ?? '') ? initial.get('provider_metric')! : 'pm25')
  const [start, setStart] = useState(() => expert ? validBound(initial.get('provider_start')) : '')
  const [end, setEnd] = useState(() => expert ? validBound(initial.get('provider_end')) : '')
  const [result, setResult] = useState<{ key: string; data: History } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const province = expert ? new URLSearchParams(search).get('provinceCode') : null
  const [paging, setPaging] = useState<{ province: string | null; cursor: string; previous: string[] }>({ province, cursor: '', previous: [] })
  const cursor = paging.province === province ? paging.cursor : '', previous = paging.province === province ? paging.previous : []
  const options = [...new Map(catalog?.segments.filter(s => !s.withdrawn).flatMap(s => s.series.filter(s => ['waqi', 'api_ninjas'].includes(s.source_system)).map(series => {
    const value = { source: series.source_system, series_id: series.series_id, method_version: s.method_version, applicability_profile: series.applicability_profile, compatibility_id: s.compatibility_id }
    return [JSON.stringify(value), value] as const
  })) ?? []).entries()]
  const selected = options.some(([key]) => key === selection) ? selection : ''
  const invalidRange = Boolean(start && end && (!Number.isFinite(Date.parse(start)) || !Number.isFinite(Date.parse(end)) || Date.parse(start) >= Date.parse(end)))
  const params = new URLSearchParams({ ...selected ? JSON.parse(selected) as Record<string, string> : {}, pollutant, limit: '250' })
  if (catalog) params.set('timeline_id', catalog.published_timeline_id)
  if (expert) { params.set('resolution', 'hourly'); if (province && province !== 'all' && /^[a-zA-Z0-9_-]+$/.test(province)) params.set('admin_code', province); if (start) params.set('start', start); if (end) params.set('end', end) }
  if (cursor) params.set('cursor', cursor)
  const key = params.toString()
  const clearPage = () => setPaging({ province, cursor: '', previous: [] })
  useEffect(() => { if (!expert) return; const restore = () => { if (location.pathname !== pathname) return; const p = new URLSearchParams(location.search); setSelection(scopeSelection(p.get('provider_scope') ?? '')); setPollutant(['pm25', 'pm10', 'o3', 'no2', 'so2', 'co'].includes(p.get('provider_metric') ?? '') ? p.get('provider_metric')! : 'pm25'); setStart(validBound(p.get('provider_start'))); setEnd(validBound(p.get('provider_end'))); setPaging({ province: p.get('provinceCode'), cursor: '', previous: [] }) }; window.addEventListener('popstate', restore); return () => window.removeEventListener('popstate', restore) }, [expert, pathname])
  useEffect(() => {
    if (!open || !active) return
    const controller = new AbortController()
    goldRead('provider/history/catalog', controller.signal).then(data => { if (!controller.signal.aborted) { setCatalog(data as Catalog); setError(null) } }, () => { if (!controller.signal.aborted) setError('Chưa tải được danh sách lịch sử trạm.') })
    return () => controller.abort()
  }, [open, attempt, active])
  useEffect(() => {
    if (!open || !catalog || !selected || invalidRange || !active) return
    const controller = new AbortController()
    goldRead(`provider/history?${key}`, controller.signal).then(data => { if (!controller.signal.aborted) { setResult({ key, data: data as History }); setError(null) } }, () => { if (!controller.signal.aborted) { setResult(null); setError('Chưa tải được lịch sử đã chọn. Hãy thử lại hoặc thu hẹp khoảng thời gian.') } })
    return () => controller.abort()
  }, [open, catalog, selected, key, invalidRange, attempt, active])
  useEffect(() => {
    if (!expert || !active) return
    const url = new URL(window.location.href)
    for (const [key, value] of Object.entries({ provider_scope: selection, provider_metric: pollutant, provider_start: start, provider_end: end })) { if (value) url.searchParams.set(key, value); else url.searchParams.delete(key) }
    if (url.search !== window.location.search) { window.history.replaceState(null, '', url.pathname + url.search); window.dispatchEvent(new Event('expert:scope')) }
  }, [expert, selection, pollutant, start, end, active])
  const data = result?.key === key && !invalidRange ? result.data : null
  const download = () => {
    if (!data) return
    const cell = (value: unknown) => { let text = String(value ?? ''); if (typeof value !== 'number' && /^[=+@-]/.test(text)) text = "'" + text; return '"' + text.replaceAll('"', '""') + '"' }
    const rows = [['metadata', JSON.stringify({ timeline: data.published_timeline_id, releases: data.published_release_ids, filters: params.toString(), exportScope: 'current_page', timezone: 'UTC timestamps; display UTC+7' })], ['series_id', 'location_id', 'source', 'pollutant', 'hour_start_utc', 'observation_time', 'provider_aqi', 'sub_index', 'provider_aqi_scheme'], ...data.rows.map(r => [r.series_id, r.location_id, r.source, r.pollutant, r.hour_start_utc, r.observation_time, r.provider_aqi, r.sub_index, r.provider_aqi_scheme])]
    const url = URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(cell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' })), a = document.createElement('a'); a.href = url; a.download = `provider-history-page-${Date.now()}.csv`; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <section className="rounded-card border border-border bg-surface p-3">
    <button aria-expanded={open} className="min-h-9 text-sm font-semibold text-accent" onClick={() => setOpen(v => !v)}>Lịch sử trạm và điểm đại diện {open ? '−' : '+'}</button>
    {open && <div className="mt-2">
      <p className="mb-2 text-xs text-muted">Dữ liệu từ nhà cung cấp, tách biệt với mô hình CAMS.{expert && ' Tra cứu snapshot theo giờ; AQI nguồn không phải nồng độ. Khoảng thời gian có mốc kết thúc loại trừ (không bao gồm mốc đến).'}</p>
      {error && <p role="alert" className="my-2 text-sm text-danger">{error} <button className="underline" onClick={() => { setError(null); setAttempt(v => v + 1) }}>Thử lại lịch sử provider</button>
      </p>}
      {!catalog && !error && <p role="status" className="text-xs text-muted">Đang tải danh sách lịch sử…</p>}
      {catalog && <div className="flex flex-wrap items-end gap-3 text-xs">
        <label>Nguồn và trạm <select className="ml-2 max-w-full rounded border border-border p-2" value={selected} onChange={e => { setSelection(e.target.value); setError(null); clearPage() }}>
          <option value="">Chọn nguồn và trạm</option>{options.map(([value, scope]) =>
            <option key={value} value={value}>{scope.source} · {scope.series_id} · {scope.method_version}</option>)}</select>
        </label>
        <label>Chất <select value={pollutant} className="ml-2 rounded border border-border p-2" onChange={e => { setPollutant(e.target.value); setError(null); clearPage() }}>{['pm25', 'pm10', 'o3', 'no2', 'so2', 'co'].map(p =>
          <option key={p}>{p}</option>)}</select>
        </label>
        {expert && <>
          <label>Từ giờ Việt Nam<input type="datetime-local" aria-label="Provider từ giờ Việt Nam" className="ml-2 rounded border border-border p-2" value={vietnamInput(start)} onChange={e => { setStart(e.target.value ? validBound(utcInput(e.target.value)) : ''); setError(null); clearPage() }} />
          </label>
          <label>Đến giờ Việt Nam (loại trừ)<input type="datetime-local" aria-label="Provider đến giờ Việt Nam" className="ml-2 rounded border border-border p-2" value={vietnamInput(end)} onChange={e => { setEnd(e.target.value ? validBound(utcInput(e.target.value)) : ''); setError(null); clearPage() }} />
          </label>
        </>}
      </div>}
      {catalog && !options.length && <p className="my-3 text-xs text-muted">Chưa có chuỗi lịch sử provider đã công bố.</p>}
      {selection && !selected && catalog && <p role="status" className="my-3 text-xs text-muted">Chuỗi trong liên kết chưa khả dụng ở phiên công bố hiện tại. Chọn lại nguồn và trạm.</p>}
      {invalidRange && <p role="alert" className="my-3 text-xs text-danger">Mốc đến phải sau mốc bắt đầu.</p>}
      {selected && !data && !error && !invalidRange && <p role="status" className="my-3 text-xs text-muted">Đang tải dữ liệu lịch sử…</p>}
      {data && <>
        <p className="my-2 text-xs text-muted">{data.rows.length} bản ghi{expert && province && province !== 'all' ? ` · lọc tỉnh ${province}` : ''} · Phiên {data.published_timeline_id}</p>{!!data.missing_scopes?.length && <p className="my-2 text-xs text-highlight">Có {data.missing_scopes.length} khoảng chưa công bố trong phạm vi truy vấn; bảng không đại diện độ phủ đầy đủ.</p>}<TableRegion className="max-h-72" label="Lịch sử AQI nhà cung cấp">
          <DataTable className="min-w-[760px]">
            <thead>
              <tr>
                <th>Địa điểm</th>
                <th>Nguồn</th>
                <th>Thời gian dữ liệu · UTC+7</th>
                <th>Giờ quan trắc · UTC+7</th>
                <th data-align="right">AQI nguồn</th>
                <th data-align="right">AQI chất</th>
                <th>Phương pháp nguồn</th>
              </tr>
            </thead>
            <tbody>{data.rows.map((r, i) =>
              <tr key={`${r.series_id}:${r.hour_start_utc}:${i}`}>
                <td className="max-w-44 wrap-anywhere" title={r.location_id}>{r.location_id}</td>
                <td>{r.source}</td>
                <td>{localTime(r.hour_start_utc)}</td>
                <td>{localTime(r.observation_time)}</td>
                <td data-align="right">{displayValue(r.provider_aqi)}</td>
                <td data-align="right">{displayValue(r.sub_index)}</td>
                <td>{r.provider_aqi_scheme}</td>
              </tr>)}{!data.rows.length && <tr><td colSpan={7} data-empty>Không có dữ liệu trong phạm vi đã chọn.</td></tr>}</tbody>
          </DataTable>
        </TableRegion><div className="mt-2 flex flex-wrap gap-3">{expert && <>
          <button className="min-h-9 rounded border border-border px-3 text-xs text-accent" onClick={download}>CSV trang hiện tại ({data.rows.length} dòng)</button>
          <button disabled={!previous.length} className="min-h-9 rounded border border-border px-3 text-xs text-accent" onClick={() => { setPaging({ province, cursor: previous.at(-1) ?? '', previous: previous.slice(0, -1) }) }}>Trang trước</button>
        </>}
          {data.next_cursor && <button className="min-h-9 rounded border border-border px-3 text-xs text-accent" onClick={() => { setPaging({ province, cursor: data.next_cursor!, previous: [...previous, cursor] }) }}>Trang tiếp theo</button>}</div>
      </>}
    </div>}
  </section>
}
