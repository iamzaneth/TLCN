import { useState } from 'react'
import type { DashboardData, DashboardFiltersValue, ProvinceSnapshot } from '../types'
import { comparisonYear, matchesPeriod, mean, shiftPeriodYear } from '../model/dashboardSelectors'
import { temporalQuery } from '../model/temporal'
import { loadDashboardData } from '../api/dashboardApi'
import { useTemporalData } from '../hooks/useTemporalData'
import type { DashboardLoader } from '../api/dashboardTransport'
import { ComparisonPanel, type ComparisonValue } from './ComparisonPanel'
import { Button } from '../../../components/ui/Button'

interface DashboardComparisonProps {
  data: DashboardData | null
  filters: DashboardFiltersValue
  years: number[]
  unit: string
  loading: boolean
  load?: DashboardLoader
  provinces?: ProvinceSnapshot[]
}

export function DashboardComparison({ data, filters, years, unit, loading, load = loadDashboardData, provinces = data?.provinceSnapshots ?? [] }: DashboardComparisonProps) {
  const [selection, setSelection] = useState<Partial<ComparisonValue>>({})
  const value: ComparisonValue = { dimension: 'province', provinceCode: provinces[1]?.provinceCode ?? provinces[0]?.provinceCode ?? '', year: years[1] ?? years[0] ?? 0, ...selection }
  const name = (code: string) => code === 'all' ? 'Toàn quốc' : provinces.find((province) => province.provinceCode === code)?.provinceName ?? code
  const currentYear = comparisonYear(filters) ?? years[0]
  const currentFilters = value.dimension === 'province' ? filters : { ...filters, year: currentYear ?? 'all' as const }
  const otherFilters = value.dimension === 'province' ? { ...filters, provinceCode: value.provinceCode }
    : { ...shiftPeriodYear(currentFilters, value.year - (currentYear ?? value.year)), year: value.year }
  const yearComparison = value.dimension === 'year' && Boolean(data)
  const sameYear = value.year === currentYear
  const previousYear = value.year === Number(data?.metadata?.queryEnd?.slice(0, 4)) - 1 && data?.comparisonTrendRecords !== undefined
  const existingReference = filters.resolution === 'monthly' && data?.dashboardTrendRecords.some((row) => matchesPeriod(row, otherFilters))
  const sourceStart = data?.metadata?.observationStart ?? data?.metadata?.start
  const sourceEnd = data?.metadata?.observationEnd ?? data?.metadata?.end
  const outsideSource = Boolean(sourceStart && otherFilters.endDate < sourceStart.slice(0, 16)
    || sourceEnd && otherFilters.startDate > sourceEnd.slice(0, 16))
  const differentProvince = !yearComparison && Boolean(data && data.metadata?.source === 'cams' && value.provinceCode
    && filters.provinceCode !== 'all' && value.provinceCode !== filters.provinceCode)
  const needsReference = differentProvince || (yearComparison && !sameYear && !previousYear && !existingReference && !outsideSource)
  const referenceQuery = temporalQuery({ ...otherFilters, timelineId: data?.metadata?.publishedTimelineId ?? undefined }, 'detail', filters.pollutant)
  const reference = useTemporalData(load, referenceQuery, value.year, needsReference, false)
  const generationChanged = reference.data && reference.data.metadata?.generation !== data?.metadata?.generation
  const error = reference.error ?? (generationChanged ? 'Bộ dữ liệu đã thay đổi. Hãy tải lại để so sánh cùng nguồn.' : null)
  const referenceRecords = needsReference ? !reference.loading && !error ? reference.data?.dashboardTrendRecords ?? [] : []
    : !yearComparison || sameYear || existingReference ? data?.dashboardTrendRecords ?? []
    : outsideSource ? [] : previousYear ? data?.comparisonTrendRecords ?? [] : []
  const average = (rows: DashboardData['dashboardTrendRecords'], scope: DashboardFiltersValue) => mean(rows.filter((row) => matchesPeriod(row, scope, true, data?.metadata?.temporalAggregation)).map((row) => row[filters.pollutant]))
  return <div>
    {error && <div role="alert" className="mb-3 flex items-center justify-between gap-3 text-xs text-danger"><span>{error}</span><Button onClick={reference.retry}>Thử lại</Button></div>}
    <ComparisonPanel years={years} dataReady={Boolean(data) && !reference.loading && !error} loading={loading || reference.loading} value={value} provinces={provinces} currentLabel={value.dimension === 'province' ? name(filters.provinceCode) : String(currentYear ?? '—')} comparisonLabel={value.dimension === 'province' ? name(value.provinceCode) : String(value.year)} currentValue={average(data?.dashboardTrendRecords ?? [], currentFilters)} comparisonValue={average(referenceRecords, otherFilters)} unit={unit} onChange={setSelection} />
  </div>
}
