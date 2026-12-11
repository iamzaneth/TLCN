import { DataTable, TableRegion } from '../../components/ui/DataTable'
import type { AdminDashboardData, DashboardFiltersValue, Pollutant, ProvinceSnapshot } from '../../features/dashboard/types'
import type { AdminDashboardView } from '../../features/dashboard/model/adminDashboardModel'
import { AnalyticsTabs } from '../../features/dashboard/components/AnalyticsTabs'
import { DashboardComparison } from '../../features/dashboard/components/DashboardComparison'
import { DataQualityPanel } from '../../features/dashboard/components/DataQualityPanel'
import { PollutantMetrics } from '../../features/dashboard/components/PollutantMetrics'
import { PriorityAreasTable } from '../../features/dashboard/components/PriorityAreasTable'
import { TrendChart } from '../../features/analytics/TrendChart'
import { isFullYearPeriod } from '../../features/dashboard/model/dashboardSelectors'
import { loadAdminDashboardData } from '../../features/dashboard/api/adminDashboardApi'
import { trendDescription } from '../../features/dashboard/model/temporal'
import { isNumber } from '../../features/dashboard/model/dashboardSelectors'
import { formatDecimal } from '../../utils/formatters'

const TABS = [{ id: 'overview', label: 'Tổng quan' }, { id: 'pollutants', label: 'Chất ô nhiễm' }, { id: 'provinces', label: 'Tỉnh, thành phố' }, { id: 'qcvn', label: 'Ngưỡng chất lượng không khí' }, { id: 'quality', label: 'Chất lượng dữ liệu' }, { id: 'history', label: 'Lịch sử' }]
interface Props {
  data: AdminDashboardData | null
  provinces?: ProvinceSnapshot[]
  filters: DashboardFiltersValue
  view: AdminDashboardView
  loading: boolean
  tab: string
  onTabChange: (tab: string) => void
  onPollutantSelect: (pollutant: Pollutant) => void
  onExpandPeriod?: () => void
}
export function AdminAnalytics({ data, provinces, filters, view, loading, tab, onTabChange, onPollutantSelect, onExpandPeriod }: Props) {
  const trend = <TrendChart dataReady={Boolean(data)} loading={loading} compact title={`${view.metric.label} · ${view.scopeLabel}`} description={trendDescription(filters.resolution)} points={view.chartPoints} resolution={filters.resolution} observationContext={view.monitoring.observationContext} onExpandPeriod={onExpandPeriod} metricLabel={view.metric.label} unit={view.metric.unit} fileName={`phan-tich-${view.selectedPollutant}-${filters.provinceCode}`} />
  const fullYear = isFullYearPeriod(filters)
  const thresholdRows = fullYear ? (data?.annualProvinceSummaries ?? []).filter((row) => row.year === filters.year && row.exceedanceDays !== null && (filters.provinceCode === 'all' || row.provinceCode === filters.provinceCode)) : []
  const tabs=TABS.filter(item => item.id !== 'qcvn' || thresholdRows.length > 0)
  const values=view.monitoring.records.map(row=>row[filters.pollutant]).filter(isNumber)
  return <AnalyticsTabs tabs={tabs} value={tab} onChange={onTabChange}>
    {tab === 'overview' && <section className="grid grid-cols-4 gap-3 rounded-card border border-border bg-surface p-4 max-sm:grid-cols-2" aria-label="Thống kê trong kỳ">{[
      ['Thấp nhất',formatDecimal(values.length?Math.min(...values):null,view.metric.unit)],
      ['Cao nhất',formatDecimal(values.length?Math.max(...values):null,view.metric.unit)],
      ['Mẫu có giá trị',values.length.toLocaleString('vi-VN')],
      ['Vùng báo cáo',view.monitoring.reportingProvinces.toString()],
    ].map(([label,value])=><div key={label}><p className="text-xs text-muted">{label}</p><strong className="mt-2 block text-lg font-semibold text-heading">{data?value:'—'}</strong></div>)}</section>}
    {tab === 'history' && <DashboardComparison data={data} provinces={provinces} filters={filters} years={view.years} unit={view.metric.unit} loading={loading} load={loadAdminDashboardData} />}
    {tab === 'pollutants' && <div className="grid grid-cols-[minmax(240px,1fr)_minmax(0,2fr)] gap-4 max-md:grid-cols-1"><div className="max-h-[330px] overflow-y-auto"><PollutantMetrics metrics={view.monitoring.metrics} metadata={data?.metadata?.metrics} pollutants={view.availableMetrics} selected={view.selectedPollutant} onSelect={onPollutantSelect} /></div>{trend}</div>}
    {tab === 'provinces' && <PriorityAreasTable />}
    {tab === 'qcvn' && <section className="rounded-card border border-border bg-surface p-5"><h2 className="text-sm font-semibold text-heading">Theo dõi ngưỡng chất lượng không khí</h2><p className="mt-2 text-xs leading-relaxed text-muted">Số ngày vượt ngưỡng do nguồn cung cấp; chưa thể xác nhận mức tuân thủ theo QCVN.</p>{thresholdRows.length > 0 ? <TableRegion className="mt-4 max-h-[300px]" label="Số ngày vượt ngưỡng do nguồn cung cấp"><DataTable className="min-w-[420px]"><thead><tr><th scope="col" className="p-2">Tỉnh, thành phố</th><th scope="col" data-align="right">Năm</th><th scope="col" data-align="right">Số ngày vượt ngưỡng của nguồn</th></tr></thead><tbody>{thresholdRows.map((row) => <tr key={row.provinceCode}><td className="border-t border-border p-2">{row.provinceName}</td><td data-align="right">{row.year}</td><td data-align="right">{row.exceedanceDays}</td></tr>)}</tbody></DataTable></TableRegion> : <p className="mt-4 text-sm text-muted">{fullYear ? 'Chưa có số ngày vượt ngưỡng cho kỳ này.' : 'Chọn chế độ Ngày hoặc Tháng, sau đó chọn cả một năm trong lịch để xem số liệu.'}</p>}</section>}
    {tab === 'quality' && <DataQualityPanel data={data} filters={filters} />}
  </AnalyticsTabs>
}
