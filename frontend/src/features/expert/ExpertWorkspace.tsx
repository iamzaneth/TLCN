import { ExpertFilters } from './ExpertFilters'
import { ExpertOverview } from './ExpertOverview'
import { ExpertStandards } from './ExpertStandards'
import { restoreConfig, configSearch, provinceLink } from './config'
import { PageLoading } from '../../components/ui/PageLoading'
import { ExpertShell } from './ExpertShell'
import { expertNavigation } from './navigation'
import { num, metricName as label } from './formatting'
import { useEffect, useMemo, useRef, useState } from 'react'
import { authenticatedFetch } from '../../auth/client'
import { readJSON } from '../../services/requests'
import { onDataScopeChange, protectedDataScope } from '../../auth/dataScope'
import { useWorkspaceActive, useWorkspaceRoute } from '../../services/workspaceActivity'
import { scatterPoints } from './seriesGeometry'
import type { Analysis, Catalog, Config, Series } from './types'
import { CorrelationMatrix, DifferenceMap, Distribution, LineChart, Scatter, Seasonality } from './ExpertCharts'
import './expert.css'
const modules = [
  ['', 'Tổng quan', 'Bắt đầu từ câu hỏi', 'Chọn dữ liệu và kiểm tra điều kiện trước khi phân tích.'],
  ['timeseries', 'Chuỗi thời gian', 'So sánh diễn biến', 'Theo dõi nhiều tỉnh, xem đường trung bình trượt và khoảng thiếu.'],
  ['distribution', 'Phân bố', 'Hiểu mức biến động', 'So sánh median, phân vị, Box Plot và Histogram giữa các tỉnh.'],
  ['seasonality', 'Mùa vụ', 'Khám phá chu kỳ', 'Xem giá trị từng tháng qua các năm và thống kê tháng.'],
  ['correlation', 'Tương quan', 'Khảo sát mối liên hệ', 'Ghép các biến cùng tỉnh và tháng, xem Pearson và Spearman.'],
  ['spatial', 'Không gian', 'So sánh hai năm', 'Xem chênh lệch giữa năm được chọn và năm liền trước.'],
  ['availability', 'Độ phủ dữ liệu', 'Kiểm tra khả dụng', 'Tìm các tháng thiếu và kiểm tra điều kiện sử dụng từng chuỗi.'],
  ['standards', 'Điều kiện QCVN', 'Hiểu giới hạn đánh giá', 'Kiểm tra vì sao dữ liệu hiện tại chưa đủ điều kiện đối chiếu.'],
] as const
function download(name: string, body: string, type: string) { const url = URL.createObjectURL(new Blob([body], { type })); const a = document.createElement('a'); a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000) }
function csvCell(v: unknown) { let s = v == null ? '' : String(v); if (/^[-=+@]/.test(s) && typeof v !== 'number') s = "'" + s; return '"' + s.replaceAll('"', '""') + '"' }
async function read<T>(path: string, signal: AbortSignal, body?: Config): Promise<T> {
  if (!body) return readJSON<T>(`/api/expert/${path}`, { signal })
  const scope = protectedDataScope()
  const response = await authenticatedFetch(`/api/expert/${path}`, { signal: AbortSignal.any([signal, AbortSignal.timeout(120000)]), method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (!response.ok) { const json = await response.json().catch(() => null); throw new Error(response.status === 401 ? 'Phiên đã hết hạn. Vui lòng đăng nhập lại.' : response.status === 403 ? 'Bạn không có quyền phân tích chuyên gia.' : typeof json?.detail === 'string' ? json.detail : 'Không tải được dữ liệu đã công bố. Kiểm tra nguồn và thử lại.') }
  const data = await response.json()
  if (protectedDataScope() !== scope) throw new DOMException('Phiên đã thay đổi.', 'AbortError')
  return data
}
const analysisResults = new Map<string, Analysis>()
onDataScopeChange(() => analysisResults.clear())
function remember(data: Analysis) {
  const key = JSON.stringify(data.query)
  analysisResults.delete(key); analysisResults.set(key, data)
  if (analysisResults.size > 8) analysisResults.delete(analysisResults.keys().next().value!)
}
export default function ExpertWorkspace() {
  const active = useWorkspaceActive(), url = useWorkspaceRoute()
  const routeURL = new URL(url, location.origin), search = routeURL.search
  const module = routeURL.pathname.replace(/\/+$/, '').split('/')[2] ?? '', current = modules.find(m => m[0] === module)
  const needsCatalog = module !== 'standards'
  const cache = useRef(analysisResults)
  const [method, setMethod] = useState<'pearson' | 'spearman'>('pearson'), [sort, setSort] = useState<'date' | 'value' | 'name'>('date'), [descending, setDescending] = useState(false)
  const [catalog, setCatalog] = useState<Catalog | null>(null), [draft, setDraft] = useState<Config | null>(null), [result, setResult] = useState<Analysis | null>(null), [error, setError] = useState(''), [loading, setLoading] = useState(false), [attempt, setAttempt] = useState(0), [displayMetric, setDisplayMetric] = useState(''), [selectedPair, setSelectedPair] = useState(''), [rolling, setRolling] = useState(false), [page, setPage] = useState(0), [notice, setNotice] = useState('')
  const [correlationFailure, setCorrelationFailure] = useState<{ query: Config; attempt: number; message: string } | null>(null), [correlationAttempt, setCorrelationAttempt] = useState(0)
  const routeRef = useRef(url)
  useEffect(() => { routeRef.current = url }, [url])
  const request = useRef<AbortController | null>(null), chart = useRef<HTMLDivElement>(null)
  useEffect(() => { if (!needsCatalog) return; const controller = new AbortController(); read<Catalog>('catalog', controller.signal).then(c => { if (controller.signal.aborted) return; const restored = restoreConfig(c, new URL(routeRef.current, location.origin).search); setCatalog(c); setDraft(restored); setResult(cache.current.get(JSON.stringify(restored)) ?? null); setError('') }).catch(e => { if (!controller.signal.aborted) setError(String(e.message)) }); return () => controller.abort() }, [attempt, needsCatalog])
  useEffect(() => () => request.current?.abort(), [active])
  const previousSearch = useRef(search)
  useEffect(() => {
    const search = new URL(url, location.origin).search
    if (!catalog || previousSearch.current === search) return
    previousSearch.current = search
    request.current?.abort(); setLoading(false); setError('')
    const restored = restoreConfig(catalog, search)
    setDraft(restored); setResult(cache.current.get(JSON.stringify(restored)) ?? null); setPage(0)
  }, [url, catalog])

  const dirty = !!(draft && result && JSON.stringify(draft) !== JSON.stringify(result.query))
  const all = useMemo(() => result?.series ?? [], [result])
  const metric = all.some(s => s.metric === displayMetric) ? displayMetric : result?.query.metrics[0] ?? ''
  const series = useMemo(() => all.filter(s => s.metric === metric), [all, metric])
  const seriesByMetric = useMemo(() => all.reduce<Record<string, Series[]>>((groups, s) => { (groups[s.metric] ??= []).push(s); return groups }, {}), [all])
  const pairs = result?.correlations ?? [], selected = pairs.find(p => `${p.location}:${p.x}:${p.y}` === selectedPair) ?? pairs[0]
  const pair = useMemo(() => {
    if (!selected || result?.view !== 'correlation') return selected
    const a = all.find(s => s.location === selected.location && s.metric === selected.x)
    const b = all.find(s => s.location === selected.location && s.metric === selected.y)
    return { ...selected, pairs: a && b ? scatterPoints(a.points, b.points) : [] }
  }, [selected, all, result?.view])
  const correlationError = correlationFailure?.query === result?.query && correlationFailure?.attempt === correlationAttempt ? correlationFailure.message : ''
  const correlationLoading = module === 'correlation' && result?.view === 'series' && !loading && !correlationError
  useEffect(() => {
    if (!active || module !== 'correlation' || !result || result.view !== 'series' || loading) return
    const controller = new AbortController()
    read<Analysis>('analysis?view=correlation', controller.signal, result.query).then(data => {
      if (controller.signal.aborted) return
      remember(data); setResult(data)
    }).catch(e => { if (!controller.signal.aborted) setCorrelationFailure({ query: result.query, attempt: correlationAttempt, message: e instanceof Error ? e.message : 'Không tải được tương quan.' }) })
    return () => controller.abort()
  }, [module, result, loading, correlationAttempt, active])
  const apply = async () => {
    if (!draft) return
    const applied = structuredClone(draft)
    request.current?.abort(); const controller = new AbortController(); request.current = controller; setLoading(true); setError('')
    try {
      const data = await read<Analysis>(`analysis?view=${module === 'correlation' ? 'correlation' : 'series'}`, controller.signal, applied)
      if (controller.signal.aborted) return
      setResult(data); setPage(0); setDisplayMetric(data.query.metrics[0]); setNotice('')
      remember(data)
      const next = configSearch(data.query)
      if (location.search !== next) { previousSearch.current = next; history.pushState(null, '', location.pathname + next); window.dispatchEvent(new PopStateEvent('popstate')) }
      window.dispatchEvent(new Event('expert:scope'))
    } catch (e) { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Không tải được phân tích.') }
    finally { if (request.current === controller) setLoading(false) }
  }
  const href = (slug: string) => expertNavigation(slug, search)
  const csv = () => { if (!result) return; const rows: unknown[][] = [['metadata', JSON.stringify(result.metadata)], ['configuration', JSON.stringify(result.query)], ['limitations', result.limitations.join(' ')], ['location', 'name', 'metric', 'unit', 'month', 'value', 'rolling', 'eligible', 'timezone', 'source', 'timeline', 'method']]; for (const s of all) for (const p of s.points) rows.push([s.location, s.name, s.metric, s.unit, p.date, p.value, p.rolling, s.eligible, result.metadata.timezone, result.metadata.source, result.metadata.timeline, result.metadata.method]); download(`expert-${new Date().toISOString().replaceAll(':', '-')}.csv`, '\ufeff' + rows.map(r => r.map(csvCell).join(',')).join('\r\n'), 'text/csv;charset=utf-8') }
  const svg = () => { const source = chart.current?.querySelector('svg'); if (!source || !result) return; const clone = source.cloneNode(true) as SVGElement; clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); const metadata = document.createElementNS('http://www.w3.org/2000/svg', 'metadata'); metadata.textContent = JSON.stringify({ metadata: result.metadata, query: result.query, limitations: result.limitations }); clone.prepend(metadata); download(`expert-${module || 'workspace'}-${Date.now()}.svg`, new XMLSerializer().serializeToString(clone), 'image/svg+xml') }
  const records = useMemo(() => series.flatMap(s => s.points.map(p => ({ ...p, series: s }))).sort((a, b) => { const delta = sort === 'date' ? a.date.localeCompare(b.date) : sort === 'name' ? a.series.name.localeCompare(b.series.name, 'vi') : a.value === null ? b.value === null ? 0 : 1 : b.value === null ? -1 : a.value - b.value; return descending ? -delta : delta }), [series, sort, descending])
  if (!current) return <main className="ex-workspace">
    <h1>Không tìm thấy module chuyên gia</h1>
    <a href="/expert">Về workspace</a>
  </main>
  return <ExpertShell active={module}>
    <main className="ex-analysis">
      <div className="ex-title">
        <div>
          <p className="ex-eyebrow">EXPERT WORKSPACE / {module ? current[1].toLocaleUpperCase('vi-VN') : 'TỔNG QUAN'}</p>
          <h1>{module ? current[2] : 'Khám phá dữ liệu. Hiểu rõ biến động.'}</h1>
          <p>{current[3]}</p>
        </div>
        {module !== 'standards' && <button type="button" onClick={() => document.getElementById('expert-filters')?.scrollIntoView({ behavior: 'smooth' })}>Cấu hình phân tích ↓</button>}
      </div>
      {!module && catalog && <ExpertOverview catalog={catalog} />}
      {new URLSearchParams(search).get('from_history') === '1' && <p className="ex-notice">Đã chuyển bộ lọc lịch sử CAMS sang phân tích tháng. Khoảng tra cứu được mở rộng ra đầy đủ các tháng liên quan; đây là cấu hình chờ áp dụng, không phải kết quả giờ/ngày. Nếu tra cứu toàn quốc, hãy chọn 1–8 tỉnh để phân tích. Chọn thêm biến nếu cần và bấm “Phân tích dữ liệu”.</p>}
      {needsCatalog && error && <div className="ex-error" role="alert">
        <p>{error}</p>{!catalog ? <button onClick={() => setAttempt(a => a + 1)}>Thử tải catalog lại</button> : <button onClick={() => void apply()}>Thử phân tích lại</button>}</div>}
      {needsCatalog && !catalog && !error && <PageLoading overlay message="Đang tải danh mục dữ liệu đã công bố…" />}
      {catalog && draft && module !== 'standards' && <ExpertFilters catalog={catalog} draft={draft} module={module} loading={loading} dirty={dirty} onChange={setDraft} onRun={() => void apply()} />}
      {module === 'standards' && <ExpertStandards />}
      {loading && <p role="status" className="ex-notice">Đang truy vấn dữ liệu đã công bố và tính thống kê…</p>}
      {!result && catalog && !loading && module !== 'standards' && <section className="ex-panel ex-empty">
        <h2>Sẵn sàng cho câu hỏi của bạn</h2>
        <p>Chọn tỉnh, chỉ số, khoảng tháng và bấm “Phân tích dữ liệu”. Kết quả chỉ xuất hiện khi truy vấn dữ liệu thực thành công.</p>
      </section>}
      {result && module !== 'standards' && <>
        <nav className="ex-workflow" aria-label="Tiếp tục phân tích">{modules.slice(1, 7).filter(([slug]) => slug !== module).map(([slug, name]) => <a key={slug} href={href(slug)}>{name} →</a>)}</nav>
        <section className="ex-result-bar">
          <div>
            <p className="ex-eyebrow">KẾT QUẢ ĐÃ ÁP DỤNG</p>
            <strong>{result.query.start.slice(0, 7)} → {result.query.end.slice(0, 7)} · {result.query.locations.length} tỉnh · {result.query.metrics.length} biến</strong>
          </div>
          <div className="ex-actions">
            <button disabled={loading} onClick={csv}>CSV toàn bộ ({all.reduce((n, s) => n + s.points.length, 0)} dòng)</button>
            <button disabled={loading} onClick={() => download(`expert-config-${Date.now()}.json`, JSON.stringify({ query: result.query, metadata: result.metadata, limitations: result.limitations }, null, 2), 'application/json')}>Cấu hình JSON</button>
            <button onClick={() => { if (!navigator.clipboard) { setNotice('Trình duyệt không hỗ trợ sao chép. Có thể sao chép URL trên thanh địa chỉ.'); return } void navigator.clipboard.writeText(location.origin + location.pathname + configSearch(result.query)).then(() => setNotice('Đã sao chép liên kết cấu hình. Người nhận cần quyền Expert để xem.')).catch(() => setNotice('Không sao chép được. Hãy sao chép URL trên thanh địa chỉ.')) }}>Chia sẻ cấu hình</button>
          </div>
        </section>
        {notice && <p className="ex-notice" role="status">{notice}</p>}
        <div className="ex-kpis">{[['Chuỗi có dữ liệu', `${all.filter(s => s.statistics.n > 0).length} / ${all.length}`], ['Đạt điều kiện độ phủ', `${all.filter(s => s.eligible).length} / ${all.length}`], ['Mẫu tỉnh–tháng hợp lệ', all.reduce((n, s) => n + s.statistics.n, 0).toLocaleString('vi-VN')], ['Ngưỡng đã áp dụng', `${Math.round(result.query.min_coverage * 100)}%`]].map(([k, v]) =>
          <article key={k}>
            <p>{k}</p>
            <strong>{v}</strong>
          </article>)}</div>
        <section className="ex-panel">
          <div className="ex-section-heading">
            <div>
              <p className="ex-eyebrow">{current[1].toLocaleUpperCase('vi-VN')}</p>
              <h2>{module === 'correlation' ? 'Mối liên hệ trong các cặp tháng' : module === 'spatial' ? 'Biến động giữa hai năm' : module === 'availability' ? 'Khả dụng theo tỉnh và tháng' : module === 'seasonality' ? 'Chu kỳ theo tháng qua các năm' : module === 'distribution' ? 'Phân bố giá trị tổng hợp tháng' : 'Diễn biến theo thời gian'}</h2>
            </div>
            <div className="ex-actions">
              <label>Biến hiển thị<select value={metric} onChange={e => { setDisplayMetric(e.target.value); setPage(0) }}>{result.query.metrics.map(m =>
                <option key={m} value={m}>{label(m)} · {result.metadata.metrics[m].unit}</option>)}</select>
              </label>{['', 'timeseries', 'distribution', 'correlation', 'spatial'].includes(module) && <button onClick={svg}>Xuất SVG chính</button>}</div>
          </div>
          {(!module || module === 'timeseries') && <label className="ex-toggle">
            <input type="checkbox" checked={rolling} onChange={e => setRolling(e.target.checked)} />Trung bình trượt {result.query.rolling_window} tháng</label>}
          <div ref={chart}>{(!module || module === 'timeseries') && <div className="ex-small-multiples">{result.query.metrics.map(m => <div key={m}><h3>{label(m)} · {result.metadata.metrics[m]?.unit}</h3><LineChart key={JSON.stringify(result.query) + m} series={seriesByMetric[m] ?? []} rolling={rolling} /></div>)}</div>}
            {module === 'distribution' && <Distribution series={series} />}
            {module === 'seasonality' && <Seasonality series={series} config={result.query} />}
            {module === 'availability' && <Seasonality series={series} config={result.query} coverage />}
            {module === 'spatial' && <>
              <DifferenceMap series={series} config={result.query} />
              <p className="ex-note">Năm {result.query.comparison_year} so với {Number(result.query.comparison_year) - 1}; chỉ so cùng các tháng lịch. Cả hai năm phải nằm trong khoảng truy vấn.</p>
            </>}
            {module === 'correlation' && <>
              {correlationLoading && <p role="status" className="ex-notice">Đang tính tương quan cho các chuỗi đã áp dụng…</p>}
              {correlationError && <div role="alert" className="ex-error"><p>{correlationError}</p><button onClick={() => setCorrelationAttempt(n => n + 1)}>Thử tải tương quan lại</button></div>}
              <div className="ex-chart-toolbar"><label>Hệ số<select aria-label="Hệ số" value={method} onChange={e => setMethod(e.target.value as typeof method)}><option value="pearson">Pearson r</option><option value="spearman">Spearman ρ</option></select></label><span>Ngưỡng ≥ {result.query.min_pairs} cặp tháng hợp lệ</span></div><CorrelationMatrix result={result} onSelect={setSelectedPair} method={method} selected={pair ? `${pair.location}:${pair.x}:${pair.y}` : ''} />
              <div className="ex-scroll">
                <table>
                  <caption>Ma trận theo cặp biến, tách theo tỉnh · bấm một cặp để xem scatter</caption>
                  <thead>
                    <tr>
                      <th>Tỉnh</th>
                      <th>Cặp biến</th>
                      <th>n</th>
                      <th>Pearson r</th>
                      <th>Spearman ρ</th>
                      <th>Điều kiện</th>
                    </tr>
                  </thead>
                  <tbody>{pairs.map(p =>
                    <tr key={`${p.location}:${p.x}:${p.y}`}>
                      <td>{catalog?.locations.find(x => x.code === p.location)?.name ?? p.location}</td>
                      <td>
                        <button onClick={() => setSelectedPair(`${p.location}:${p.x}:${p.y}`)}>{label(p.x)} × {label(p.y)}</button>
                      </td>
                      <td>{p.n}</td>
                      <td>{num(p.pearson)}</td>
                      <td>{num(p.spearman)}</td>
                      <td>{p.reason ?? 'Đủ điều kiện'}</td>
                    </tr>)}</tbody>
                </table>
              </div>{!pairs.length && !correlationLoading && !correlationError && <p className="ex-empty">Chọn ít nhất hai biến để ghép cặp.</p>}
              {pair && <a className="ex-context-link" href={'/expert/timeseries' + configSearch({ ...result.query, locations: [pair.location], metrics: [pair.x, pair.y] })}>Chuỗi thời gian cặp biến này →</a>}{pair && <h3>{catalog?.locations.find(p => p.code === pair.location)?.name} · X: {label(pair.x)} ({result.metadata.metrics[pair.x].unit}) · Y: {label(pair.y)} ({result.metadata.metrics[pair.y].unit}) · n={pair.n}</h3>}<Scatter key={pair ? `${pair.location}:${pair.x}:${pair.y}` : 'empty'} pair={pair} units={result.metadata.metrics} />{pair && <p className="ex-note">{method === 'pearson' ? 'Pearson r' : 'Spearman ρ'}: {num(pair[method])} · n={pair.n} · {pair.reason ?? 'Đủ điều kiện'}</p>}
              <p className="ex-note">Ghép chính xác cùng tỉnh và tháng, loại cặp thiếu. Tương quan không chứng minh quan hệ nhân quả; mùa vụ có thể ảnh hưởng hệ số.</p>
            </>}</div>
        </section>
        <section className="ex-panel ex-scroll">
          <h2>{module === 'spatial' ? 'Bảng chênh lệch và độ phủ hai kỳ' : 'Thống kê & điều kiện sử dụng'}</h2>
          <table>
            <caption>{label(metric)} · {series[0]?.unit} · số mẫu là số tháng hợp lệ</caption>
            <thead>
              <tr>{(module === 'spatial' ? ['Tỉnh', 'Mean năm trước', 'Mean năm chọn', 'Độ phủ A', 'Độ phủ B', 'Delta', 'Delta %', 'Điều kiện'] : ['Tỉnh', 'n / kỳ vọng', 'Độ phủ', 'Mean', 'Median', 'Std mẫu', 'P25', 'P75', 'P90', 'P95', 'Min', 'Max', 'Điều kiện']).map(x =>
                <th key={x}>{x}</th>)}</tr>
            </thead>
            <tbody>{series.map(s =>
              <tr key={s.location}>
                <th scope="row"><a href={provinceLink(s.location, result.query)}>{s.name}</a></th>{module === 'spatial' ? <>
                  <td>{num(s.comparison?.a.mean)}</td>
                  <td>{num(s.comparison?.b.mean)}</td>
                  <td>{num(s.comparison?.a.coverage == null ? null : s.comparison.a.coverage * 100)}%</td>
                  <td>{num(s.comparison?.b.coverage == null ? null : s.comparison.b.coverage * 100)}%</td>
                  <td>{num(s.comparison?.delta)}</td>
                  <td>{s.comparison?.percent == null ? 'Không xác định' : `${num(s.comparison.percent)}%`}</td>
                  <td>{s.comparison?.eligible ? 'Đủ điều kiện' : 'Chưa đủ dữ liệu'}</td>
                </> : <>
                  <td>{s.statistics.n} / {s.statistics.expected}</td>
                  <td>{num(s.statistics.coverage == null ? null : s.statistics.coverage * 100)}%</td>{[s.statistics.mean, s.statistics.median, s.statistics.std, s.statistics.p25, s.statistics.p75, s.statistics.p90, s.statistics.p95, s.statistics.minimum, s.statistics.maximum].map((v, i) =>
                    <td key={i}>{num(v)}</td>)}<td>{s.eligible ? 'Đủ điều kiện' : 'Chưa đủ độ phủ/mẫu'}</td>
                </>}</tr>)}</tbody>
          </table>
        </section>
        <details className="ex-panel ex-scroll">
          <summary>Thống kê theo năm · {label(metric)}</summary>
          <p className="ex-note">{metric === 'aqi' ? 'AQI năm là trung bình AQI ngày hợp lệ, trọng số theo số ngày hợp lệ của mỗi tháng; đây là thống kê AQI, không phải AQI pháp quy mới.' : 'Mean năm là trung bình các giá trị tháng hợp lệ, mỗi tháng có trọng số bằng nhau.'} n/kỳ vọng tính theo số tháng trong khoảng chọn; năm chưa đầy đủ chỉ phản ánh phần dữ liệu đó.</p>
          <table>
            <thead><tr>{['Tỉnh', 'Năm', 'Tháng hợp lệ / kỳ vọng', 'Độ phủ', 'Mean năm', 'Median tháng', 'Std mẫu', 'Min tháng', 'Max tháng', 'Điều kiện'].map(x => <th key={x}>{x}</th>)}</tr></thead>
            <tbody>{series.flatMap(s => s.annual.map(a => <tr key={`${s.location}:${a.year}`}>
              <th scope="row">{s.name}</th><td>{a.year}</td><td>{a.n} / {a.expected}</td><td>{num(a.coverage === null ? null : a.coverage * 100)}%</td>
              {[a.mean, a.median, a.std, a.minimum, a.maximum].map((v, i) => <td key={i}>{num(v)}</td>)}<td>{a.eligible ? 'Đủ điều kiện' : 'Chưa đủ độ phủ/mẫu'}</td>
            </tr>))}</tbody>
          </table>
        </details>
        <details className="ex-panel ex-scroll">
          <summary>Bảng giá trị tháng & sắp xếp</summary>
          <div className="ex-chart-toolbar"><label>Sắp xếp<select value={sort} onChange={e => { setSort(e.target.value as typeof sort); setPage(0) }}><option value="date">Tháng</option><option value="name">Tỉnh</option><option value="value">Giá trị</option></select></label><button type="button" onClick={() => { setDescending(v => !v); setPage(0) }}>{descending ? 'Giảm dần ↓' : 'Tăng dần ↑'}</button></div>
          <p className="ex-note">Bảng thay thế cho biểu đồ · giữ cả tháng thiếu · CSV tải toàn bộ các biến đã áp dụng.</p>
          <table>
            <thead>
              <tr>
                <th>Tỉnh</th>
                <th>Tháng</th>
                <th>{label(metric)} ({series[0]?.unit})</th>
                <th>Trượt {result.query.rolling_window} tháng</th>
                <th>Trạng thái</th>
              </tr>
            </thead>
            <tbody>{records.slice(page * 50, page * 50 + 50).map(r =>
              <tr key={r.series.location + r.date}>
                <th scope="row">{r.series.name}</th>
                <td>{r.date}</td>
                <td>{num(r.value)}</td>
                <td>{num(r.rolling)}</td>
                <td>{r.value === null ? 'Thiếu' : 'Có giá trị tháng'}</td>
              </tr>)}</tbody>
          </table>
          <div className="ex-pagination">
            <button disabled={page === 0} onClick={() => setPage(p => p - 1)}>← Trước</button>
            <span>Trang {page + 1} / {Math.max(1, Math.ceil(records.length / 50))} · {records.length} dòng</span>
            <button disabled={(page + 1) * 50 >= records.length} onClick={() => setPage(p => p + 1)}>Sau →</button>
          </div>
        </details>
        <details className="ex-panel">
          <summary>Nguồn, phương pháp & giới hạn</summary>
          <dl>
            <dt>Nguồn / phiên công bố</dt>
            <dd>{result.metadata.source} / {result.metadata.timeline}</dd>
            <dt>Generation</dt>
            <dd>{result.metadata.generation}</dd>
            <dt>Múi giờ / cadence</dt>
            <dd>{result.metadata.timezone} / {result.metadata.cadence}</dd>
            <dt>Thời điểm tạo</dt>
            <dd>{result.metadata.createdAt ?? 'Không có metadata'}</dd>
            <dt>Phiên bản phương pháp</dt>
            <dd>{result.metadata.method}</dd>
            <dt>Phép tính</dt>
            <dd>{result.metadata.aggregation}</dd>
            <dt>Định nghĩa độ phủ</dt>
            <dd>{result.metadata.coverageDefinition}</dd>
          </dl>{result.limitations.map(x =>
            <p key={x}>{x}</p>)}</details>
      </>}
      <footer className="ex-footer">CLKK / Expert Analytics <span>Dữ liệu mô hình · Minh bạch nguồn · Có thể kiểm chứng</span>
      </footer>
    </main>
  </ExpertShell>
}
