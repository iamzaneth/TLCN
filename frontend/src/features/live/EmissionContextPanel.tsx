import { useEffect, useMemo, useState } from 'react'
import type { LiveLocation } from './types'
import type { ExplorerProvince } from './locationGroups'
import { sourceName } from '../emissions/presentation'

export type ClimateTraceSource = { source_id: string; sector: string; subsector: string; quantity: number | null; unit: string | null; unit_status?: string; latitude: number; longitude: number; distance_km?: number; location_recorded_from_year: number; period_status: string; province_name?: string | null }
type Result = { release_id: string; records: number; records_without_position_national?: number | null; national_records?: number; position_coverage: string; note: string; rows: ClimateTraceSource[] }
type Catalog = { years: number[]; sectors: string[] }
type Props = { location: LiveLocation | null; province: ExplorerProvince | null; onLayer: (rows: ClimateTraceSource[], enabled: boolean, center?: [number, number], radius?: number) => void }
const labels = { co2: 'CO₂', pm2_5: 'PM2.5', so2: 'SO₂' }
const sectorName = (value: string) => value.replaceAll('_', ' ').replaceAll('-', ' ')

export function EmissionContextPanel({ location, province, onLayer }: Props) {
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [catalogError, setCatalogError] = useState(false)
  const [pollutant, setPollutant] = useState<keyof typeof labels>('pm2_5')
  const [year, setYear] = useState(2026)
  const [sector, setSector] = useState('')
  const [radius, setRadius] = useState(10)
  const [showMap, setShowMap] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState<{ key: string; data?: Result; loading?: boolean; error?: string } | null>(null)
  const isNearby = location?.source === 'waqi'
  const provinceCode = isNearby ? null : location?.province_code ?? province?.code ?? null
  const canQuery = isNearby ? Boolean(location?.mapped && location.latitude != null && location.longitude != null && location.verification_status !== 'invalid') : Boolean(provinceCode)
  const queryKey = useMemo(() => `${location?.id ?? ''}/${provinceCode ?? ''}/${pollutant}/${year}/${sector}/${radius}`, [location?.id, provinceCode, pollutant, year, sector, radius])
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/public/emissions/catalog', { signal: controller.signal }).then(response => {
      if (!response.ok) throw new Error()
      return response.json() as Promise<Catalog>
    }).then(data => { if (!controller.signal.aborted) { setCatalog(data); setCatalogError(false) } }).catch(() => { if (!controller.signal.aborted) setCatalogError(true) })
    return () => controller.abort()
  }, [attempt])
  useEffect(() => {
    if (!canQuery || !catalog) { onLayer([], false); return }
    if (!catalog.years.includes(year)) return
    const controller = new AbortController()
    const params = new URLSearchParams({ year: String(year), pollutant, ...(sector ? { sector } : {}) })
    const path = isNearby && location?.latitude != null && location.longitude != null
      ? `nearby?${new URLSearchParams({ ...Object.fromEntries(params), latitude: String(location.latitude), longitude: String(location.longitude), radius_km: String(radius) })}`
      : `provinces/${encodeURIComponent(provinceCode!)}/sources?${params}`
    fetch(`/api/public/emissions/${path}`, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Không tải được dữ liệu phát thải trong khu vực này.')
      return await response.json() as Result
    }).then(data => { if (!controller.signal.aborted) setState({ key: queryKey, data }) })
      .catch(error => { if (!controller.signal.aborted) setState({ key: queryKey, error: error instanceof Error ? error.message : 'Truy vấn thất bại.' }) })
    return () => controller.abort()
  }, [canQuery, catalog, year, pollutant, sector, isNearby, location?.latitude, location?.longitude, provinceCode, radius, queryKey, onLayer, attempt])
  useEffect(() => {
    const result = state?.key === queryKey ? state.data : undefined
    const center = isNearby && location?.latitude != null && location.longitude != null ? [location.latitude, location.longitude] as [number, number] : undefined
    onLayer((result?.rows ?? []).map(row => ({ ...row, province_name: isNearby ? null : (province?.name ?? location?.province_name ?? null) })), showMap && Boolean(result?.rows.length), center, isNearby ? radius : undefined)
  }, [state, queryKey, onLayer, showMap, isNearby, location?.latitude, location?.longitude, location?.province_name, province?.name, radius])
  const noPublishedYear = Boolean(canQuery && catalog && !catalog.years.includes(year))
  const result = noPublishedYear ? { key: queryKey, data: { release_id: '', records: 0, position_coverage: 'not_published', note: '', rows: [] } as Result } : state?.key === queryKey ? state : null
  if (!location && !province) return null
  return <section className="rounded-card border border-border bg-surface p-4" aria-labelledby="emission-context-title">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><p className="text-xs font-semibold text-accent">CLIMATE TRACE · DỮ LIỆU KIỂM KÊ</p><h3 id="emission-context-title" className="font-semibold text-heading">{isNearby ? 'Nguồn phát thải được kiểm kê gần trạm' : 'Nguồn phát thải được kiểm kê trong khu vực'}</h3></div>
      <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={showMap} onChange={event => setShowMap(event.target.checked)} />Hiện lớp nguồn trên bản đồ</label>
    </div>
    <div className="mt-3 flex flex-wrap gap-3 text-xs">
      <label>Chất<select className="ml-2 rounded border border-border bg-surface p-2" value={pollutant} onChange={event => setPollutant(event.target.value as keyof typeof labels)}>{Object.entries(labels).map(([key, name]) => <option key={key} value={key}>{name}{key === 'co2' ? ' · khí nhà kính, không phải chỉ số AQI' : ''}</option>)}</select></label>
      <label>Năm phát thải<select className="ml-2 rounded border border-border bg-surface p-2" value={year} onChange={event => setYear(Number(event.target.value))}>{(catalog?.years.length ? catalog.years : [2026]).map(value => <option key={value} value={value}>{value}</option>)}</select></label>
      {catalog?.sectors.length ? <label>Ngành<select className="ml-2 max-w-48 rounded border border-border bg-surface p-2" value={sector} onChange={event => setSector(event.target.value)}><option value="">Tất cả ngành</option>{catalog.sectors.map(value => <option key={value} value={value}>{sectorName(value)}</option>)}</select></label> : null}
      {isNearby && <label>Bán kính<select className="ml-2 rounded border border-border bg-surface p-2" value={radius} onChange={event => setRadius(Number(event.target.value))}>{[5, 10, 20, 50].map(value => <option key={value} value={value}>{value} km</option>)}</select></label>}
    </div>
    {!canQuery && <p role="status" className="mt-3 text-xs text-muted">Chưa có tọa độ trạm để tìm nguồn lân cận.</p>}
    {catalogError && <p role="alert" className="mt-3 text-xs text-danger">Chưa tải được dữ liệu phát thải. <button className="underline" onClick={() => setAttempt(value => value + 1)}>Thử lại</button></p>}
    {canQuery && !catalog && !catalogError && <p role="status" className="mt-3 text-xs text-muted">Đang tải danh sách nguồn phát thải…</p>}
    {canQuery && catalog?.years.includes(year) && !result && <p role="status" className="mt-3 text-xs text-muted">Đang tải dữ liệu nguồn phát thải…</p>}
    {result?.error && <p role="alert" className="mt-3 text-xs text-danger">{result.error} <button className="underline" onClick={() => setAttempt(value => value + 1)}>Thử lại</button></p>}
    {result?.data && <>
      <p className="mt-3 text-xs font-medium">{result.data.records} nguồn điểm phù hợp · {labels[pollutant]} · {year}{isNearby ? ` · trong ${radius} km` : ''}</p>
      {!result.data.rows.length && <p role="status" className="mt-2 text-xs text-muted">Chưa có dữ liệu nguồn phát thải phù hợp cho bộ lọc này.</p>}
      {result.data.rows.length > 0 && <ul className="mt-2 max-h-56 divide-y divide-border overflow-auto text-xs">{result.data.rows.slice(0, 30).map(row => <li key={row.source_id} className="py-2"><strong>{sourceName(row.source_id, false, row.subsector, isNearby ? null : province?.name ?? location?.province_name)}</strong> · {sectorName(row.sector)}{row.distance_km != null && ` · ${row.distance_km} km`}{row.quantity != null && row.unit ? ` · ${row.quantity.toLocaleString('vi-VN')} ${row.unit}` : ' · Chưa có đơn vị'}{row.period_status !== 'actual' && <p className="mt-1 text-muted">Kỳ báo cáo chưa hoàn tất</p>}</li>)}</ul>}
      {showMap && result.data.rows.length > 500 && <p className="mt-1 text-xs text-muted">Để giữ bản đồ phản hồi nhanh, lớp marker hiện tối đa 500 nguồn đầu tiên.</p>}
    </>}
  </section>
}
