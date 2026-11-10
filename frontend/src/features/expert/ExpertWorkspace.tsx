import { ExpertNavIcon } from './ExpertNavIcon'
import { PageLoading } from '../../components/ui/PageLoading'
import { ExpertShell } from './ExpertShell'
import { expertNavigation } from './navigation'
import { num } from './formatting'
import { useEffect, useRef, useState } from 'react'
import { authenticatedFetch } from '../../auth/client'
import { METRIC_META } from '../../services/metricMetadata'
import type { Pollutant } from '../dashboard/types'
import type { Analysis, Catalog, Config } from './types'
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
const label = (m: string) => METRIC_META[m as Pollutant]?.label ?? m
function download(name: string, body: string, type: string) { const url = URL.createObjectURL(new Blob([body], { type })); const a = document.createElement('a'); a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000) }
function csvCell(v: unknown) { let s = v == null ? '' : String(v); if (/^[-=+@]/.test(s) && typeof v !== 'number') s = "'" + s; return '"' + s.replaceAll('"', '""') + '"' }
async function read<T>(path: string, signal: AbortSignal, body?: Config): Promise<T> { const response = await authenticatedFetch(`/api/expert/${path}`, { signal: AbortSignal.any([signal, AbortSignal.timeout(120000)]), ...(body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}) }); if (!response.ok) { const json = await response.json().catch(() => null); throw new Error(response.status === 401 ? 'Phiên đã hết hạn. Vui lòng đăng nhập lại.' : response.status === 403 ? 'Bạn không có quyền phân tích chuyên gia.' : typeof json?.detail === 'string' ? json.detail : 'Không tải được dữ liệu đã công bố. Kiểm tra nguồn và thử lại.') } return response.json() }
function initial(c: Catalog): Config { const end = new Date(c.end), endYear = end.getUTCFullYear(), endMonth = Number(c.end.slice(5, 7)), startYear = Math.max(Number(c.start.slice(0, 4)), endYear - 4); return { source: 'cams', locations: c.locations.slice(0, 3).map(p => p.code), metrics: ['pm25', 't2m'].filter(m => m in c.metrics).length ? ['pm25', 't2m'].filter(m => m in c.metrics) : Object.keys(c.metrics).slice(0, 2), start: `${startYear}-${startYear === Number(c.start.slice(0, 4)) ? c.start.slice(5, 7) : '01'}-01`, end: `${endYear}-${String(endMonth).padStart(2, '0')}-${new Date(Date.UTC(endYear, endMonth, 0)).getUTCDate()}`, min_coverage: .8, min_pairs: 6, rolling_window: 3, comparison_year: endYear, timeline_id: c.timeline } }
function restored(c: Catalog): Config { try { const raw = JSON.parse(new URLSearchParams(location.search).get('config') ?? 'null') as Config | null; if (raw && raw.source === 'cams' && Array.isArray(raw.locations) && raw.locations.length <= 8 && raw.locations.every(x => c.locations.some(p => p.code === x)) && Array.isArray(raw.metrics) && raw.metrics.length > 0 && raw.metrics.length <= 4 && raw.metrics.every(x => x in c.metrics) && /^\d{4}-\d{2}-01$/.test(raw.start) && /^\d{4}-\d{2}-\d{2}$/.test(raw.end) && Number.isFinite(raw.min_coverage) && raw.min_coverage >= 0 && raw.min_coverage <= 1 && Number.isInteger(raw.min_pairs) && raw.min_pairs >= 3 && raw.min_pairs <= 120 && Number.isInteger(raw.rolling_window) && raw.rolling_window >= 2 && raw.rolling_window <= 12) return { source: 'cams', locations: raw.locations, metrics: raw.metrics, start: raw.start, end: raw.end, min_coverage: raw.min_coverage, min_pairs: raw.min_pairs, rolling_window: raw.rolling_window, comparison_year: Number.isInteger(raw.comparison_year) ? raw.comparison_year : null, timeline_id: typeof raw.timeline_id === 'string' ? raw.timeline_id : c.timeline } } catch {/* Ignore malformed shared configurations. */ } return initial(c) }
export default function ExpertWorkspace() {
  const module = location.pathname.replace(/\/+$/, '').split('/')[2] ?? '', current = modules.find(m => m[0] === module)
  const [catalog, setCatalog] = useState<Catalog | null>(null), [draft, setDraft] = useState<Config | null>(null), [result, setResult] = useState<Analysis | null>(null), [error, setError] = useState(''), [loading, setLoading] = useState(false), [attempt, setAttempt] = useState(0), [displayMetric, setDisplayMetric] = useState(''), [selectedPair, setSelectedPair] = useState(''), [rolling, setRolling] = useState(false), [page, setPage] = useState(0), [notice, setNotice] = useState('')
  const request = useRef<AbortController | null>(null), chart = useRef<HTMLDivElement>(null)
  useEffect(() => { const controller = new AbortController(); read<Catalog>('catalog', controller.signal).then(c => { setCatalog(c); setDraft(restored(c)); setError('') }).catch(e => { if (!controller.signal.aborted) setError(String(e.message)) }); return () => controller.abort() }, [attempt])
  useEffect(() => () => request.current?.abort(), [])
  const dirty = !!(draft && result && JSON.stringify(draft) !== JSON.stringify(result.query)), all = result?.series ?? [], metric = all.some(s => s.metric === displayMetric) ? displayMetric : result?.query.metrics[0] ?? '', series = all.filter(s => s.metric === metric), pairs = result?.correlations ?? [], pair = pairs.find(p => `${p.location}:${p.x}:${p.y}` === selectedPair) ?? pairs[0]
  const update = (patch: Partial<Config>) => { if (draft) setDraft({ ...draft, ...patch }) }
  const apply = async () => { if (!draft) return; request.current?.abort(); const controller = new AbortController(); request.current = controller; setLoading(true); setError(''); try { const data = await read<Analysis>('analysis', controller.signal, draft); if (controller.signal.aborted) return; setResult(data); setPage(0); setDisplayMetric(data.query.metrics[0]); setNotice(''); history.replaceState(null, '', `${location.pathname}?config=${encodeURIComponent(JSON.stringify(data.query))}`) } catch (e) { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Không tải được phân tích.') } finally { if (!controller.signal.aborted) setLoading(false) } }
  const href = (slug: string) => expertNavigation(slug, location.search)
  const csv = () => { if (!result) return; const rows: unknown[][] = [['metadata', JSON.stringify(result.metadata)], ['configuration', JSON.stringify(result.query)], ['limitations', result.limitations.join(' ')], ['location', 'name', 'metric', 'unit', 'month', 'value', 'rolling', 'eligible', 'timezone', 'source', 'timeline', 'method']]; for (const s of all) for (const p of s.points) rows.push([s.location, s.name, s.metric, s.unit, p.date, p.value, p.rolling, s.eligible, result.metadata.timezone, result.metadata.source, result.metadata.timeline, result.metadata.method]); download(`expert-${new Date().toISOString().replaceAll(':', '-')}.csv`, '\ufeff' + rows.map(r => r.map(csvCell).join(',')).join('\r\n'), 'text/csv;charset=utf-8') }
  const svg = () => { const source = chart.current?.querySelector('svg'); if (!source || !result) return; const clone = source.cloneNode(true) as SVGElement; clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); const metadata = document.createElementNS('http://www.w3.org/2000/svg', 'metadata'); metadata.textContent = JSON.stringify({ metadata: result.metadata, query: result.query, limitations: result.limitations }); clone.prepend(metadata); download(`expert-${module || 'workspace'}-${Date.now()}.svg`, new XMLSerializer().serializeToString(clone), 'image/svg+xml') }
  const records = series.flatMap(s => s.points.map(p => ({ ...p, series: s })))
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
        <button type="button" onClick={() => document.getElementById('expert-filters')?.scrollIntoView({ behavior: 'smooth' })}>Cấu hình phân tích ↓</button>
      </div>
      {!module && <div className="ex-module-grid">{modules.slice(1, 7).map(([slug, name, title, description]) =>
        <a key={slug} href={href(slug)} onClick={e => { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); history.pushState(null, '', href(slug)); window.dispatchEvent(new PopStateEvent('popstate')) }}>
          <div className="ex-card-head" aria-hidden="true"><span><ExpertNavIcon name={slug} /></span><ExpertNavIcon name="arrow" /></div>
          <h2>{name}</h2>
          <strong>{title}</strong>
          <p>{description}</p>
        </a>)}</div>}
      {new URLSearchParams(location.search).get('from_history') === '1' && <p className="ex-notice">Đã chuyển bộ lọc lịch sử CAMS sang phân tích tháng. Khoảng tra cứu được mở rộng ra đầy đủ các tháng liên quan; đây là cấu hình chờ áp dụng, không phải kết quả giờ/ngày. Nếu tra cứu toàn quốc, hãy chọn 1–8 tỉnh để phân tích. Chọn thêm biến nếu cần và bấm “Phân tích dữ liệu”.</p>}
      {error && <div className="ex-error" role="alert">
        <p>{error}</p>{!catalog ? <button onClick={() => setAttempt(a => a + 1)}>Thử tải catalog lại</button> : <button onClick={() => void apply()}>Thử phân tích lại</button>}</div>}
      {!catalog && !error && <PageLoading overlay message="Đang tải danh mục dữ liệu đã công bố…" />}
      {catalog && draft && <section id="expert-filters" className="ex-panel">
        <div className="ex-section-heading">
          <div>
            <p className="ex-eyebrow">THIẾT LẬP DỮ LIỆU</p>
            <h2>Dữ liệu & điều kiện phân tích</h2>
          </div>
          <span className="ex-badge">CAMS · MÔ HÌNH</span>
        </div>
        <p className="ex-note">{catalog.limitations.join(' ')} Phạm vi nguồn: {catalog.start.slice(0, 10)} → {catalog.end.slice(0, 10)}. Ngưỡng 80% ban đầu là tham số khám phá, không phải điều kiện quy chuẩn.</p>
        {draft.timeline_id !== catalog.timeline && <p className="ex-notice">Cấu hình chia sẻ đang dùng phiên công bố {draft.timeline_id}. Kết quả sẽ được tính lại trên phiên đó, không phải snapshot đã lưu. Bấm “Đặt lại” nếu muốn chuyển sang phiên mới nhất.</p>}
        <form onSubmit={e => { e.preventDefault(); void apply() }}>
          <div className="ex-filter-grid">
            <label>Nguồn<select value="cams" disabled>
              <option value="cams">CAMS · đã công bố</option>
            </select>
            </label>
            <label>Độ phân giải<select disabled value="monthly">
              <option value="monthly">Tháng</option>
            </select>
            </label>
            <label>Từ tháng<input type="month" required value={draft.start.slice(0, 7)} onChange={e => update({ start: e.target.value + '-01' })} />
            </label>
            <label>Đến tháng<input type="month" required value={draft.end.slice(0, 7)} min={draft.start.slice(0, 7)} onChange={e => { const [y, m] = e.target.value.split('-').map(Number); if (y && m) update({ end: `${e.target.value}-${new Date(Date.UTC(y, m, 0)).getUTCDate()}` }) }} />
            </label>
            <label>Độ phủ tháng tối thiểu (%)<input type="number" min="0" max="100" required value={Math.round(draft.min_coverage * 100)} onChange={e => update({ min_coverage: Number(e.target.value) / 100 })} />
            </label>
            <label>Số cặp tối thiểu<input type="number" min="3" max="120" required value={draft.min_pairs} onChange={e => update({ min_pairs: Number(e.target.value) })} />
            </label>
            <label>Cửa sổ trượt (tháng)<input type="number" min="2" max="12" required value={draft.rolling_window} onChange={e => update({ rolling_window: Number(e.target.value) })} />
            </label>
            <label>Năm so sánh với năm liền trước<input type="number" min="1900" max="2200" required value={draft.comparison_year ?? ''} onChange={e => update({ comparison_year: Number(e.target.value) || null })} />
            </label>
          </div>
          <div className="ex-choice-grid">
            <fieldset>
              <legend>Địa điểm <small>{draft.locations.length}/8 tỉnh</small>
              </legend>
              <div className="ex-options">{catalog.locations.map(p =>
                <label key={p.code}>
                  <input type="checkbox" checked={draft.locations.includes(p.code)} disabled={!draft.locations.includes(p.code) && draft.locations.length >= 8} onChange={e => update({ locations: e.target.checked ? [...draft.locations, p.code] : draft.locations.filter(x => x !== p.code) })} />{p.name}</label>)}</div>
            </fieldset>
            <fieldset>
              <legend>Chỉ số <small>{draft.metrics.length}/4 biến</small>
              </legend>
              <div className="ex-options">{Object.entries(catalog.metrics).map(([m, meta]) =>
                <label key={m}>
                  <input type="checkbox" checked={draft.metrics.includes(m)} disabled={!draft.metrics.includes(m) && draft.metrics.length >= 4} onChange={e => update({ metrics: e.target.checked ? [...draft.metrics, m] : draft.metrics.filter(x => x !== m) })} />{label(m)} <small>{meta.unit}</small>
                </label>)}</div>
            </fieldset>
          </div>
          <div className="ex-form-footer">
            <p>Thiếu dữ liệu: loại khỏi phép tính, giữ khoảng trống. Độ phủ đo khả dụng tháng, không phải mẫu giờ.</p>
            <button type="button" onClick={() => setDraft(initial(catalog))}>Đặt lại</button>
            <button className="ex-primary" disabled={loading || !draft.locations.length || !draft.metrics.length}>{loading ? 'Đang phân tích…' : 'Phân tích dữ liệu →'}</button>
          </div>
        </form>
      </section>}
      {module === 'standards' && <section className="ex-panel">
        <p className="ex-eyebrow">ĐIỀU KIỆN PHƯƠNG PHÁP</p>
        <h2>Chưa đủ điều kiện kết luận vượt QCVN</h2>
        <p>Giá trị tổng hợp tháng trong workspace này chưa chứng minh đủ kỳ trung bình, điều kiện thể tích tham chiếu và độ phủ mẫu để đối chiếu quy chuẩn.</p>
        <ul>
          <li>Cần xác minh đại lượng nồng độ và đơn vị của từng chuỗi.</li>
          <li>Cần kỳ trung bình đúng theo chất và phiên bản chuẩn áp dụng.</li>
          <li>Cần số mẫu hợp lệ/kỳ vọng và phương pháp tổng hợp được kiểm chứng.</li>
          <li>Cần xác minh phạm vi đại diện và điều kiện áp dụng cho nguồn mô hình.</li>
        </ul>
        <p className="ex-notice">Trạng thái: Chưa xác định. Không có cơ sở hiển thị “0 cửa sổ vượt” hoặc “đạt chuẩn”. Đây là hướng dẫn điều kiện, chưa phải kết quả chẩn đoán từng bản ghi.</p>
      </section>}
      {dirty && <p role="status" className="ex-notice">Bạn đang chỉnh cấu hình. Các kết quả bên dưới vẫn thuộc bộ lọc đã áp dụng; bấm “Phân tích dữ liệu” để cập nhật.</p>}
      {loading && <p role="status" className="ex-notice">Đang truy vấn dữ liệu đã công bố và tính thống kê…</p>}
      {!result && catalog && !loading && module !== 'standards' && <section className="ex-panel ex-empty">
        <h2>Sẵn sàng cho câu hỏi của bạn</h2>
        <p>Chọn tỉnh, chỉ số, khoảng tháng và bấm “Phân tích dữ liệu”. Kết quả chỉ xuất hiện khi truy vấn dữ liệu thực thành công.</p>
      </section>}
      {result && module !== 'standards' && <>
        <section className="ex-result-bar">
          <div>
            <p className="ex-eyebrow">KẾT QUẢ ĐÃ ÁP DỤNG</p>
            <strong>{result.query.start.slice(0, 7)} → {result.query.end.slice(0, 7)} · {result.query.locations.length} tỉnh · {result.query.metrics.length} biến</strong>
          </div>
          <div className="ex-actions">
            <button disabled={loading} onClick={csv}>CSV toàn bộ ({all.reduce((n, s) => n + s.points.length, 0)} dòng)</button>
            <button disabled={loading} onClick={() => download(`expert-config-${Date.now()}.json`, JSON.stringify({ query: result.query, metadata: result.metadata, limitations: result.limitations }, null, 2), 'application/json')}>Cấu hình JSON</button>
            <button onClick={() => { if (!navigator.clipboard) { setNotice('Trình duyệt không hỗ trợ sao chép. Có thể sao chép URL trên thanh địa chỉ.'); return } void navigator.clipboard.writeText(location.origin + href(module)).then(() => setNotice('Đã sao chép liên kết cấu hình. Người nhận cần quyền Expert để xem.')).catch(() => setNotice('Không sao chép được. Hãy sao chép URL trên thanh địa chỉ.')) }}>Chia sẻ cấu hình</button>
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
          <div ref={chart}>{(!module || module === 'timeseries') && <LineChart series={series} rolling={rolling} />}
            {module === 'distribution' && <Distribution series={series} />}
            {module === 'seasonality' && <Seasonality series={series} />}
            {module === 'availability' && <Seasonality series={series} coverage />}
            {module === 'spatial' && <>
              <DifferenceMap series={series} />
              <p className="ex-note">Năm {result.query.comparison_year} so với {Number(result.query.comparison_year) - 1}; chỉ so cùng các tháng lịch. Cả hai năm phải nằm trong khoảng truy vấn.</p>
            </>}
            {module === 'correlation' && <>
              <CorrelationMatrix result={result} onSelect={setSelectedPair} />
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
              </div>{!pairs.length && <p className="ex-empty">Chọn ít nhất hai biến để ghép cặp.</p>}
              {pair && <h3>{catalog?.locations.find(p => p.code === pair.location)?.name} · X: {label(pair.x)} ({result.metadata.metrics[pair.x].unit}) · Y: {label(pair.y)} ({result.metadata.metrics[pair.y].unit}) · n={pair.n}</h3>}<Scatter pair={pair} />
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
                <th scope="row">{s.name}</th>{module === 'spatial' ? <>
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
        <section className="ex-panel ex-scroll">
          <h2>Thống kê theo năm · {label(metric)}</h2>
          <p className="ex-note">Mean năm là trung bình các giá trị tháng hợp lệ, mỗi tháng có trọng số bằng nhau. n/kỳ vọng tính theo số tháng trong khoảng chọn; năm chưa đầy đủ chỉ phản ánh phần dữ liệu đó.</p>
          <table>
            <thead><tr>{['Tỉnh', 'Năm', 'Tháng hợp lệ / kỳ vọng', 'Độ phủ', 'Mean năm', 'Median tháng', 'Std mẫu', 'Min tháng', 'Max tháng', 'Điều kiện'].map(x => <th key={x}>{x}</th>)}</tr></thead>
            <tbody>{series.flatMap(s => s.annual.map(a => <tr key={`${s.location}:${a.year}`}>
              <th scope="row">{s.name}</th><td>{a.year}</td><td>{a.n} / {a.expected}</td><td>{num(a.coverage === null ? null : a.coverage * 100)}%</td>
              {[a.mean, a.median, a.std, a.minimum, a.maximum].map((v, i) => <td key={i}>{num(v)}</td>)}<td>{a.eligible ? 'Đủ điều kiện' : 'Chưa đủ độ phủ/mẫu'}</td>
            </tr>))}</tbody>
          </table>
        </section>
        <section className="ex-panel ex-scroll">
          <h2>Bảng giá trị tháng</h2>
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
        </section>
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
