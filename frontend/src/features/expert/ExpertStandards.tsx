import { useEffect, useState } from 'react'
import { authenticatedFetch } from '../../auth/client'
import { metricName, statisticalNumber } from './formatting'
import { ExpertDataTable, type ExpertColumn } from './ExpertDataTable'
interface Threshold { pollutant: string; period: string; limit: number; unit: string; effective_start: string; effective_end: string | null; source: string }
interface Registry { regulation: string; version: string; thresholds: Threshold[] }
const periods: Record<string, string> = { '1h': '1 giờ', '8h': '8 giờ', '24h': '24 giờ', annual: 'Năm' }
const thresholdColumns: ExpertColumn<Threshold>[] = [
  { key: 'pollutant', label: 'Chất', width: 130, rowHeader: true, value: r => metricName(r.pollutant) },
  { key: 'period', label: 'Kỳ trung bình', width: 130, value: r => periods[r.period] ?? r.period },
  { key: 'limit', label: 'Ngưỡng', width: 120, align: 'right', value: r => statisticalNumber(r.limit) },
  { key: 'unit', label: 'Đơn vị', width: 110, value: r => r.unit },
  { key: 'start', label: 'Từ ngày', width: 130, value: r => r.effective_start },
  { key: 'end', label: 'Đến trước ngày', width: 140, tooltip: 'Mốc kết thúc hiệu lực loại trừ; —: danh mục không ghi ngày kết thúc.', value: r => r.effective_end ?? '—' },
  { key: 'eligibility', label: 'Tương thích CAMS tháng', width: 205, value: () => 'Chưa đủ điều kiện' },
  { key: 'source', label: 'Nguồn', width: 100, value: r => <a href={r.source} target="_blank" rel="noreferrer">Văn bản ↗</a> },
]
export function ExpertStandards() {
  const [registry, setRegistry] = useState<Registry | null>(null), [error, setError] = useState(''), [search, setSearch] = useState(''), [pollutant, setPollutant] = useState('pm25'), [period, setPeriod] = useState('24h'), [evaluated, setEvaluated] = useState(false), [attempt, setAttempt] = useState(0)
  useEffect(() => { const c = new AbortController(); authenticatedFetch('/api/expert/standards', { signal: c.signal }).then(async r => { if (!r.ok) throw new Error('Chưa tải được danh mục quy chuẩn.'); const data = await r.json() as Registry; if (!Array.isArray(data.thresholds) || typeof data.regulation !== 'string') throw new Error('Danh mục quy chuẩn chưa hợp lệ. Vui lòng thử lại.'); return data }).then(data => { if (!c.signal.aborted) setRegistry(data) }).catch(e => { if (!c.signal.aborted) setError(e.message) }); return () => c.abort() }, [attempt])
  const rows = registry?.thresholds.filter(r => `${metricName(r.pollutant)} ${r.pollutant} ${r.period} ${periods[r.period]}`.toLowerCase().includes(search.toLowerCase())) ?? []
  return <section className="ex-panel"><div className="ex-section-heading"><div><p className="ex-eyebrow">ĐIỀU KIỆN PHƯƠNG PHÁP</p><h2>Chưa đủ điều kiện kết luận vượt QCVN</h2></div><span className="ex-badge">{registry?.regulation ?? 'Danh mục quy chuẩn'}</span></div>
    <p className="ex-note">Giá trị CAMS tổng hợp tháng chưa chứng minh đủ kỳ trung bình, thể tích tham chiếu và độ đầy đủ mẫu để đối chiếu quy chuẩn. Dữ liệu mô hình không phải quan trắc pháp quy.</p>
    {error && <p role="alert">{error} <button onClick={() => { setError(''); setAttempt(n => n + 1) }}>Thử lại quy chuẩn</button></p>}
    {!registry && !error && <p role="status">Đang tải quy chuẩn…</p>}
    {registry && <><div className="ex-filter-grid"><label>Chất cần kiểm tra<select value={pollutant} onChange={e => { setPollutant(e.target.value); setEvaluated(false) }}>{[...new Set(registry.thresholds.map(r => r.pollutant))].map(p => <option key={p} value={p}>{metricName(p)}</option>)}</select></label><label>Kỳ trung bình<select value={period} onChange={e => { setPeriod(e.target.value); setEvaluated(false) }}>{Object.entries(periods).map(([p, name]) => <option key={p} value={p}>{name}</option>)}</select></label><div className="ex-align-end"><button className="ex-primary" onClick={() => setEvaluated(true)}>Kiểm tra tương thích</button></div></div>
      {evaluated && <div className="ex-notice" role="status"><strong>Insufficient data for regulatory comparison</strong><p>{metricName(pollutant)} · {periods[period]} · {registry.regulation}. {registry.thresholds.some(r => r.pollutant === pollutant && r.period === period) ? 'Có ngưỡng trong danh mục; còn thiếu kỳ trung bình được xác minh, thể tích tham chiếu, độ đầy đủ mẫu và điều kiện áp dụng cho mô hình.' : 'Không có ngưỡng cho chất và kỳ trung bình này trong danh mục đã xác minh.'} Không kết luận đạt chuẩn hoặc vượt chuẩn.</p></div>}
      <label className="ex-search-standards">Tìm trong bảng quy chuẩn<input type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="PM2.5, 24 giờ…" /></label><ExpertDataTable columns={thresholdColumns} rows={rows} rowKey={r => `${r.pollutant}:${r.period}:${r.effective_start}`} caption={`${registry.regulation} · ${registry.version} · Mốc kết thúc hiệu lực loại trừ`} empty="Không có ngưỡng khớp tìm kiếm." /><a href={registry.thresholds[0]?.source} target="_blank" rel="noreferrer">Văn bản nguồn · QCVN 05:2023/BTNMT ↗</a></>}
  </section>
}
