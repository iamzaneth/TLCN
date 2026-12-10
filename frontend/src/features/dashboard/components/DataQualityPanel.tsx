import { DataTable, TableRegion } from '../../../components/ui/DataTable'
import type { DashboardData, DashboardFiltersValue } from '../types'
import { dataQuality } from '../model/dataQuality'
import { isNumber, METRIC_META } from '../model/dashboardSelectors'
import { formatDate } from '../../../utils/dates'
import { aggregationLabel, metricLabel, qualityLabel, sourceLabel, unitLabel } from '../../../utils/labels'

export function DataQualityPanel({ data, filters }: { data: DashboardData | null; filters: DashboardFiltersValue }) {
  const { rows, valid, expected, missing } = dataQuality(data, filters)
  const provinces = new Set(rows.filter((row) => isNumber(row[filters.pollutant])).map((row) => row.provinceCode)).size
  return <section className="rounded-card border border-border bg-surface p-5">
    <h2 className="text-sm font-semibold text-heading">Kiểm tra dữ liệu · {METRIC_META[filters.pollutant].label}</h2>
    <dl className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4">{[
      ['Số mẫu dự kiến', String(expected)], ['Mẫu hợp lệ', String(valid)], ['Giá trị thiếu / không hợp lệ', String(missing)], ['Tỉnh có giá trị', String(provinces)],
    ].map(([label, value]) => <div key={label}><dt className="text-xs text-muted">{label}</dt><dd className="mt-2 text-2xl font-semibold text-heading tabular-nums">{data ? value : '—'}</dd></div>)}</dl>
    {expected > 0 && <p className="mt-4 text-xs leading-relaxed text-muted">Độ phủ {((valid / expected) * 100).toFixed(1)}% · {((missing / expected) * 100).toFixed(1)}% dữ liệu thiếu hoặc không hợp lệ.</p>}
    <details className="mt-3 border-t border-border pt-3 text-xs text-muted"><summary className="cursor-pointer">Nguồn và chất lượng các chỉ số ⓘ</summary>
    {data?.metadata?.temporalOrigin === 'interpolated' && <p className="mt-3 rounded-lg bg-accent-soft p-3 text-xs text-accent">Một số mốc giờ được ước tính từ dữ liệu nguồn.</p>}
    {data?.metadata && <dl className="mt-4 grid gap-2 border-t border-border pt-4 text-xs text-muted"><div><dt className="inline font-medium">Nguồn: </dt><dd className="inline">{sourceLabel(data.metadata.source)}</dd></div><div><dt className="inline font-medium">Độ phân giải thời gian: </dt><dd className="inline">{aggregationLabel(data.metadata.temporalAggregation)}</dd></div><div><dt className="inline font-medium">Khoảng dữ liệu nguồn: </dt><dd className="inline">{formatDate(data.metadata.start)} → {formatDate(data.metadata.end)}</dd></div></dl>}
      {data?.metadata && <TableRegion className="mt-3" label="Đơn vị và chất lượng chỉ số"><DataTable><thead><tr><th>Chỉ số</th><th>Đơn vị</th><th>Chất lượng</th></tr></thead><tbody>{Object.entries(data.metadata.metrics).map(([key,value])=>value&&<tr key={key}><td>{metricLabel(key)}</td><td>{key === 'aqi' ? 'Chỉ số AQI' : unitLabel(value.unit)}</td><td>{qualityLabel(value.qualityStatus)}</td></tr>)}</tbody></DataTable></TableRegion>}
    </details>
  </section>
}
