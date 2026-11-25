import { useChatContext } from '../../services/chatContext'
import { useWorkspaceActive, useWorkspaceSearch } from '../../services/workspaceActivity'
import { AccountBar } from '../../auth/AccountBar'
import { InitialPageLoading } from '../../components/ui/PageLoading'
import { ProvinceCalendarPreview } from '../../features/dashboard/components/ProvinceCalendarPreview'
import { scopeFromURL } from '../../features/dashboard/model/temporal'
import { ProvinceInformation } from '../../features/dashboard/components/ProvinceInformation'
import { SourceDetails } from '../../features/dashboard/components/SourceDetails'
import { useCallback, useMemo, useState } from 'react'
import { Button } from '../../components/ui/Button'
import { DashboardBreadcrumb } from '../../features/dashboard/components/DashboardBreadcrumb'
import { DashboardFilters } from '../../features/dashboard/components/DashboardFilters'
import { KpiCard } from '../../features/dashboard/components/KpiCard'
import { HorizontalBarChart } from '../../features/analytics/HorizontalBarChart'
import { TrendChart } from '../../features/analytics/TrendChart'
import { VietnamProvinceMap } from '../../features/geography/VietnamProvinceMap'
import { dataQuality } from '../../features/dashboard/model/dataQuality'
import { aqiLevel } from '../../features/geography/mapColorScale'
import { useAdminDashboardData } from '../../features/dashboard/hooks/useAdminDashboardData'
import { buildAdminDashboardView } from '../../features/dashboard/model/adminDashboardModel'
import { DEFAULT_FILTERS, metricOptions, periodLabel } from '../../features/dashboard/model/dashboardSelectors'
import { periodDefaults, periodYears, temporalQuery, trendDescription } from '../../features/dashboard/model/temporal'
import { expandTrendPeriod, mergeFilterSelection } from '../../features/dashboard/model/filterPeriods'
import type { DashboardFiltersValue, Pollutant, ProvinceSnapshot } from '../../features/dashboard/types'
import { formatDecimal } from '../../utils/formatters'
import { AdminAnalytics } from './AdminAnalytics'
import { GoldAnalyticsPanel } from '../../features/dashboard/components/GoldAnalyticsPanel'
import { AdminNavigation } from './AdminNavigation'

export function AdminDashboard() {
  const search = useWorkspaceSearch()
  const [selection, setFilters] = useState<Partial<DashboardFiltersValue>>(() => scopeFromURL(search))
  const query = temporalQuery(selection)
  const { data, loading, error, retry, comparisonLoading, comparisonError } = useAdminDashboardData(query)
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
  const options = useMemo(() => metricOptions(data), [data])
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

  return <main className="mx-auto w-full max-w-[1800px] px-8 pt-6 pb-8 wrap-anywhere max-md:px-4 max-md:pt-4">
    <InitialPageLoading loading={loading} />
    <header className="mb-3 flex flex-wrap items-center justify-between gap-3">
      <div><h1 className="text-xl font-semibold tracking-tight text-heading">Tổng quan điều hành</h1></div>
      <div className="flex items-center gap-3"><SourceDetails metadata={data?.metadata} metric={selectedPollutant} /><AccountBar /></div>
    </header>
    <AdminNavigation active="air" />

    <DashboardBreadcrumb items={[{ id: 'country', label: 'Việt Nam', onSelect: filters.provinceCode === 'all' ? undefined : () => selectProvinceCode('all') }, ...(filters.provinceCode === 'all' ? [] : [{ id: 'province', label: scopeLabel }]), { id: 'period', label: period }]} />
    {error && <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-card border border-danger/25 bg-danger-soft p-4 text-sm text-danger" role="alert"><span>{error}</span><Button onClick={retry}>Thử lại</Button></div>}
    {loading && <p role="status" className="mb-3 text-xs text-muted">Đang tải dữ liệu quản lý…</p>}
    <DashboardFilters variant="admin" value={filters} years={years} pollutantOptions={options} dataReady={dataReady} loading={loading} metadata={data?.metadata} provinces={data?.provinceSnapshots ?? []} sectors={data?.emissionSectors ?? []} onChange={selectFilters} onReset={() => setFilters({})} onRetry={retry} />
    {comparisonError && <div role="alert" className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-danger"><span>Đã tải dữ liệu đang xem. Chưa tải được dữ liệu so sánh: {comparisonError}</span><Button onClick={retry}>Thử lại</Button></div>}
    <section className="mb-4 grid grid-cols-5 gap-3 max-[1199px]:grid-cols-3 max-md:grid-cols-2" aria-label="Các chỉ số tổng quan" aria-busy={loading}>
      <KpiCard icon="chart" label={`${metric.label} trung bình`} value={formatDecimal(monitoring.metrics[selectedPollutant], metric.unit)} detail={data?.metadata?.publishedTimelineId ? `${scopeLabel} · trọng số số mẫu hợp lệ` : scopeLabel} tone="yellow" loading={loading} />
      {data?.metadata?.cadenceHours && view.currentAqi === null ? <KpiCard icon="layers" label="Độ phủ dữ liệu" value={quality.coverage === null ? '—' : `${(quality.coverage * 100).toFixed(1)}%`} detail={`${quality.valid.toLocaleString('vi-VN')} / ${quality.expected.toLocaleString('vi-VN')} mẫu hợp lệ`} loading={loading} /> : <KpiCard icon="air" label="AQI tại mốc đã chọn" value={formatDecimal(view.currentAqi)} detail={aqi?.label ?? 'Chọn một tỉnh và một mốc giờ/ngày'} valueColor={aqi?.textColor} loading={loading} />}
      <KpiCard icon="location" label={`Tỉnh có ${metric.label} cao nhất`} value={monitoring.ranking[0]?.label ?? 'Chưa có dữ liệu'} detail={monitoring.ranking[0] ? formatDecimal(monitoring.ranking[0].value, metric.unit) : period} loading={loading} />
      <KpiCard icon="layers" label={`Tỉnh có dữ liệu ${metric.label}`} value={dataReady ? `${monitoring.reportingProvinces}` : 'Chưa có dữ liệu'} detail="Trong phạm vi bộ lọc" loading={loading} />
      <KpiCard icon="chart" label="PM2.5 so với cùng kỳ năm trước" value={view.yoy === null ? 'Chưa có dữ liệu' : `${view.yoy > 0 ? '+' : ''}${view.yoy.toFixed(1)}%`} detail={comparisonLoading ? 'Đang tải dữ liệu so sánh…' : view.comparisonYear === null ? 'Chọn năm hoặc khoảng ngày để so sánh' : filters.startDate || filters.endDate ? 'So với cùng khoảng ngày năm trước' : `So với cùng kỳ ${view.comparisonYear - 1}`} trend={view.yoy === null ? 'neutral' : view.yoy > 0 ? 'up' : 'down'} loading={loading || comparisonLoading} />
    </section>
    <section className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] items-stretch gap-4 max-lg:grid-cols-1" aria-label="Giám sát không gian và thời gian">
      <VietnamProvinceMap metadata={dataReady ? data?.metadata : null} variant="admin" provinceSnapshots={visibleData?.provinceSnapshots ?? []} metricMetadata={data?.metadata?.metrics} selectedProvinceCode={filters.provinceCode} metric="aqi" snapshotDate={visibleData?.metadata?.snapshotDate} periodLabel={period} layerVisible={mapLayerVisible} onLayerVisibilityChange={setMapLayerVisible} onProvinceSelect={selectProvince} onClearProvince={clearProvince} />
      <div className="grid min-w-0 content-start gap-4 max-lg:grid-cols-2 max-md:grid-cols-1">
        <TrendChart compact dataReady={dataReady} loading={loading} title={`${metric.label} · ${scopeLabel}`} description={trendDescription(filters.resolution)} points={view.chartPoints} resolution={filters.resolution} observationContext={monitoring.observationContext} onExpandPeriod={expandedPeriod ? () => selectFilters(expandedPeriod) : undefined} metricLabel={metric.label} unit={metric.unit} fileName={`xu-huong-${selectedPollutant}-${filters.provinceCode}`} />
        <HorizontalBarChart compact dataReady={dataReady} loading={loading} eyebrow="So sánh khu vực" title={`Các tỉnh có giá trị cao nhất theo ${metric.label}`} description="Trung bình kỳ chọn" points={monitoring.ranking.slice(0, 5)} unit={metric.unit} fileName={`xep-hang-tinh-${selectedPollutant}`} selectedId={filters.provinceCode} onSelect={(point) => selectProvinceCode(point.id)} />
      </div>
    </section>
    {dataReady && data?.provinceSnapshots.filter(p => p.provinceCode === filters.provinceCode).map(p => <div key={p.provinceCode} className="selected-province-panel"><button className="mb-2 min-h-10 text-xs text-accent underline" onClick={() => setFilters(current => ({ ...current, provinceCode: 'all' }))}>Đóng thông tin tỉnh</button><ProvinceInformation province={p} metadata={data.metadata} detailHref={`/admin/province/${p.provinceCode}?${new URLSearchParams({source: data.metadata?.source ?? '', timeline_id: data.metadata?.publishedTimelineId ?? '', compatibility_id: data.metadata?.compatibilityId ?? ''})}`} /></div>)}
    {dataReady && filters.provinceCode !== 'all' && data?.metadata && <ProvinceCalendarPreview code={filters.provinceCode} metadata={data.metadata} onDaySelect={date => setFilters(current => ({ ...current, resolution: 'daily', startDate: date, endDate: date, year: 'all', month: 'all', timelineId: data.metadata?.publishedTimelineId ?? undefined, compatibilityId: data.metadata?.compatibilityId ?? undefined, source: data.metadata?.source }))} />}
    <GoldAnalyticsPanel metadata={visibleData?.metadata} pollutant={selectedPollutant} provinceCode={filters.provinceCode} />
    <AdminAnalytics data={visibleData} filters={filters} view={view} loading={loading} tab={tab} onTabChange={setTab} onPollutantSelect={selectPollutant} onExpandPeriod={expandedPeriod ? () => selectFilters(expandedPeriod) : undefined} />
  </main>
}
