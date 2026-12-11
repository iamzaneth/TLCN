import { useMemo, useState } from 'react'
import type { DashboardData, DashboardFiltersValue } from '../types'
import type { DashboardLoader } from '../api/dashboardTransport'
import { temporalQuery } from '../model/temporal'
import { useTemporalData } from './useTemporalData'

export function useScopedDashboard<T extends DashboardData>(load: DashboardLoader<T>, selection: Partial<DashboardFiltersValue>, compare = false) {
  const canProject = !selection.source || selection.source === 'cams'
  const selected = canProject && Boolean(selection.provinceCode && selection.provinceCode !== 'all')
  const query = temporalQuery(canProject ? selection : { ...selection, provinceCode: 'all' })
  const national = temporalQuery({ ...selection, provinceCode: 'all', timelineId: undefined, compatibilityId: undefined })
  const [previous, setPrevious] = useState<{
    key: string; query: string; canFilter: boolean; data: Pick<DashboardData, 'provinceSnapshots' | 'metadata'>
  }>()
  const compatiblePrevious = previous?.key === national
    && (!selection.timelineId || previous.data.metadata?.publishedTimelineId === selection.timelineId)
    && (!selection.compatibilityId || [selection.source ?? 'cams', selection.seriesId].includes(selection.compatibilityId))
  // An already loaded, small calendar window has the exact rows for a
  // presentation-only location switch. Direct and larger scopes go to SQL.
  const local = selected && compatiblePrevious && previous.canFilter
  const details = useTemporalData(load, local ? previous.query : query, undefined, true, compare)
  const map = useTemporalData(load, temporalQuery(selection, 'snapshot'), undefined, selected && !local, false)
  const data = useMemo(() => {
    if (!local || !details.data) return details.data
    if (selection.timelineId && details.data.metadata?.publishedTimelineId !== selection.timelineId) return null
    return {
      ...details.data,
      dashboardTrendRecords: details.data.dashboardTrendRecords.filter(row => row.provinceCode === selection.provinceCode),
      comparisonTrendRecords: details.data.comparisonTrendRecords?.filter(row => row.provinceCode === selection.provinceCode),
    }
  }, [local, details.data, selection.provinceCode, selection.timelineId])
  if ((!selected || local) && details.data
    && (previous?.key !== national || previous.data.provinceSnapshots !== details.data.provinceSnapshots)) {
    setPrevious({ key: national, query: local ? previous.query : query,
      canFilter: Boolean(selection.startDate && selection.endDate && details.data.dashboardTrendRecords.length <= 1_200),
      data: { provinceSnapshots: details.data.provinceSnapshots, metadata: details.data.metadata } })
  }
  const mapData = selected && !local ? map.data ?? (!map.error && compatiblePrevious ? previous.data : null) : details.data
  const generation = details.data?.metadata?.publishedTimelineId
  const aligned = !generation || mapData?.metadata?.publishedTimelineId === generation
  const mapError = selected ? map.error ?? (map.data && !aligned ? 'Phiên công bố đã thay đổi. Hãy tải lại bản đồ và số liệu.' : null) : null
  return { ...details, data, query, mapData: aligned ? mapData : null, mapError,
    retry: () => { details.retry(); if (selected && !local) map.retry() } }
}
