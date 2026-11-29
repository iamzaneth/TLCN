import { useEffect, useState, type FormEvent } from 'react'
import { AccountBar } from '../../auth/AccountBar'
import { readExceedances } from './api'
import { RegulatoryResults, type Period, type RegulatoryAnalysis } from './RegulatoryResults'

const pollutants = { pm25: 'PM2.5', pm10: 'PM10', so2: 'SO₂', no2: 'NO₂', o3: 'O₃', co: 'CO', tsp: 'TSP' }
type Pollutant = keyof typeof pollutants
type Threshold = { pollutant: Pollutant; period: Period | 'annual'; limit: string | number; effective_start: string; effective_end: string | null }
type Catalog = {
  timeline: string
  start: string
  end: string
  locations: { code: string; name: string }[]
  thresholds: Threshold[]
  pollutants: Pollutant[]
}
type Filters = { start: string; end: string; pollutant: Pollutant; province: string; period: Period }
const defaultOrder: Period[] = ['24h', '8h', '1h']
const periodLabel: Record<Period, string> = { '1h': 'Trung bình 1 giờ', '8h': 'Trung bình trượt 8 giờ', '24h': 'Trung bình 24 giờ' }
const selectedPeriods = (catalog: Catalog, pollutant: Pollutant) => defaultOrder.filter(period =>
  catalog.thresholds.some(rule => rule.pollutant === pollutant && rule.period === period))
const fmt = new Intl.NumberFormat('vi-VN')
const control = 'min-h-11 w-full min-w-0 rounded-lg border border-border bg-page px-2 text-heading sm:px-3'
const primary = 'min-h-11 rounded-lg bg-accent px-4 font-semibold text-surface disabled:opacity-50'
const dayMs = 86_400_000

export default function RegulatoryDashboard({ role = 'admin' }: { role?: 'admin' | 'expert' }) {
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [catalogError, setCatalogError] = useState('')
  const [catalogRetry, setCatalogRetry] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    readExceedances<Catalog>('/qcvn/catalog', controller.signal)
      .then(setCatalog)
      .catch(error => { if (!controller.signal.aborted) setCatalogError(error.message) })
    return () => controller.abort()
  }, [catalogRetry])

  return <main className={`mx-auto max-w-[1440px] space-y-6 text-heading ${role === 'admin' ? 'px-4 py-5 sm:px-8 sm:py-7' : 'pb-6'}`}>
    {role === 'admin' && <nav className="flex flex-wrap items-center gap-x-5 gap-y-3 text-sm" aria-label="Điều hướng phân tích">
      <a className="text-accent underline underline-offset-4" href="/admin">Tổng quan quản lý</a>
      <div className="ml-auto"><AccountBar /></div>
    </nav>}
    <header className="flex flex-wrap items-baseline justify-between gap-3">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Phân tích vượt QCVN</h1>
        <p className="mt-2 text-sm text-muted sm:text-base">Đối chiếu tham khảo nồng độ CAMS lịch sử với QCVN 05:2023/BTNMT.</p>
      </div>
      <a className="text-sm text-accent underline underline-offset-4" href={role === 'admin' ? '/admin/exceedances/qcvn' : '/expert/standards'}>Bảng giới hạn và nguồn dữ liệu</a>
    </header>
    {catalog ? (catalog.pollutants.length ? <AnalysisPanel catalog={catalog} /> : <p role="status">Chưa có chất ô nhiễm CAMS trong bản công bố.</p>) : catalogError ? <div className="rounded-xl border border-border bg-surface p-5">
      <p role="alert">{catalogError}</p>
      <button className="mt-3 text-accent underline" onClick={() => { setCatalogError(''); setCatalogRetry(n => n + 1) }}>Thử lại</button>
    </div> : <p role="status" className="text-muted">Đang tải giới hạn QCVN và danh mục khu vực…</p>}
  </main>
}

function AnalysisPanel({ catalog }: { catalog: Catalog }) {
  const available = catalog.pollutants
  const effectiveStart = catalog.thresholds.map(rule => rule.effective_start).sort()[0]
  const [draft, setDraft] = useState<Filters>(() => {
    const end = catalog.end
    const start = new Date(Date.parse(end) - 6 * dayMs).toISOString().slice(0, 10)
    const pollutant = available[0]
    return { start: start < catalog.start ? catalog.start : start, end, pollutant, province: '', period: selectedPeriods(catalog, pollutant)[0] }
  })
  const [applied, setApplied] = useState<Filters>(draft)
  const [offset, setOffset] = useState(0)
  const [loaded, setLoaded] = useState<{ data: RegulatoryAnalysis; offset: number } | null>(null)
  const [formError, setFormError] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const query = new URLSearchParams({ start: applied.start, end: applied.end, pollutant: applied.pollutant,
      period: applied.period, timeline_id: catalog.timeline, data_basis: 'cams_assumed', offset: String(offset) })
    if (applied.province) query.set('province_code', applied.province)
    readExceedances<RegulatoryAnalysis>(`/qcvn?${query}`, controller.signal)
      .then(data => { if (!controller.signal.aborted) setLoaded({ data, offset }) })
      .catch(error => { if (!controller.signal.aborted) setError(error.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [applied, catalog.timeline, offset, retry])

  function apply(filters: Filters) {
    const days = (Date.parse(filters.end) - Date.parse(filters.start)) / dayMs + 1
    if (!(days >= 1 && days <= 366)) {
      setFormError('Chọn khoảng từ 1 đến 366 ngày.')
      return
    }
    setFormError('')
    setError('')
    setLoaded(null)
    setLoading(true)
    setOffset(0)
    setApplied({ ...filters })
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    apply(draft)
  }

  const periods = selectedPeriods(catalog, draft.pollutant)
  const referenceStart = draft.start < effectiveStart ? effectiveStart : draft.start
  const referenceEnd = draft.end < effectiveStart ? effectiveStart : draft.end
  const limits = catalog.thresholds.filter(rule => rule.pollutant === draft.pollutant && rule.period === draft.period
    && rule.effective_start <= referenceEnd && (!rule.effective_end || referenceStart < rule.effective_end))

  return <>
    {/* <aside className="space-y-1 rounded-xl border border-border bg-surface-subtle px-4 py-3 text-sm text-muted" aria-label="Nguồn và giả định">
      <p><strong className="text-heading">CAMS mô hình · kết quả tham khảo.</strong> Mỗi mẫu theo giờ được giả định là trung bình 1 giờ ở thể tích khí chuẩn.</p>
      <p>Phạm vi Gold đang phục vụ {catalog.start} đến {catalog.end}.</p>
    </aside> */}
    <form onSubmit={submit} className="grid grid-cols-2 items-end gap-3 rounded-xl border border-border bg-surface p-4 xl:grid-cols-[1fr_1.35fr_1.1fr_1.1fr_1.25fr_auto]">
      <label className="grid min-w-0 gap-1.5 text-sm font-medium">Chất ô nhiễm
        <select className={control} value={draft.pollutant} onChange={event => {
          const pollutant = event.target.value as Pollutant
          setDraft({ ...draft, pollutant, period: selectedPeriods(catalog, pollutant)[0] })
        }}>{available.map(code => <option value={code} key={code}>{pollutants[code]}</option>)}</select>
      </label>
      <label className="grid min-w-0 gap-1.5 text-sm font-medium">Khu vực
        <select className={control} value={draft.province} onChange={event => setDraft({ ...draft, province: event.target.value })}>
          <option value="">Tất cả tỉnh, thành</option>
          {catalog.locations.map(location => <option value={location.code} key={location.code}>{location.name}</option>)}
        </select>
      </label>
      <label className="grid min-w-0 gap-1.5 text-sm font-medium">Từ ngày
        <input className={control} required type="date" min={catalog.start} max={catalog.end}
          value={draft.start} onChange={event => setDraft({ ...draft, start: event.target.value })} />
      </label>
      <label className="grid min-w-0 gap-1.5 text-sm font-medium">Đến ngày
        <input className={control} required type="date" min={catalog.start} max={catalog.end}
          value={draft.end} onChange={event => setDraft({ ...draft, end: event.target.value })} />
      </label>
      <label className="grid min-w-0 gap-1.5 text-sm font-medium">Kỳ trung bình
        <select className={control} value={draft.period} onChange={event => setDraft({ ...draft, period: event.target.value as Period })}>
          {periods.map(period => <option key={period} value={period}>{periodLabel[period]}</option>)}
        </select>
      </label>
      <button type="submit" className={primary}>Áp dụng</button>
      {limits.length > 0 && <div className="col-span-full flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted" aria-label="Giới hạn áp dụng">
        {limits.map(rule => <span key={rule.effective_start}><strong className="text-heading">{fmt.format(Number(rule.limit))} µg/Nm³</strong>
          {limits.length > 1 && (rule.effective_end ? ` đến trước ${rule.effective_end}` : ` từ ${rule.effective_start}`)}</span>)}
        {draft.start && draft.start < effectiveStart && <span>Đối chiếu hồi cứu phần trước ngày {effectiveStart}.</span>}
      </div>}
      {formError && <p role="alert" className="col-span-full text-sm text-danger">{formError}</p>}
    </form>
    {loading && <p role="status" className="text-sm text-muted">Đang tải kết quả…</p>}
    {error && <div className="flex flex-wrap gap-3 rounded-xl border border-border bg-surface p-4">
      <p role="alert">{error}</p>
      <button className="text-accent underline" onClick={() => { setError(''); setLoading(true); setRetry(n => n + 1) }}>Thử lại</button>
    </div>}
    {loaded && <RegulatoryResults data={loaded.data} offset={loaded.offset} paging={loading || Boolean(error)}
      start={applied.start} end={applied.end} pollutant={pollutants[applied.pollutant]}
      province={catalog.locations.find(location => location.code === applied.province)?.name}
      onProvince={code => { const next = { ...applied, province: code }; setDraft(next); apply(next) }}
      onPage={next => { setError(''); setLoading(true); setOffset(next) }} />}
  </>
}
