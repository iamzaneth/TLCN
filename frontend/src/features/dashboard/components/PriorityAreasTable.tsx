import { useEffect, useMemo, useState } from 'react'
import { authenticatedFetch } from '../../../auth/client'
import { Button } from '../../../components/ui/Button'
import { ExportActions } from '../../../components/ui/ExportActions'

type Row = { province_code: string; province_name: string; year: number; annual_pm25: number | null; rank: number | null; who_level: string | null; previous_year_pm25: number | null; delta: number | null; delta_percent: number | null; valid_samples: number; expected_samples: number | null; coverage: number | null; eligible: boolean; reasons: string[] }
type Result = { year: number; years: number[]; rows: Row[]; source: string; timeline_id: string; compatibility_id: string; release_ids: string[]; aggregation_method: string; quality_policy: string; limitations: string }
const reasons: Record<string, string> = { no_data: 'Không có mẫu', incomplete_samples: 'Thiếu mẫu trong năm', unpublished_or_withdrawn_scope: 'Kỳ chưa công bố hoặc đã thu hồi', incompatible_series_or_method: 'Chuỗi hoặc phương pháp không tương thích', unsupported_contract: 'Đơn vị hoặc độ phân giải chưa được hỗ trợ', duplicate_or_off_grid: 'Mẫu trùng hoặc sai mốc', year_incomplete: 'Năm chưa kết thúc' }
const who: Record<string, string> = { AQG: 'Đạt AQG', 'IT-4': 'Đạt IT-4', 'IT-3': 'Đạt IT-3', 'IT-2': 'Đạt IT-2', 'IT-1': 'Đạt IT-1', 'above-IT-1': 'Cao hơn IT-1' }
const number = (value: number | null) => value === null ? '—' : value.toLocaleString('vi-VN', { maximumFractionDigits: 2 })

export function PriorityAreasTable() {
  const [year, setYear] = useState<number | null>(null)
  const [attempt, retry] = useState(0)
  const [state, setState] = useState<{ key: string; data?: Result; error?: string } | null>(null)
  const [availableYears, setAvailableYears] = useState<number[]>([])
  const requestKey = `${year ?? 'default'}:${attempt}`
  const result = state?.key === requestKey ? state.data ?? null : null
  const loading = state?.key !== requestKey
  const error = state?.key === requestKey ? state.error ?? '' : ''
  const [search, setSearch] = useState('')
  const [level, setLevel] = useState('all')
  const [limit, setLimit] = useState('10')
  const [sort, setSort] = useState('desc')
  useEffect(() => {
    const controller = new AbortController()
    authenticatedFetch(`/api/admin/priorities${year === null ? '' : `?year=${year}`}`, { signal: controller.signal })
      .then(async response => { if (!response.ok) { const body = await response.json().catch(() => null); throw new Error(response.status === 422 && typeof body?.detail === 'string' ? body.detail : 'Không tải được dữ liệu CAMS đã công bố.') } return response.json() as Promise<Result> })
      .then(data => { if (!controller.signal.aborted) { setAvailableYears(data.years); setState({ key: requestKey, data }) } })
      .catch(err => { if (!controller.signal.aborted) { setState({ key: requestKey, error: err instanceof Error ? err.message : 'Không tải được dữ liệu.' }) } })
    return () => controller.abort()
  }, [year, requestKey])
  const eligible = useMemo(() => (result?.rows ?? []).filter(row => row.eligible && row.province_name.toLocaleLowerCase('vi').includes(search.toLocaleLowerCase('vi')) && (level === 'all' || row.who_level === level)).sort((a, b) => sort === 'asc' ? a.annual_pm25! - b.annual_pm25! : b.annual_pm25! - a.annual_pm25!), [result, search, level, sort])
  const shown = limit === 'all' ? eligible : eligible.slice(0, Number(limit))
  const excluded = (result?.rows ?? []).filter(row => !row.eligible && row.province_name.toLocaleLowerCase('vi').includes(search.toLocaleLowerCase('vi')))
  const csv = shown.map(row => ({ 'Năm': row.year, 'Hạng': row.rank, 'Mã tỉnh': row.province_code, 'Tỉnh': row.province_name, 'PM2.5 µg/m³': row.annual_pm25, 'WHO 2021': row.who_level, 'Năm trước': row.previous_year_pm25, 'Chênh lệch': row.delta, 'Thay đổi %': row.delta_percent, 'Mẫu hợp lệ': row.valid_samples, 'Mẫu kỳ vọng': row.expected_samples, 'Độ phủ': row.coverage, 'Nguồn': result?.source ?? '', 'Timeline': result?.timeline_id ?? '', 'Phương pháp': result?.aggregation_method ?? '', 'Điều kiện': result?.quality_policy ?? '' }))
  return <section className="rounded-card border border-border bg-surface p-5 shadow-card" aria-label="Khu vực ưu tiên">
    <div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-lg font-semibold text-heading">Khu vực ưu tiên · PM2.5 trung bình năm</h2><p className="mt-1 text-xs text-muted">CAMS là mô hình; mức WHO 2021 là mục tiêu nồng độ, không phải phân loại rủi ro sức khỏe.</p></div><ExportActions fileName={`priority-areas-${result?.year ?? 'cams'}`} csvRows={csv} /></div>
    <div className="mt-4 flex flex-wrap gap-3 text-sm">
      <label>Năm đánh giá <select aria-label="Năm đánh giá" className="filter-select" value={year ?? result?.year ?? ''} disabled={!availableYears.length} onChange={e => setYear(Number(e.target.value))}>{availableYears.map(y => <option key={y} value={y}>{y}</option>)}</select></label>
      <label>Tìm tỉnh <input type="search" className="filter-select" value={search} onChange={e => setSearch(e.target.value)} /></label>
      <label>WHO <select className="filter-select" value={level} onChange={e => setLevel(e.target.value)}><option value="all">Tất cả</option>{Object.entries(who).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <label>Hiển thị <select className="filter-select" value={limit} onChange={e => setLimit(e.target.value)}><option value="5">Top 5</option><option value="10">Top 10</option><option value="all">Tất cả</option></select></label>
      <label>Sắp xếp <select className="filter-select" value={sort} onChange={e => setSort(e.target.value)}><option value="desc">PM2.5 giảm dần</option><option value="asc">PM2.5 tăng dần</option></select></label>
    </div>
    {loading && <p role="status" className="mt-4 text-sm text-muted">Đang tổng hợp dữ liệu năm…</p>}
    {error && <p role="alert" className="mt-4 text-sm text-danger">{error} <Button onClick={() => retry(n => n + 1)}>Thử lại</Button></p>}
    {result && <><p className="mt-4 text-xs text-muted">Năm {result.year} · Nguồn {result.source} · Timeline {result.timeline_id} · {result.rows.filter(r => r.eligible).length}/{result.rows.length} tỉnh đủ điều kiện</p>
      <div className="mt-3 overflow-auto"><table className="data-table w-full min-w-[800px] text-left text-sm"><thead><tr>{['Hạng', 'Tỉnh/thành', 'PM2.5 TB năm (µg/m³)', 'WHO 2021', 'Thay đổi năm trước', 'Độ phủ'].map(h => <th className="p-3" key={h}>{h}</th>)}</tr></thead><tbody>{shown.map(row => <tr key={row.province_code} className="border-t border-border"><td className="p-3">{row.rank}</td><td className="p-3"><a className="text-accent underline" href={`/admin/province/${encodeURIComponent(row.province_code)}`}>{row.province_name}</a></td><td className="p-3">{number(row.annual_pm25)}</td><td className="p-3">{who[row.who_level ?? ''] ?? '—'}</td><td className="p-3">{row.delta === null ? '—' : `${number(row.delta)} µg/m³ (${row.delta_percent === null ? '—' : `${number(row.delta_percent)}%`})`}</td><td className="p-3">{row.coverage === null ? '—' : `${number(row.coverage * 100)}%`} · {row.valid_samples}/{row.expected_samples ?? '—'}</td></tr>)}</tbody></table></div>
      {!shown.length && <p className="p-4 text-sm text-muted">Không có tỉnh đủ điều kiện phù hợp bộ lọc. Xem nhóm chưa đủ điều kiện bên dưới hoặc chọn năm khác.</p>}
      {excluded.length > 0 && <details className="mt-4"><summary className="cursor-pointer text-sm font-medium">Chưa đủ điều kiện ({excluded.length} tỉnh)</summary><div className="mt-2 overflow-auto"><table className="w-full text-left text-xs"><thead><tr><th className="p-2">Tỉnh</th><th className="p-2">Trung bình mẫu sơ bộ</th><th className="p-2">Mẫu hợp lệ / kỳ vọng</th><th className="p-2">Lý do</th></tr></thead><tbody>{excluded.map(row => <tr key={row.province_code} className="border-t border-border"><td className="p-2">{row.province_name}</td><td className="p-2">{number(row.annual_pm25)}</td><td className="p-2">{row.valid_samples}/{row.expected_samples ?? '—'}</td><td className="p-2">{row.reasons.map(r => reasons[r] ?? r).join('; ')}</td></tr>)}</tbody></table></div></details>}
      <details className="mt-4 text-xs text-muted"><summary className="cursor-pointer">Nguồn, phương pháp và giới hạn</summary><p className="mt-2">{result.aggregation_method}</p><p className="mt-2">{result.quality_policy}</p><p className="mt-2">{result.limitations}</p><p className="mt-2">Publication: {result.release_ids.join(', ')} · Phương pháp: {result.compatibility_id}</p><a className="underline" href="https://www.who.int/publications/i/item/9789240034228" target="_blank" rel="noreferrer">WHO Global Air Quality Guidelines 2021</a></details>
    </>}
  </section>
}
