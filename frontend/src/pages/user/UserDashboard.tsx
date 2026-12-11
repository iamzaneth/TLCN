import { Panel } from '../../components/ui/Workspace'
import { useChatContext } from '../../services/chatContext'
import { useWorkspaceActive, useWorkspaceRoute, WorkspaceActivityContext } from '../../services/workspaceActivity'
import { InitialPageLoading } from '../../components/ui/PageLoading'
import { analysisFromHistory, expertNavigation, historySearch, historySelection } from '../../features/expert/navigation'
import { ProvinceCalendarPreview } from '../../features/dashboard/components/ProvinceCalendarPreview'
import { scopeFromURL } from '../../features/dashboard/model/temporal'
import { ProvinceInformation } from '../../features/dashboard/components/ProvinceInformation'
import { SourceDetails } from '../../features/dashboard/components/SourceDetails'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { DashboardBreadcrumb } from '../../features/dashboard/components/DashboardBreadcrumb'
import { DashboardFilters } from '../../features/dashboard/components/DashboardFilters'
import { ConcentrationSummary } from '../../features/dashboard/components/ConcentrationSummary'
import { AQISummaryCard } from '../../features/dashboard/components/AQISummaryCard'
import { PollutantMetrics } from '../../features/dashboard/components/PollutantMetrics'
import { ObservationTable } from '../../features/dashboard/components/ObservationTable'
import { DashboardComparison } from '../../features/dashboard/components/DashboardComparison'
import { Button } from '../../components/ui/Button'
import { TrendChart } from '../../features/analytics/TrendChart'
import { VietnamProvinceMap } from '../../features/geography/VietnamProvinceMap'
import { useScopedDashboard } from '../../features/dashboard/hooks/useScopedDashboard'
import { basicPollutants, buildMonitoringView, DEFAULT_FILTERS, metricCategory, metricOptions, periodLabel } from '../../features/dashboard/model/dashboardSelectors'
import { periodDefaults, periodYears, trendDescription } from '../../features/dashboard/model/temporal'
import { loadDashboardData } from '../../features/dashboard/api/dashboardApi'
import { expandTrendPeriod, mergeFilterSelection } from '../../features/dashboard/model/filterPeriods'
import type { DashboardFiltersValue, Pollutant, ProvinceSnapshot } from '../../features/dashboard/types'

export default function UserDashboard({ expert = false }: { expert?: boolean }) {
  const active = useWorkspaceActive(), route = useWorkspaceRoute(), routeURL = new URL(route, location.origin), search = routeURL.search
  const pathname = routeURL.pathname
  const [selection, setFilters] = useState<Partial<DashboardFiltersValue>>(() => expert ? historySelection(search) : scopeFromURL(search))
  const { data, loading, error, retry, query, mapData, mapError } = useScopedDashboard(loadDashboardData, selection)
  const dataReady = Boolean(data) && !loading && !error
  const [mapLayerVisible, setMapLayerVisible] = useState(true)
  const [comparisonOpen, setComparisonOpen] = useState(false)
  const [comparisonVisited, setComparisonVisited] = useState(false)
  const [observationsOpen, setObservationsOpen] = useState(false)
  const options = useMemo(() => mapData && !data
    ? metricOptions({ ...mapData, dashboardTrendRecords: [], emissionRecords: [], emissionSectors: [] })
    : metricOptions(data), [data, mapData])
  const selectedPollutant = selection.pollutant ?? (expert ? 'pm25' : DEFAULT_FILTERS.pollutant)
  const pollutant = options.some((option) => option.value === selectedPollutant) ? selectedPollutant : options[0]?.value ?? 'pm25'
  const group = metricCategory(pollutant)
  const metricHeading = group === 'weather' ? 'Khí tượng' : group === 'columns' ? 'Khí tổng cột / AOD' : 'Chất ô nhiễm chính'
  const pollutants = useMemo(() => group === 'pollutants' ? basicPollutants(data) : options.filter(option=>option.group===group).map(option=>option.value), [data, group, options])
  const resolution = selection.resolution ?? DEFAULT_FILTERS.resolution
  const filters = useMemo(() => {
    const defaults = periodDefaults(data?.metadata, resolution)
    return { ...DEFAULT_FILTERS, ...selection, ...(expert ? {source: 'cams', timelineId: selection.timelineId ?? data?.metadata?.publishedTimelineId ?? undefined, compatibilityId: selection.compatibilityId ?? data?.metadata?.compatibilityId ?? undefined} : {}), pollutant, resolution,
      startDate: selection.startDate || defaults.startDate, endDate: selection.endDate || defaults.endDate }
  }, [data, selection, pollutant, resolution, expert])
  useChatContext(filters, active)
  const view = useMemo(() => buildMonitoringView(dataReady ? data : null, filters, false), [data, dataReady, filters])
  const years = useMemo(() => periodYears(data?.metadata, [...new Set(data?.dashboardTrendRecords.map((record) => Number(record.date.slice(0, 4))) ?? [])].sort((a, b) => b - a), resolution), [data, resolution])
  const selectFilters = useCallback((next: DashboardFiltersValue) => setFilters((value) => mergeFilterSelection(value, next, filters)), [filters])
  const selectProvince = useCallback((province: ProvinceSnapshot) => setFilters((value) => ({ ...value, provinceCode: province.provinceCode })), [])
  const clearProvince = useCallback(() => setFilters(value => ({ ...value, provinceCode: 'all' })), [])
  const selectPollutant = useCallback((next: Pollutant) => setFilters((value) => ({ ...value, pollutant: next })), [])
  const period = periodLabel(filters, data?.metadata?.timezone)
  const expandedPeriod = view.chartPoints.length === 1 ? expandTrendPeriod(filters, view.chartPoints[0].timestamp, data?.metadata) : null

  useEffect(() => {
    if (!expert || !dataReady || !active) return
    const params = new URLSearchParams(historySearch(filters, data?.metadata, search))
    const transfer = analysisFromHistory(filters, data?.metadata)
    if (transfer) {
      const configuration = new URL(transfer, window.location.origin).searchParams
      for (const key of ['config', 'from_history', 'origin_resolution', 'origin_start', 'origin_end']) {
        const value = configuration.get(key)
        if (value) params.set(key, value)
      }
    } else params.delete('config')
    const next = params.toString()
    if (next === window.location.search.slice(1)) return
    window.history.replaceState(null, '', `${window.location.pathname}?${next}`)
    window.dispatchEvent(new Event('expert:scope'))
  }, [expert, dataReady, filters, data?.metadata, active, search])
  useEffect(() => { if (!expert) return; const restore = () => { if (location.pathname === pathname) setFilters(historySelection(location.search)) }; window.addEventListener('popstate', restore); return () => window.removeEventListener('popstate', restore) }, [expert, pathname])
  const analysisHref = dataReady ? analysisFromHistory(filters, data?.metadata) : null

  return <main className={`${expert ? 'expert-history-dashboard ' : ''}mx-auto w-full max-w-[1800px] px-8 pt-6 pb-8 wrap-anywhere max-md:px-4 max-md:pt-4`}>
    <InitialPageLoading loading={loading} />
    <Panel className="history-source-toolbar mb-4" aria-label="Nguồn và phân tích lịch sử">
      <div>
        <h2 className="text-base font-semibold text-heading">Lịch sử mô hình CAMS</h2>
        <p className="mt-1 text-xs text-muted">Phân tích theo tháng giữ tỉnh, biến và phiên công bố đang xem.</p>
      </div>
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <SourceDetails metadata={data?.metadata} metric={pollutant} />
        {expert && <a className="text-accent underline underline-offset-4" href={expertNavigation('live', '?' + historySearch(filters, data?.metadata, search))}>Xem Live cùng tỉnh</a>}
        {expert && (analysisHref ? <a className="inline-flex min-h-10 items-center rounded-md bg-accent px-3 text-white" href={analysisHref}>Phân tích sâu theo tháng →</a>
          : <button disabled className="rounded-md border border-border px-3 py-2 text-muted" title="Chọn AQI hoặc một biến có đơn vị từ CAMS và khoảng thời gian hợp lệ.">Phân tích sâu theo tháng</button>)}
      </div>
    </Panel>
    <DashboardBreadcrumb items={[{ id: 'country', label: 'Việt Nam', onSelect: filters.provinceCode === 'all' ? undefined : () => setFilters((value) => ({ ...value, provinceCode: 'all' })) }, ...(filters.provinceCode === 'all' ? [] : [{ id: 'province', label: view.scopeLabel }])]} />
    {(error || mapError) && <div role="alert" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-card border border-danger/25 bg-danger-soft p-4 text-sm text-danger"><p>{error || mapError}</p><Button onClick={retry}>Thử lại</Button></div>}
    {loading && <p role="status" className="mb-3 text-xs text-muted">Đang tải số liệu. Bản đồ vẫn có thể sử dụng.</p>}
    <DashboardFilters variant="user" value={filters} years={years} pollutantOptions={options} dataReady={dataReady} loading={loading} metadata={data?.metadata} provinces={mapData?.provinceSnapshots ?? []} onChange={selectFilters} onReset={() => setFilters(expert ? { source: 'cams' } : {})} onRetry={retry} />
    <div className="expert-history-grid">
      <VietnamProvinceMap metadata={mapData?.metadata} variant="user" provinceSnapshots={mapData?.provinceSnapshots ?? []} snapshotDate={mapData?.metadata?.snapshotDate} metricMetadata={mapData?.metadata?.metrics} selectedProvinceCode={filters.provinceCode} metric="aqi" periodLabel="Chất lượng không khí các tỉnh tại cùng thời điểm" layerVisible={mapLayerVisible} onLayerVisibilityChange={setMapLayerVisible} onProvinceSelect={selectProvince} onClearProvince={clearProvince} />
      <aside className="grid min-w-0 gap-4 max-lg:grid-cols-2 max-[640px]:grid-cols-1">{dataReady && data?.provinceSnapshots.filter(p => p.provinceCode === filters.provinceCode).map(p => <div key={p.provinceCode} className="selected-province-panel"><button className="mb-2 min-h-10 text-xs text-accent underline" onClick={() => setFilters(current => ({ ...current, provinceCode: 'all' }))}>Đóng thông tin tỉnh</button><ProvinceInformation aggregate={expert && ['monthly', 'yearly'].includes(resolution)} openInNewTab={!expert} province={p} metadata={data.metadata} detailHref={expert ? `/expert/province/${p.provinceCode}?${historySearch({ ...filters, provinceCode: p.provinceCode }, data.metadata)}` : `/province/${p.provinceCode}?${new URLSearchParams({source: data.metadata?.source ?? '', timeline_id: data.metadata?.publishedTimelineId ?? '', compatibility_id: data.metadata?.compatibilityId ?? ''})}`} /></div>)}
        {group !== 'pollutants' || data?.metadata?.cadenceHours && view.aqi === null ? <ConcentrationSummary label={view.metric.label} unit={view.metric.unit} value={view.metrics[pollutant]} pollutant={pollutant} records={view.records} scope={view.scopeLabel} period={period} loading={loading} /> : <AQISummaryCard modelEstimated={data?.metadata?.source === 'cams'} calendarTimezone={data?.metadata?.timezone} aqi={view.aqi} scopeLabel={view.scopeLabel} period={period} snapshotDate={null} loading={loading} />}


      </aside>
    </div>
    {dataReady && filters.provinceCode !== 'all' && data?.metadata && <ProvinceCalendarPreview code={filters.provinceCode} metadata={data.metadata} onDaySelect={date => setFilters(current => ({ ...current, resolution: 'daily', startDate: date, endDate: date, year: 'all', month: 'all', timelineId: data.metadata?.publishedTimelineId ?? undefined, compatibilityId: data.metadata?.compatibilityId ?? undefined, source: data.metadata?.source }))} />}
    <div className="mt-4"><TrendChart dataReady={dataReady} loading={loading} title={`${view.metric.label} · ${view.scopeLabel}`} description={trendDescription(resolution)} points={view.chartPoints} resolution={resolution} observationContext={view.observationContext} onExpandPeriod={expandedPeriod ? () => selectFilters(expandedPeriod) : undefined} metricLabel={view.metric.label} unit={view.metric.unit} fileName={`xu-huong-${pollutant}-${filters.provinceCode}`} /></div>
    <div className="mt-4"><section className="min-w-0" aria-label={metricHeading}><h2 className="mb-3 text-sm font-semibold text-heading">{metricHeading}</h2><PollutantMetrics metrics={view.metrics} metadata={data?.metadata?.metrics} pollutants={pollutants} label={metricHeading} selected={pollutant} onSelect={selectPollutant} /></section></div>
    <details className="mt-4 rounded-card border border-border bg-surface p-3" onToggle={event => { const { open } = event.currentTarget; setComparisonOpen(open); if (open) setComparisonVisited(true) }}><summary className="cursor-pointer text-sm font-semibold text-heading">So sánh khu vực / lịch sử</summary>{comparisonVisited && <WorkspaceActivityContext value={active && comparisonOpen}><DashboardComparison data={dataReady ? data : null} provinces={mapData?.provinceSnapshots} filters={filters} years={years} unit={view.metric.unit} loading={loading} load={loadDashboardData} /></WorkspaceActivityContext>}</details>
    <details className="mt-4 rounded-card border border-border bg-surface p-3" onToggle={event => { if (event.currentTarget.open) setObservationsOpen(true) }}><summary className="cursor-pointer px-2 py-1 text-sm font-semibold text-heading">Chi tiết quan sát và xuất CSV</summary>{observationsOpen && <ObservationTable key={`${query}-${filters.provinceCode}`} records={view.records} provinces={data?.provinceSnapshots ?? []} provinceCode={filters.provinceCode} pollutant={pollutant} timezone={data?.metadata?.timezone} metricLabel={view.metric.label} unit={view.metric.unit} dataReady={dataReady} loading={loading} />}</details>
  </main>
}
