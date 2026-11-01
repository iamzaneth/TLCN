import { queryErrorMessage } from '../model/presentation'

export interface CalendarDay {
  date: string; aqi: number | null; category?: string | null; quality_status?: string | null
  missing_reason?: string | null; source?: string | null; series_id?: string | null
  aqi_origin?: string | null; method_version?: string | null; release_id?: string | null
}
export interface AQICalendar {
  start: string; end: string; months: number; published_timeline_id: string; valid_days: number; rows: CalendarDay[]
}
export interface EnvironmentalMetric {
  metric: string; unit: string; physical_quantity: string; value: number | null
  dataset_id: string; quality_status: string; vertical_support: string; temporal_support: string
}
export async function goldRead(path: string, signal?: AbortSignal): Promise<unknown> {
  const response = await fetch(`/api/gold/${path}`, { signal })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(response.status === 422 ? queryErrorMessage(body?.detail) : 'Chưa tải được dữ liệu. Vui lòng thử lại sau.')
  }
  return response.json()
}
const calendars = new Map<string, AQICalendar>()
export async function loadAQICalendar(code: string, params: URLSearchParams, signal: AbortSignal): Promise<AQICalendar> {
  params.sort()
  const key = `provinces/${encodeURIComponent(code)}/aqi-calendar?${params}`
  const pinned = params.has('timeline_id')
  const cached = pinned ? calendars.get(key) : undefined
  if (cached) return cached
  const raw = await goldRead(key, signal) as Partial<AQICalendar>
  if (!Array.isArray(raw.rows) || typeof raw.start !== 'string' || typeof raw.end !== 'string'
    || typeof raw.published_timeline_id !== 'string' || raw.rows.some(r => typeof r.date !== 'string'
      || (r.aqi !== null && (typeof r.aqi !== 'number' || !Number.isFinite(r.aqi))))) throw new Error('Dữ liệu lịch AQI chưa hợp lệ. Vui lòng thử lại sau.')
  const result = raw as AQICalendar
  if (calendars.size >= 16) calendars.delete(calendars.keys().next().value!)
  if (pinned) calendars.set(key, result)
  return result
}
