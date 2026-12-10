import { DataTable, TableRegion } from '../../components/ui/DataTable'
import { useEffect, useState } from 'react'
import { metricName } from '../expert/formatting'
import { readExceedances } from './api'

type Threshold = {
  pollutant: string
  period: string
  limit: string | number
  unit: string
  effective_start: string
  effective_end: string | null
  source: string
}
type Registry = { regulation: string; thresholds: Threshold[] }
const periods: Record<string, string> = { '1h': '1 giờ', '8h': '8 giờ', '24h': '24 giờ', annual: 'Năm' }
const number = new Intl.NumberFormat('vi-VN')

export function QcvnCatalog() {
  const [registry, setRegistry] = useState<Registry | null>(null)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const [search, setSearch] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    readExceedances<Registry>('/standards', controller.signal).then(data => {
      if (!Array.isArray(data.thresholds) || typeof data.regulation !== 'string') throw new Error('Danh mục quy chuẩn chưa hợp lệ.')
      if (!controller.signal.aborted) setRegistry(data)
    }).catch(error => { if (!controller.signal.aborted) setError(error.message) })
    return () => controller.abort()
  }, [retry])

  const terms = search.toLowerCase().split(/[\s,]+/).filter(Boolean)
  const rows = registry?.thresholds.filter(row => {
    const label = `${metricName(row.pollutant)} ${row.pollutant} ${row.period} ${periods[row.period]}`.toLowerCase()
    return terms.every(term => label.includes(term))
  }) ?? []
  const source = registry?.thresholds[0]?.source
  return <section className="rounded-xl border border-border bg-surface p-4 sm:p-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="font-semibold">Giới hạn nồng độ {registry?.regulation}</h2>
      {source && <a href={source} target="_blank" rel="noreferrer" className="text-sm text-accent underline">Văn bản nguồn</a>}
    </div>
    {error ? <div className="mt-3 flex flex-wrap gap-3 text-sm">
      <p role="alert">{error}</p>
      <button className="text-accent underline" onClick={() => { setError(''); setRetry(n => n + 1) }}>Thử lại</button>
    </div> : !registry ? <p role="status" className="mt-3 text-sm text-muted">Đang tải danh mục quy chuẩn…</p> : <>
      <label className="mt-3 grid max-w-xs gap-1.5 text-sm">Tìm trong bảng quy chuẩn
        <input type="search" value={search} onChange={event => setSearch(event.target.value)}
          placeholder="PM2.5, 24 giờ…" className="min-h-10 rounded-lg border border-border bg-page px-3" />
      </label>
      <TableRegion className="mt-3 max-h-64" label="Bảng giới hạn QCVN">
        <DataTable className="data-table w-full min-w-[540px] text-left text-sm tabular-nums">
          <thead className="sticky top-0 bg-surface-subtle text-muted">
            <tr>{['Chất ô nhiễm', 'Kỳ trung bình', 'Ngưỡng', 'Đơn vị', 'Từ ngày', 'Đến trước ngày'].map((label, index) =>
              <th data-align={index === 2 ? 'right' : undefined} key={label} scope="col" className="px-2 py-2 font-medium">{label}</th>)}</tr>
          </thead>
          <tbody>{rows.map(row => <tr key={`${row.pollutant}/${row.period}/${row.effective_start}`}>
            <th scope="row" className="px-2 py-2 font-medium">{metricName(row.pollutant)}</th>
            <td className="px-2 py-2">{periods[row.period]}</td>
            <td data-align="right">{number.format(Number(row.limit))}</td>
            <td className="px-2 py-2">{row.unit}</td>
            <td className="px-2 py-2">{row.effective_start}</td>
            <td className="px-2 py-2">{row.effective_end ?? '—'}</td>
          </tr>)}{!rows.length && <tr><td colSpan={6} data-empty>Không có ngưỡng khớp tìm kiếm.</td></tr>}</tbody>
        </DataTable>
      </TableRegion>
    </>}
  </section>
}
