import { AccountBar } from '../../auth/AccountBar'
import { useEffect, useState } from 'react'
import { readExceedances } from './api'
import { QcvnCatalog } from './QcvnCatalog'

type Candidate = { location_id: string; location_name: string; province_code: string | null; source: string; pollutant: string; value: number | null; native_unit: string | null; observed_at: string | null; collected_at: string | null; measurement_type: string; averaging_basis: string; reasons: string[]; publication_id: string | null }
type Analysis = { candidate_count: number; eligible_count: number; eligible_percentage: number | null; exceeding_locations: number | null; exceeding_windows: number | null; exceeding_days: number | null; candidates: Candidate[]; total: number; scope: string; reasons: Record<string, number>; publication_id: string | null; message: string }
const reasonLabels: Record<string, string> = {
  aqi_is_not_concentration: 'AQI/IAQI là chỉ số, không phải nồng độ',
  unverified_reference_volume: 'Chưa xác minh thể tích khí chuẩn 25°C, 760 mmHg',
  unverified_hourly_mean: 'Snapshot chưa được xác minh là trung bình 1 giờ',
  concentration_unavailable: 'Không có nồng độ',
  quality_failure: 'Không đạt kiểm tra chất lượng nguồn',
  native_model_samples_not_validated_interval_means: 'Mẫu mô hình chưa có giá trị trung bình khoảng thời gian được xác minh',
}
const fmt = (v: number | null | undefined) => v == null ? 'Chưa xác định' : v.toLocaleString('vi-VN')
const localDate = (d: Date) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d)
const sourceName = (source: string) => source === 'cams' ? 'Mô hình CAMS' : source === 'waqi' ? 'WAQI · Chỉ số' : 'API Ninjas · Điểm đại diện'
const clock = (value: string) => value.length === 10 ? value : new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short', timeStyle: 'short' }).format(new Date(value))
const control = 'min-h-10 min-w-0 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm'

export default function ExceedanceDashboard({ role }: { role: 'admin' | 'expert' }) {
  const [mode, setMode] = useState('live')
  const [start, setStart] = useState(() => localDate(new Date(Date.now() - 6 * 86400000)))
  const [end, setEnd] = useState(() => localDate(new Date()))
  const [period, setPeriod] = useState('24h')
  const [policy, setPolicy] = useState('retrospective')
  const [source, setSource] = useState('')
  const [pollutant, setPollutant] = useState('pm25')
  const [province, setProvince] = useState('')
  const [sort, setSort] = useState('location')
  const [offset, setOffset] = useState(0)
  const [data, setData] = useState<Analysis | null>(null)
  const [selected, setSelected] = useState<Candidate | null>(null)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const query = new URLSearchParams({ mode, start, end, period, policy, sort, offset: String(offset), limit: '50' })
    if (source) query.set('source', source)
    if (pollutant) query.set('pollutant', pollutant)
    if (province) query.set('province_code', province)
    readExceedances<Analysis>(`/summary?${query}`, controller.signal)
      .then(result => { if (!controller.signal.aborted) { setData(result); setError('') } })
      .catch(error => { if (!controller.signal.aborted) setError(error.message) })
    return () => controller.abort()
  }, [mode, start, end, period, policy, source, pollutant, province, sort, offset, retry])
  function change(fn: () => void) { fn(); setOffset(0); setData(null); setSelected(null); setError('') }
  return <main className={`mx-auto max-w-[1440px] space-y-6 text-heading ${role === 'admin' ? 'px-4 py-5 sm:px-8 sm:py-7' : 'pb-6'}`}>
    {role === 'admin' && <nav className="flex flex-wrap items-center gap-4 text-sm" aria-label="Điều hướng phân tích"><a className="text-accent underline" href="/admin">Tổng quan quản lý</a><div className="ml-auto"><AccountBar /></div></nav>}
    <header className="flex flex-wrap items-baseline justify-between gap-3">
      <div><h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Đối chiếu QCVN</h1><p className="mt-2 text-sm text-muted sm:text-base">Tra cứu giới hạn nồng độ và kiểm tra dữ liệu có đủ điều kiện đối chiếu.</p></div>
      <a className="text-sm text-accent underline underline-offset-4" href={`/${role}/exceedances`}>Đối chiếu CAMS lịch sử</a>
    </header>
    <QcvnCatalog />
    <section className="rounded-xl border border-border bg-surface p-4" aria-label="Bộ lọc phân tích">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm">Dữ liệu<select aria-label="Dữ liệu" className={control} value={mode} onChange={e => change(() => { setMode(e.target.value); setSource('') })}><option value="live">Live · Mới nhất</option><option value="historical">Lịch sử · CAMS</option></select></label>
        <label className="text-sm">Từ ngày<input className={control} type="date" value={start} onChange={e => change(() => setStart(e.target.value))} /></label>
        <label className="text-sm">Đến ngày<input className={control} type="date" value={end} onChange={e => change(() => setEnd(e.target.value))} /></label>
        <label className="text-sm">Chất ô nhiễm<select className={control} value={pollutant} onChange={e => change(() => setPollutant(e.target.value))}><option value="">Tất cả chất hỗ trợ</option>{['pm25', 'pm10', 'so2', 'no2', 'o3', 'co', 'tsp'].map(p => <option key={p} value={p}>{p === 'pm25' ? 'PM2.5' : p.toUpperCase()}</option>)}</select></label>
        <label className="text-sm">Kỳ trung bình<select className={control} value={period} onChange={e => change(() => setPeriod(e.target.value))}><option value="1h">1 giờ</option><option value="8h">8 giờ · Cửa sổ trượt phân tích</option><option value="24h">24 giờ · Ngày Việt Nam</option><option value="annual">Năm · Cần đủ năm</option></select></label>
        <label className="text-sm">Nguồn<select aria-label="Nguồn" className={control} value={source} onChange={e => change(() => setSource(e.target.value))}><option value="">Tất cả trong chế độ</option>{(mode === 'live' ? ['waqi', 'api_ninjas'] : ['cams']).map(s => <option key={s} value={s}>{sourceName(s)}</option>)}</select></label>
        <label className="text-sm">Mã tỉnh<input className={control} placeholder="Tất cả tỉnh" value={province} onChange={e => change(() => setProvince(e.target.value))} /></label>
        <label className="text-sm">Chính sách<select className={control} value={policy} onChange={e => change(() => setPolicy(e.target.value))}><option value="retrospective">Đối chiếu hồi cứu</option><option value="applicable">Có hiệu lực tại thời điểm đánh giá</option></select></label>
      </div>
      <p className="mt-3 text-sm text-muted">{policy === 'retrospective' ? 'Đối chiếu hồi cứu theo QCVN 05:2023/BTNMT; không xác định vi phạm pháp luật trong quá khứ.' : 'Áp dụng từ 12/09/2023; quy chuẩn trước thời điểm này chưa được hỗ trợ.'}</p>
      <p className="mt-2 text-xs text-muted">{mode === 'live' ? 'Live dùng dữ liệu gần nhất; tần suất cập nhật không đồng nghĩa với kỳ trung bình.' : 'Historical sử dụng dữ liệu mô hình CAMS; ngày thiếu dữ liệu chưa thể đánh giá.'}</p>
    </section>
    {error ? <div role="alert" className="rounded-xl border border-border p-4"><p>{error}</p><button className="mt-2 text-accent underline" onClick={() => setRetry(v => v + 1)}>Thử lại</button></div> : !data ? <p role="status">Đang kiểm tra tính phù hợp của dữ liệu…</p> : <>
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Tổng hợp đánh giá">
        {[["Bản ghi ứng viên", data.candidate_count], ["Đủ điều kiện đối chiếu", data.eligible_count], ["Địa điểm vượt ngưỡng", data.exceeding_locations], ["Cửa sổ vượt ngưỡng", data.exceeding_windows], ["Tỷ lệ đủ điều kiện (%)", data.eligible_percentage], ["Ngày có trung bình 24 giờ vượt ngưỡng", data.exceeding_days]].map(([label, value]) => <article key={label} className="rounded-xl border border-border bg-surface p-4"><p className="text-sm text-muted">{label}</p><p className="mt-2 text-xl font-semibold">{fmt(value as number | null)}</p></article>)}
      </section>
      <section role="status" className="rounded-xl border border-border bg-surface p-5"><h2 className="font-semibold">{data.message}</h2><p className="mt-2 text-sm text-muted">Chưa đủ dữ liệu để kết luận kết quả có đáp ứng quy chuẩn hay không.</p></section>
      <section className="rounded-xl border border-border bg-surface p-4"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold">Địa điểm và dữ liệu được xem xét</h2><label className="text-sm">Sắp xếp <select className={control} value={sort} onChange={e => change(() => setSort(e.target.value))}><option value="location">Địa điểm</option><option value="pollutant">Chất ô nhiễm</option><option value="source">Nguồn</option></select></label></div>
        <p className="my-3 text-xs text-muted">Đơn vị gốc có thể khác µg/Nm³ nên chưa thể so sánh trực tiếp với quy chuẩn.</p>
        <div className="max-h-[32rem] overflow-auto"><table className="w-full min-w-[720px] text-left text-sm"><thead className="sticky top-0 bg-surface"><tr>{['Địa điểm', 'Chất / nguồn', 'Nồng độ gốc', 'Thời điểm', 'Đánh giá'].map(h => <th className="p-3" key={h}>{h}</th>)}</tr></thead><tbody>{data.candidates.map((c, i) => <tr className="border-t border-border" key={`${c.location_id}-${c.pollutant}-${i}`}><td className="p-3"><button className="text-accent underline" onClick={() => setSelected(c)}>{c.location_name}</button></td><td className="p-3">{c.pollutant.toUpperCase()}<br /><span className="text-xs text-muted">{sourceName(c.source)}</span></td><td className="p-3">{c.value == null ? '—' : `${fmt(c.value)} ${c.native_unit ?? ''}`}</td><td className="p-3">{c.observed_at ? clock(c.observed_at) : (c.collected_at ? `Thu thập: ${clock(c.collected_at)}` : 'Không có thời điểm')}</td><td className="p-3">Không đủ dữ liệu đánh giá</td></tr>)}</tbody></table></div>
        {!data.total && <p className="p-4 text-muted">Không có bản ghi ứng viên trong phạm vi này.</p>}
        <div className="mt-4 flex flex-wrap items-center gap-4 text-sm"><button disabled={!offset} onClick={() => { setData(null); setOffset(Math.max(0, offset - 50)) }}>Trang trước</button><span>{offset + (data.total ? 1 : 0)}–{Math.min(offset + 50, data.total)} / {data.total}</span><button disabled={offset + 50 >= data.total} onClick={() => { setData(null); setOffset(offset + 50) }}>Trang sau</button></div>
      </section>
      {selected && <section className="rounded-xl border border-border bg-surface p-5" aria-label="Chi tiết địa điểm"><button className="float-right text-sm text-accent" onClick={() => setSelected(null)}>Đóng</button><h2 className="font-semibold">{selected.location_name} · {selected.pollutant.toUpperCase()}</h2><p className="mt-2 text-sm">{sourceName(selected.source)} · {selected.averaging_basis}</p><ul className="mt-3 list-inside list-disc text-sm">{selected.reasons.map(r => <li key={r}>{reasonLabels[r] ?? r}</li>)}</ul><p className="mt-3 text-sm text-muted">Chưa đủ dữ liệu tương thích để so sánh với quy chuẩn.</p>{selected.province_code && <a className="mt-3 inline-block text-sm text-accent underline" href={`/${role}/province/${encodeURIComponent(selected.province_code)}`}>Mở chi tiết tỉnh / bản đồ</a>}</section>}
      <section className="rounded-xl border border-border bg-surface p-4"><h2 className="font-semibold">Chẩn đoán độ phù hợp</h2>{Object.entries(data.reasons).map(([reason, count]) => <div className="my-3" key={reason}><div className="flex justify-between gap-3 text-sm"><span>{reasonLabels[reason] ?? reason}</span><span>{count}</span></div><progress aria-label={reasonLabels[reason] ?? reason} className="mt-1 h-2 w-full" max={data.candidate_count || 1} value={count} /></div>)}</section>
    </>}
  </main>
}
