import { useEffect, useState } from 'react'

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

export default function ExceedanceDashboard({ admin = false }: { admin?: boolean }) {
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
  const [day, setDay] = useState('')
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const query = new URLSearchParams({ mode, start, end, period, policy, sort, offset: String(offset), limit: '50' })
    if (source) query.set('source', source)
    if (pollutant) query.set('pollutant', pollutant)
    if (province) query.set('province_code', province)
    fetch(`/api/exceedances/summary?${query}`, { signal: controller.signal }).then(async response => {
      if (!response.ok) { const body = await response.json(); throw new Error(typeof body.detail === 'string' ? body.detail : 'Bộ lọc không hợp lệ. Kiểm tra ngày và nguồn dữ liệu.') }
      return response.json()
    }).then(result => { setData(result); setError('') }).catch(e => { if (e.name !== 'AbortError') setError(e.message) })
    return () => controller.abort()
  }, [mode, start, end, period, policy, source, pollutant, province, sort, offset, retry])
  function change(fn: () => void) { fn(); setOffset(0); setData(null); setSelected(null); setDay(''); setError('') }
  const role = admin ? 'admin' : 'user'
  const days: string[] = []
  if (start && end) {
    for (let t = Date.parse(`${start}T00:00:00Z`); t <= Date.parse(`${end}T00:00:00Z`) && days.length < 367; t += 86400000) days.push(new Date(t).toISOString().slice(0, 10))
  }
  return <main className="mx-auto max-w-[1600px] space-y-6 p-4 text-heading md:p-8">
    <nav className="flex flex-wrap gap-4 text-sm" aria-label="Điều hướng dashboard"><a className="text-accent underline" href={`/${role}`}>Tổng quan / Bản đồ</a><a className="text-accent underline" href={`/${role}?mode=historical`}>Lịch sử Gold</a><span aria-current="page">Vượt ngưỡng quy chuẩn</span></nav>
    <header><p className="text-sm text-muted">QCVN 05:2023/BTNMT · Công cụ hỗ trợ phân tích</p><h1 className="mt-1 text-2xl font-semibold">{admin ? 'Phân tích vượt ngưỡng quy chuẩn' : 'Vượt ngưỡng quy chuẩn'}</h1><p className="mt-2 text-sm text-muted">Những địa điểm nào có dấu hiệu vượt ngưỡng và khi nào? Chỉ kết luận khi nồng độ, đơn vị và kỳ trung bình tương thích.</p></header>
    <section className="rounded-xl border border-border bg-surface p-4" aria-label="Bộ lọc phân tích">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm">Dữ liệu<select aria-label="Dữ liệu" className={control} value={mode} onChange={e => change(() => { setMode(e.target.value); setSource('') })}><option value="live">Live · Thế hệ mới nhất</option><option value="historical">Historical · Gold đã công bố</option></select></label>
        <label className="text-sm">Từ ngày<input className={control} type="date" value={start} onChange={e => change(() => setStart(e.target.value))} /></label>
        <label className="text-sm">Đến ngày<input className={control} type="date" value={end} onChange={e => change(() => setEnd(e.target.value))} /></label>
        <label className="text-sm">Chất ô nhiễm<select className={control} value={pollutant} onChange={e => change(() => setPollutant(e.target.value))}><option value="">Tất cả chất hỗ trợ</option>{['pm25', 'pm10', 'so2', 'no2', 'o3', 'co', 'tsp'].map(p => <option key={p} value={p}>{p === 'pm25' ? 'PM2.5' : p.toUpperCase()}</option>)}</select></label>
        <label className="text-sm">Kỳ trung bình<select className={control} value={period} onChange={e => change(() => setPeriod(e.target.value))}><option value="1h">1 giờ</option><option value="8h">8 giờ · Cửa sổ trượt phân tích</option><option value="24h">24 giờ · Ngày Việt Nam</option><option value="annual">Năm · Cần đủ năm</option></select></label>
        <label className="text-sm">Nguồn<select aria-label="Nguồn" className={control} value={source} onChange={e => change(() => setSource(e.target.value))}><option value="">Tất cả trong chế độ</option>{(mode === 'live' ? ['waqi', 'api_ninjas'] : ['cams']).map(s => <option key={s} value={s}>{sourceName(s)}</option>)}</select></label>
        <label className="text-sm">Mã tỉnh<input className={control} placeholder="Tất cả tỉnh" value={province} onChange={e => change(() => setProvince(e.target.value))} /></label>
        <label className="text-sm">Chính sách<select className={control} value={policy} onChange={e => change(() => setPolicy(e.target.value))}><option value="retrospective">Đối chiếu hồi cứu</option><option value="applicable">Có hiệu lực tại thời điểm đánh giá</option></select></label>
      </div>
      <p className="mt-3 text-sm text-muted">{policy === 'retrospective' ? 'Đối chiếu hồi cứu theo QCVN 05:2023/BTNMT; không kết luận vi phạm pháp luật trong quá khứ.' : 'Chỉ hỗ trợ từ 12/09/2023; chưa xác minh các quy chuẩn trước đó.'}</p>
      <p className="mt-2 text-xs text-muted">{mode === 'live' ? 'Live chỉ kiểm tra thế hệ snapshot mới nhất trong khoảng ngày chọn. Nhịp thu thập mỗi giờ không xác nhận trung bình 1 giờ.' : 'Gold: thống kê mẫu CAMS đã công bố, không phải quan trắc tại trạm. Ngày chưa công bố giữ trạng thái chưa biết.'}</p>
    </section>
    {error ? <div role="alert" className="rounded-xl border border-border p-4"><p>{error}</p><button className="mt-2 text-accent underline" onClick={() => setRetry(v => v + 1)}>Thử lại</button></div> : !data ? <p role="status">Đang kiểm tra tính phù hợp của dữ liệu…</p> : <>
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Tổng hợp đánh giá">
        {[["Bản ghi ứng viên", data.candidate_count], ["Đủ điều kiện đối chiếu", data.eligible_count], ["Địa điểm vượt ngưỡng", data.exceeding_locations], ["Cửa sổ vượt ngưỡng", data.exceeding_windows], ...(admin ? [["Tỷ lệ đủ điều kiện (%)", data.eligible_percentage], ["Ngày có trung bình 24 giờ vượt ngưỡng", data.exceeding_days]] : [])].map(([label, value]) => <article key={label} className="rounded-xl border border-border bg-surface p-4"><p className="text-sm text-muted">{label}</p><p className="mt-2 text-xl font-semibold">{fmt(value as number | null)}</p></article>)}
      </section>
      <section role="status" className="rounded-xl border border-border bg-surface p-5"><h2 className="font-semibold">{data.message}</h2><p className="mt-2 text-sm text-muted">Không đủ dữ liệu đánh giá không có nghĩa là đạt quy chuẩn. Không suy ra thời gian phơi nhiễm từ snapshot hoặc trung bình ngày.</p>{data.publication_id && <p className="mt-2 break-all text-xs">Published Gold timeline: {data.publication_id}</p>}</section>
      <section className="rounded-xl border border-border bg-surface p-4"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold">Địa điểm và dữ liệu được xem xét</h2><label className="text-sm">Sắp xếp <select className={control} value={sort} onChange={e => change(() => setSort(e.target.value))}><option value="location">Địa điểm</option><option value="pollutant">Chất ô nhiễm</option><option value="source">Nguồn</option></select></label></div>
        <p className="my-3 text-xs text-muted">Nồng độ dưới đây giữ đơn vị gốc; chưa được so sánh với giới hạn µg/Nm³.</p>
        <div className="max-h-[32rem] overflow-auto"><table className="w-full min-w-[720px] text-left text-sm"><thead className="sticky top-0 bg-surface"><tr>{['Địa điểm', 'Chất / nguồn', 'Nồng độ gốc', 'Thời điểm', 'Đánh giá'].map(h => <th className="p-3" key={h}>{h}</th>)}</tr></thead><tbody>{data.candidates.map((c, i) => <tr className="border-t border-border" key={`${c.location_id}-${c.pollutant}-${i}`}><td className="p-3"><button className="text-accent underline" onClick={() => setSelected(c)}>{c.location_name}</button></td><td className="p-3">{c.pollutant.toUpperCase()}<br /><span className="text-xs text-muted">{sourceName(c.source)}</span></td><td className="p-3">{c.value == null ? '—' : `${fmt(c.value)} ${c.native_unit ?? ''}`}</td><td className="p-3">{c.observed_at ? clock(c.observed_at) : (c.collected_at ? `Thu thập: ${clock(c.collected_at)}` : 'Không có thời điểm')}</td><td className="p-3">Không đủ dữ liệu đánh giá</td></tr>)}</tbody></table></div>
        {!data.total && <p className="p-4 text-muted">Không có bản ghi ứng viên trong phạm vi này.</p>}
        <div className="mt-4 flex flex-wrap items-center gap-4 text-sm"><button disabled={!offset} onClick={() => { setData(null); setOffset(Math.max(0, offset - 50)) }}>Trang trước</button><span>{offset + (data.total ? 1 : 0)}–{Math.min(offset + 50, data.total)} / {data.total}</span><button disabled={offset + 50 >= data.total} onClick={() => { setData(null); setOffset(offset + 50) }}>Trang sau</button></div>
      </section>
      {selected && <section className="rounded-xl border border-border bg-surface p-5" aria-label="Chi tiết địa điểm"><button className="float-right text-sm text-accent" onClick={() => setSelected(null)}>Đóng</button><h2 className="font-semibold">{selected.location_name} · {selected.pollutant.toUpperCase()}</h2><p className="mt-2 text-sm">{sourceName(selected.source)} · {selected.averaging_basis}</p><ul className="mt-3 list-inside list-disc text-sm">{selected.reasons.map(r => <li key={r}>{reasonLabels[r] ?? r}</li>)}</ul><p className="mt-3 text-sm text-muted">Chưa có chuỗi trung bình tương thích để vẽ nồng độ so với giới hạn hoặc tính mức vượt.</p>{selected.province_code && <a className="mt-3 inline-block text-sm text-accent underline" href={`/${role}/province/${encodeURIComponent(selected.province_code)}`}>Mở chi tiết tỉnh / bản đồ</a>}</section>}
      {period === '24h' && <section className="rounded-xl border border-border bg-surface p-4" aria-label="Lịch đánh giá"><h2 className="font-semibold">Lịch trung bình 24 giờ · Asia/Ho_Chi_Minh</h2><p className="my-3 text-sm text-muted">Màu xám: chưa có đánh giá hợp lệ. Không biểu thị ngày đạt giới hạn.</p><div className="grid grid-cols-7 gap-1 sm:grid-cols-14 lg:grid-cols-21">{days.map(d => <button key={d} title={`${d}: Không đủ dữ liệu đánh giá`} aria-pressed={day === d} className="min-h-10 rounded border border-border bg-background p-1 text-xs aria-pressed:outline-2 aria-pressed:outline-accent" onClick={() => setDay(d)}>{d.slice(5)}</button>)}</div>{day && <p className="mt-3 text-sm">{day}: Không có trung bình 24 giờ tương thích để đối chiếu; nồng độ và kết luận vượt ngưỡng chưa xác định.</p>}</section>}
      <section className="rounded-xl border border-border bg-surface p-4" aria-label="Dòng thời gian"><h2 className="font-semibold">Dòng thời gian vượt ngưỡng</h2><p className="mt-3 text-sm text-muted">Chưa có cửa sổ hợp lệ để xác lập sự kiện, ngày vượt ngưỡng hoặc thời lượng liên tục.</p></section>
      {admin && <section className="rounded-xl border border-border bg-surface p-4"><h2 className="font-semibold">Chẩn đoán độ phù hợp</h2><p className="my-3 break-words text-xs text-muted">{data.scope}</p>{Object.entries(data.reasons).map(([reason, count]) => <div className="my-3" key={reason}><div className="flex justify-between gap-3 text-sm"><span>{reasonLabels[reason] ?? reason}</span><span>{count}</span></div><progress aria-label={reasonLabels[reason] ?? reason} className="mt-1 h-2 w-full" max={data.candidate_count || 1} value={count} /></div>)}<p className="text-xs text-muted">Một bản ghi có thể có nhiều lý do loại trừ. Không xếp hạng nguồn mô hình cùng quan trắc.</p></section>}
    </>}
    <footer className="space-y-2 border-t border-border pt-4 text-xs text-muted"><p><a className="text-accent underline" href="https://datafiles.chinhphu.vn/cpp/files/vbpq/2023/3/01-btnmt-qc05.pdf" target="_blank" rel="noreferrer">QCVN 05:2023/BTNMT · Bảng 1</a> · Hiệu lực từ 12/09/2023. PM2.5 24 giờ: 50 trước 01/01/2026, 45 từ 01/01/2026 (µg/Nm³).</p><p>Yêu cầu đầy đủ 100% khoảng giờ là chính sách phân tích của dự án, không phải ngưỡng đầy đủ dữ liệu pháp định. Không phải chứng nhận tuân thủ môi trường.</p></footer>
  </main>
}
