import type { Config } from './types'
import type { DashboardFiltersValue, DashboardMetadata, Pollutant } from '../dashboard/types'

const metrics = new Set(['aqi', 'pm25', 'pm10', 'pm1', 'no2', 'so2', 'co', 'o3', 'aod550', 'o3Column', 'no2Column', 'so2Column', 'coColumn', 't2m', 'd2m', 'sp', 'mslp', 'u10', 'v10'])
const resolutions = new Set(['hourly', '3h', 'daily', 'monthly', 'yearly'])
const code = (value: string | null) => value && /^[a-zA-Z0-9_-]+$/.test(value) ? value : undefined

export function historySelection(search: string): Partial<DashboardFiltersValue> {
  const p = new URLSearchParams(search)
  const selection: Partial<DashboardFiltersValue> = { source: 'cams' }
  if (resolutions.has(p.get('resolution') ?? '')) selection.resolution = p.get('resolution') as DashboardFiltersValue['resolution']
  selection.provinceCode = code(p.get('provinceCode')) ?? 'all'
  if (metrics.has(p.get('metric') ?? '')) selection.pollutant = p.get('metric') as Pollutant
  for (const [param, key] of [['timeline_id', 'timelineId'], ['compatibility_id', 'compatibilityId'], ['series_id', 'seriesId'], ['method_version', 'methodVersion']] as const) {
    const value = p.get(param); if (value) selection[key] = value
  }
  for (const [param, key] of [['start', 'startDate'], ['end', 'endDate']] as const) {
    const value = p.get(param)
    if (value && /^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?$/.test(value) && Number.isFinite(Date.parse(value))) selection[key] = value
  }
  return selection
}

export function historySearch(filters: DashboardFiltersValue, metadata?: DashboardMetadata | null, previous = '') {
  const p = new URLSearchParams(previous)
  // Keep only explicit, non-secret cross-workspace context.
  const next = new URLSearchParams()
  for (const key of ['config', 'history_view', 'live_source', 'live_province', 'live_freshness', 'provider_scope', 'provider_metric', 'provider_start', 'provider_end']) { const v = p.get(key); if (v) next.set(key, v) }
  next.set('source', 'cams'); next.set('resolution', filters.resolution)
  next.set('provinceCode', filters.provinceCode); next.set('metric', filters.pollutant)
  for (const [key, value] of Object.entries({ start: filters.startDate, end: filters.endDate, timeline_id: filters.timelineId ?? metadata?.publishedTimelineId, compatibility_id: filters.compatibilityId ?? metadata?.compatibilityId, series_id: filters.seriesId, method_version: filters.methodVersion })) if (value) next.set(key, value)
  return next.toString()
}

function month(value: string, resolution: string) {
  if (resolution === 'hourly' || resolution === '3h') {
    // Historical hour inputs are UTC even when the display is Vietnam-local.
    const instant = new Date(/[Zz]|[+-]\d{2}:\d{2}$/.test(value) ? value : value + 'Z')
    if (!Number.isFinite(instant.getTime())) return ''
    return new Date(instant.getTime() + 7 * 3600000).toISOString().slice(0, 7)
  }
  return value.slice(0, 7)
}

export function analysisFromHistory(filters: DashboardFiltersValue, metadata?: DashboardMetadata | null) {
  if (filters.seriesId || filters.methodVersion) return null
  if (metadata?.source !== 'cams' || (filters.pollutant !== 'aqi' && !metadata.metrics[filters.pollutant]?.unit) || !metadata.publishedTimelineId) return null
  const start = month(filters.startDate, filters.resolution), end = month(filters.endDate, filters.resolution)
  if (!/^\d{4}-\d{2}$/.test(start) || !/^\d{4}-\d{2}$/.test(end) || start > end) return null
  const [y, m] = end.split('-').map(Number)
  const locations = filters.provinceCode === 'all' ? [] : [filters.provinceCode]
  const config: Partial<Config> = { source: 'cams', locations, metrics: [filters.pollutant], start: start + '-01', end: `${end}-${new Date(Date.UTC(y, m, 0)).getUTCDate()}`, min_coverage: .8, min_pairs: 6, rolling_window: 3, comparison_year: y, timeline_id: metadata.publishedTimelineId }
  return '/expert/timeseries?' + new URLSearchParams({ config: JSON.stringify(config), from_history: '1', origin_resolution: filters.resolution, origin_start: filters.startDate, origin_end: filters.endDate })
}

export function expertNavigation(slug: string, search: string) {
  const p = new URLSearchParams(search)
  let config: Partial<Config> | null = null
  try { const parsed = JSON.parse(p.get('config') ?? 'null'); if (parsed?.source === 'cams') config = parsed } catch {/* Invalid shared input is ignored. */ }
  const next = new URLSearchParams()
  for (const key of ['config', 'history_view', 'provider_scope', 'provider_metric', 'provider_start', 'provider_end', 'live_source', 'live_province', 'live_freshness', 'from_history', 'origin_resolution', 'origin_start', 'origin_end']) { const v = p.get(key); if (v) next.set(key, v) }
  if (slug === 'live') {
    const province = code(p.get('provinceCode')) ?? (config?.locations?.length === 1 ? config.locations[0] : undefined)
    if (province && province !== 'all') next.set('live_province', province)
  } else if (slug === 'history') {
    for (const key of ['source', 'resolution', 'provinceCode', 'metric', 'start', 'end', 'timeline_id', 'compatibility_id', 'series_id', 'method_version']) { const v = p.get(key); if (v) next.set(key, v) }
    if (!next.has('resolution') && config) {
      next.set('source', 'cams'); next.set('resolution', 'monthly')
      if (config.start) next.set('start', config.start)
      if (config.end) next.set('end', config.end)
      if (config.metrics?.[0]) next.set('metric', config.metrics[0])
      if (config.timeline_id) next.set('timeline_id', config.timeline_id)
      next.set('provinceCode', config.locations?.length === 1 ? config.locations[0] : 'all')
    }
    if (!next.has('provinceCode') && !config && code(p.get('live_province'))) next.set('provinceCode', p.get('live_province')!)
    next.set('source', 'cams')
  }
  return `/expert${slug ? '/' + slug : ''}${next.size ? '?' + next : ''}`
}
