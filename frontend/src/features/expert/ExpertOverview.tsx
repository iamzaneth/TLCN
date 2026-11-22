import { useEffect, useState } from 'react'
import type { Analysis, Catalog } from './types'
import { initialConfig, configSearch, periodPreset } from './config'
import { authenticatedFetch } from '../../auth/client'
import { LineChart } from './ExpertCharts'
import { ExpertProvinceMap } from './ExpertProvinceMap'
import { metricName, num } from './formatting'

export function ExpertOverview({ catalog }: { catalog: Catalog }) {
  const [preview, setPreview] = useState<Analysis | null>(null), [error, setError] = useState(''), [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController(), base = initialConfig(catalog)
    const config = { ...base, ...periodPreset(catalog, 24), locations: base.locations.slice(0, 3), metrics: [catalog.metrics.pm25 ? 'pm25' : base.metrics[0]] }
    if (!config.locations.length || !config.metrics[0]) return
    authenticatedFetch('/api/expert/analysis', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(config), signal: AbortSignal.any([controller.signal, AbortSignal.timeout(120000)]) }).then(async r => { if (!r.ok) throw new Error('Không tải được tổng quan từ phiên công bố.'); return r.json() as Promise<Analysis> }).then(data => { if (!controller.signal.aborted) { setPreview(data); setError('') } }).catch(e => { if (!controller.signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [catalog, attempt])
  const canPreview = catalog.locations.length > 0 && Object.keys(catalog.metrics).length > 0
  const covered = preview?.series.reduce((n, s) => n + s.statistics.n, 0), expected = preview?.series.reduce((n, s) => n + s.statistics.expected, 0)
  const presets = [['PM2.5 · Diễn biến', 'timeseries', ['pm25']], ['PM10 · Phân bố', 'distribution', ['pm10']], ['Chu kỳ theo tháng', 'seasonality', ['pm25']], ['So sánh nhiều tỉnh', 'timeseries', ['pm25']], ['Tương quan chất', 'correlation', ['pm25', 'pm10']]] as const
  return <>
    <div className="ex-kpis ex-catalog-kpis">{[['Phạm vi lịch sử', `${catalog.start.slice(0, 7)} → ${catalog.end.slice(0, 7)}`], ['Tỉnh trong danh mục', String(catalog.locations.length)], ['Biến có đơn vị', String(Object.keys(catalog.metrics).length)], ['Độ phủ bản xem trước', expected ? `${num(covered! / expected * 100)}%` : '—']].map(([name, value]) => <article key={name}><p>{name}</p><strong>{value}</strong></article>)}</div>
    <div className="ex-overview-grid"><section className="ex-panel"><div className="ex-section-heading"><h2>Địa lý & độ phủ tháng</h2><a href="/expert/history">Mở bản đồ lịch sử →</a></div><ExpertProvinceMap series={preview?.series ?? []} config={preview?.query} locations={catalog.locations} /></section>
      <section className="ex-panel"><div className="ex-section-heading"><h2>Xu hướng lịch sử · {metricName(preview?.query.metrics[0] ?? 'pm25')}</h2></div><p className="ex-note">Bản xem trước mặc định · tối đa 3 tỉnh đầu danh mục · 24 tháng cuối có trong danh mục. Bộ lọc bên dưới tạo phân tích riêng.</p>
        {!canPreview ? <p className="ex-empty">Danh mục chưa có tỉnh hoặc biến đủ điều kiện xem trước.</p> : error ? <p role="alert">{error} <button onClick={() => setAttempt(n => n + 1)}>Thử tải tổng quan lại</button></p> : preview ? <><LineChart series={preview.series} timezone={preview.metadata.timezone} /><a className="ex-context-link" href={'/expert/timeseries' + configSearch(preview.query)}>Tiếp tục với cấu hình này →</a></> : <p role="status" className="ex-empty">Đang tải bản xem trước CAMS…</p>}
        <div className="ex-quick-analysis"><h3>Bắt đầu từ câu hỏi</h3>{presets.filter(([, , metrics]) => metrics.every(m => m in catalog.metrics)).map(([name, slug, metrics]) => <a key={name} href={`/expert/${slug}${configSearch({ ...initialConfig(catalog), metrics: [...metrics] })}`}>{name}<span>→</span></a>)}</div>
      </section></div>
    <details className="ex-panel ex-publication"><summary>Phiên CAMS đang công bố · {catalog.timeline}</summary><p className="ex-note">{catalog.limitations.join(' ')} Số tỉnh trong danh mục không khẳng định mọi tỉnh có đủ dữ liệu. Độ phủ xem trước chỉ tính các chuỗi được hiển thị.</p></details>
  </>
}
