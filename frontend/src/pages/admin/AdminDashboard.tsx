import { useChatContext } from '../../services/chatContext'
import { useWorkspaceActive, useWorkspaceSearch } from '../../services/workspaceActivity'
import { MetricSummary, PageHeader } from '../../components/ui/Workspace'
import { InitialPageLoading } from '../../components/ui/PageLoading'
import { ProvinceCalendarPreview } from '../../features/dashboard/components/ProvinceCalendarPreview'
import { scopeFromURL } from '../../features/dashboard/model/temporal'
import { ProvinceInformation } from '../../features/dashboard/components/ProvinceInformation'
import { SourceDetails } from '../../features/dashboard/components/SourceDetails'
import { useCallback, useMemo, useState } from 'react'
import { Button } from '../../components/ui/Button'
import { DashboardBreadcrumb } from '../../features/dashboard/components/DashboardBreadcrumb'
import { DashboardFilters } from '../../features/dashboard/components/DashboardFilters'
import { HorizontalBarChart } from '../../features/analytics/HorizontalBarChart'
import { TrendChart } from '../../features/analytics/TrendChart'
import { VietnamProvinceMap } from '../../features/geography/VietnamProvinceMap'
import { dataQuality } from '../../features/dashboard/model/dataQuality'
import { aqiLevel } from '../../features/geography/mapColorScale'
import { useAdminDashboardData } from '../../features/dashboard/hooks/useAdminDashboardData'
import { buildAdminDashboardView } from '../../features/dashboard/model/adminDashboardModel'
import { DEFAULT_FILTERS, metricOptions, periodLabel } from '../../features/dashboard/model/dashboardSelectors'
import { periodDefaults, periodYears, trendDescription } from '../../features/dashboard/model/temporal'
import { expandTrendPeriod, mergeFilterSelection } from '../../features/dashboard/model/filterPeriods'
import type { DashboardFiltersValue, Pollutant, ProvinceSnapshot } from '../../features/dashboard/types'
import { formatDecimal } from '../../utils/formatters'
import { AdminAnalytics } from './AdminAnalytics'
import { GoldAnalyticsPanel } from '../../features/dashboard/components/GoldAnalyticsPanel'

export function AdminDashboard() {
  const search = useWorkspaceSearch()
  const [selection, setFilters] = useState<Partial<DashboardFiltersValue>>(() => scopeFromURL(search))
  const { data, loading, error, retry, comparisonLoading, comparisonError, mapData, mapError } = useAdminDashboardData(selection)
  const dataReady = Boolean(data) && !loading && !error
  const visibleData = dataReady ? data : null
  const [mapLayerVisible, setMapLayerVisible] = useState(true)
  const [tab, setTab] = useState('overview')
  const scope = useMemo(() => {
    const resolution = selection.resolution ?? DEFAULT_FILTERS.resolution
    const defaults = periodDefaults(data?.metadata, resolution)
    return { ...DEFAULT_FILTERS, ...selection, resolution,
      startDate: selection.startDate || defaults.startDate, endDate: selection.endDate || defaults.endDate }
  }, [data, selection])
  const options = useMemo(() => mapData && !data
    ? metricOptions({ ...mapData, dashboardTrendRecords: [], emissionRecords: [], emissionSectors: [] })
    : metricOptions(data), [data, mapData])
  const pollutant = options.some((option) => option.value === scope.pollutant) ? scope.pollutant : options[0]?.value ?? 'pm25'
  const filters = useMemo(() => ({ ...scope, pollutant }), [scope, pollutant])
  useChatContext(filters, useWorkspaceActive())
  const view = useMemo(() => buildAdminDashboardView(visibleData, filters), [visibleData, filters])
  const years = useMemo(() => periodYears(data?.metadata, [...new Set(data?.dashboardTrendRecords.map((record) => Number(record.date.slice(0, 4))) ?? [])].sort((a, b) => b - a), scope.resolution), [data, scope.resolution])
  const { monitoring, metric, scopeLabel, selectedPollutant } = view
  const selectFilters = useCallback((next: DashboardFiltersValue) => setFilters((value) => mergeFilterSelection(value, next, filters)), [filters])
  const selectProvinceCode = useCallback((provinceCode: string) => setFilters((current) => ({ ...current, provinceCode })), [])
  const selectProvince = useCallback((province: ProvinceSnapshot) => selectProvinceCode(province.provinceCode), [selectProvinceCode])
  const clearProvince = useCallback(() => selectProvinceCode('all'), [selectProvinceCode])
  const selectPollutant = useCallback((pollutant: Pollutant) => setFilters((current) => ({ ...current, pollutant })), [])
  const period = periodLabel(filters, data?.metadata?.timezone)
  const expandedPeriod = view.chartPoints.length === 1 ? expandTrendPeriod(filters, view.chartPoints[0].timestamp, data?.metadata) : null
  const quality = useMemo(() => dataQuality(visibleData, filters), [visibleData, filters])
  const aqi = aqiLevel(view.currentAqi)

  return <main className="shell-width admin-page wrap-anywhere">
    <InitialPageLoading loading={loading} />
    <PageHeader title="Chất lượng không khí lịch sử" description="Khám phá dữ liệu CAMS theo khu vực, thời gian và chỉ số." actions={<SourceDetails metadata={data?.metadata} metric={selectedPollutant} />} />
    <DashboardBreadcrumb items={[{ id: 'country', label: 'Việt Nam', onSelect: filters.provinceCode === 'all' ? undefined : () => selectProvinceCode('all') }, ...(filters.provinceCode === 'all' ? [] : [{ id: 'province', label: scopeLabel }]), { id: 'period', label: period }]} />
    {(error || mapError) && <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-card border border-danger/25 bg-danger-soft p-4 text-sm text-danger" role="alert"><span>{error || mapError}</span><Button onClick={retry}>Thử lại</Button></div>}
    {loading && <p role="status" className="mb-3 text-xs text-muted">Đang tải dữ liệu quản lý…</p>}
    <DashboardFilters variant="admin" value={filters} years={years} pollutantOptions={options} dataReady={dataReady} loading={loading} metadata={data?.metadata} provinces={mapData?.provinceSnapshots ?? []} sectors={data?.emissionSectors ?? []} onChange={selectFilters} onReset={() => setFilters({})} onRetry={retry} />
    {comparisonError && <div role="alert" className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-danger"><span>Đã tải dữ liệu đang xem. Chưa tải được dữ liệu so sánh: {comparisonError}</span><Button onClick={retry}>Thử lại</Button></div>}
    <div className="mb-4"><MetricSummary label="Các chỉ số tổng quan" busy={loading} metrics={[
      { label: `${metric.label} trung bình`, value: formatDecimal(monitoring.metrics[selectedPollutant], metric.unit), detail: data?.metadata?.publishedTimelineId ? `${scopeLabel} · trọng số số mẫu hợp lệ` : scopeLabel },
      data?.metadata?.cadenceHours && view.currentAqi === null
        ? { label: 'Độ phủ dữ liệu', value: quality.coverage === null ? '—' : `${(quality.coverage * 100).toFixed(1)}%`, detail: `${quality.valid.toLocaleString('vi-VN')} / ${quality.expected.toLocaleString('vi-VN')} mẫu hợp lệ` }
        : { label: 'AQI tại mốc đã chọn', value: formatDecimal(view.currentAqi), detail: aqi?.label ?? 'Chọn một tỉnh và một mốc giờ/ngày', color: aqi?.textColor },
      { label: `Tỉnh có ${metric.label} cao nhất`, value: monitoring.ranking[0]?.label ?? '—', detail: monitoring.ranking[0] ? formatDecimal(monitoring.ranking[0].value, metric.unit) : period },
      { label: `Tỉnh có dữ liệu ${metric.label}`, value: dataReady ? String(monitoring.reportingProvinces) : '—', detail: 'Trong phạm vi bộ lọc' },
      { label: 'PM2.5 so với cùng kỳ', value: view.yoy === null ? '—' : `${view.yoy > 0 ? '+' : ''}${view.yoy.toFixed(1)}%`, detail: comparisonLoading ? 'Đang tải dữ liệu so sánh…' : view.comparisonYear === null ? 'Chọn năm hoặc khoảng ngày để so sánh' : `So với cùng kỳ ${view.comparisonYear - 1}`, tone: view.yoy === null ? undefined : view.yoy > 0 ? 'up' : 'down' },
    ]} /></div>
    <section className="admin-analysis-layout" aria-label="Giám sát không gian và thời gian">
      <div>
        <TrendChart dataReady={dataReady} loading={loading} title={`${metric.label} · ${scopeLabel}`} description={trendDescription(filters.resolution)} points={view.chartPoints} resolution={filters.resolution} observationContext={monitoring.observationContext} onExpandPeriod={expandedPeriod ? () => selectFilters(expandedPeriod) : undefined} metricLabel={metric.label} unit={metric.unit} fileName={`xu-huong-${selectedPollutant}-${filters.provinceCode}`} />
        <HorizontalBarChart compact dataReady={dataReady} loading={loading} eyebrow="So sánh khu vực" title={`Các tỉnh có giá trị cao nhất theo ${metric.label}`} description="Trung bình kỳ chọn" points={monitoring.ranking.slice(0, 5)} unit={metric.unit} fileName={`xep-hang-tinh-${selectedPollutant}`} selectedId={filters.provinceCode} onSelect={(point) => selectProvinceCode(point.id)} />
      </div>
      <VietnamProvinceMap metadata={mapData?.metadata} variant="admin" provinceSnapshots={mapData?.provinceSnapshots ?? []} metricMetadata={mapData?.metadata?.metrics} selectedProvinceCode={filters.provinceCode} metric="aqi" snapshotDate={mapData?.metadata?.snapshotDate} periodLabel={period} layerVisible={mapLayerVisible} onLayerVisibilityChange={setMapLayerVisible} onProvinceSelect={selectProvince} onClearProvince={clearProvince} />
    </section>
    {dataReady && data?.provinceSnapshots.filter(p => p.provinceCode === filters.provinceCode).map(p => <div key={p.provinceCode} className="selected-province-panel"><button className="mb-2 min-h-10 text-xs text-accent underline" onClick={() => setFilters(current => ({ ...current, provinceCode: 'all' }))}>Đóng thông tin tỉnh</button><ProvinceInformation province={p} metadata={data.metadata} detailHref={`/admin/province/${p.provinceCode}?${new URLSearchParams({source: data.metadata?.source ?? '', timeline_id: data.metadata?.publishedTimelineId ?? '', compatibility_id: data.metadata?.compatibilityId ?? ''})}`} /></div>)}
    {dataReady && filters.provinceCode !== 'all' && data?.metadata && <ProvinceCalendarPreview code={filters.provinceCode} metadata={data.metadata} onDaySelect={date => setFilters(current => ({ ...current, resolution: 'daily', startDate: date, endDate: date, year: 'all', month: 'all', timelineId: data.metadata?.publishedTimelineId ?? undefined, compatibilityId: data.metadata?.compatibilityId ?? undefined, source: data.metadata?.source }))} />}
    <GoldAnalyticsPanel metadata={visibleData?.metadata} pollutant={selectedPollutant} provinceCode={filters.provinceCode} />
    <AdminAnalytics provinces={mapData?.provinceSnapshots} data={visibleData} filters={filters} view={view} loading={loading} tab={tab} onTabChange={setTab} onPollutantSelect={selectPollutant} onExpandPeriod={expandedPeriod ? () => selectFilters(expandedPeriod) : undefined} />
  </main>
}
