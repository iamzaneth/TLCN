import { locationLabel, normalizeLocationSearch, proxyCityLabel } from './locationLabels'
import { sourceInstant } from './relativeTime'
import type { FreshnessStatus, LiveEvent, LiveLocation } from './types'

export const freshnessLabels: Record<FreshnessStatus, string> = { fresh: 'Mới cập nhật', stale: 'Đã cũ', unavailable: 'Chưa có dữ liệu', invalid: 'Không hợp lệ', partially_valid: 'Hợp lệ một phần' }
export const sourceLabels = { waqi: 'WAQI · Trạm quan trắc', api_ninjas: 'API Ninjas · Điểm đại diện tỉnh' }
export const localTime = (value: string | null) => sourceInstant(value) !== null ? new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date(value!)) : 'Không có'
export const displayValue = (value: number | null | undefined) => value == null ? '—' : new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 }).format(value)

export function filteredLocations(locations: LiveLocation[], source: string, province: string, freshness: string, search = '') {
  const needle = normalizeLocationSearch(search)
  return locations.filter(l => (!source || l.source === source) && (!province || l.mapped && l.province_code === province)
    && (!freshness || l.freshness.status === freshness) && (!needle || normalizeLocationSearch(`${locationLabel(l)} ${proxyCityLabel(l)} ${l.display_name} ${l.source_key} ${l.province_name ?? ''}`).includes(needle)))
}
export function markerPosition(location: LiveLocation): [number, number] | null {
  return location.mapped && location.latitude != null && location.longitude != null
    && Number.isFinite(location.latitude) && Number.isFinite(location.longitude)
    && Math.abs(location.latitude) <= 90 && Math.abs(location.longitude) <= 180 ? [location.latitude, location.longitude] : null
}
export function acceptEvent(value: unknown, versions: Map<string, bigint>): value is LiveEvent {
  if (!value || typeof value !== 'object') return false
  const row = value as Partial<LiveEvent>
  if (!['waqi', 'api_ninjas'].includes(row.source ?? '') || typeof row.location_id !== 'string' || !/^[a-f0-9-]{36}$/i.test(row.location_id)
      || typeof row.version !== 'string' || !/^\d{1,30}$/.test(row.version)) return false
  const id = `${row.source}:${row.location_id}`
  const version = BigInt(row.version)
  if (version <= (versions.get(id) ?? -1n)) return false
  if (versions.size > 2000) versions.clear()
  versions.set(id, version)
  return true
}

export function dashboardMode(search: string): 'live' | 'historical' {
  const query = new URLSearchParams(search)
  if (query.get('mode') === 'historical') return 'historical'
  if (query.get('mode') === 'live') return 'live'
  // Existing historical bookmarks retain their original meaning.
  return ['source', 'timeline_id', 'compatibility_id', 'resolution', 'start', 'end', 'method_version', 'series_id', 'release_id'].some(k => query.has(k)) ? 'historical' : 'live'
}
export function modeURL(href: string, mode: 'live' | 'historical') {
  const url = new URL(href)
  url.searchParams.set('mode', mode)
  return `${url.pathname}${url.search}${url.hash}`
}

/** Freshness keeps aging even if the last network request failed. */
export function ageLocations(locations: LiveLocation[], now = Date.now()): LiveLocation[] {
  return locations.map(location => {
    const basis = location.source === 'waqi' && location.observed_at_utc ? 'observation' : location.collected_at_utc ? 'collection' : 'unavailable'
    const clock = basis === 'observation' ? location.observed_at_utc : location.collected_at_utc
    const age = clock ? Math.floor((now - (sourceInstant(clock) ?? NaN)) / 1000) : null
    const status: FreshnessStatus = location.validation_status === 'invalid' || (age != null && age < -300) ? 'invalid'
      : location.validation_status === 'unavailable' || age == null || !Number.isFinite(age) ? 'unavailable' : age > location.freshness.threshold_seconds ? 'stale'
      : location.validation_status === 'partial' || (location.source === 'waqi' && !location.observed_at_utc) ? 'partially_valid' : 'fresh'
    return { ...location, freshness: { ...location.freshness, basis, status, age_seconds: age == null ? null : Math.max(0, age) } }
  })
}


export function hasGeographicIssue(location: LiveLocation): boolean {
  return location.verification_status === 'verified' && !location.mapped
}
export function spatialStatusLabel(location: LiveLocation): string {
  if (location.verification_status === 'not_applicable') return 'Chưa có bản ghi AQI đủ điều kiện'
  if (location.verification_status === 'invalid' || location.verification_status === 'unavailable') return 'Chưa xác minh được dữ liệu'
  return ({ valid: 'Vị trí hợp lệ', assigned: 'Đã xác định tỉnh từ tọa độ',
    mismatch: 'Tọa độ không khớp tỉnh khai báo', out_of_coverage: 'Ngoài ranh giới tỉnh trên bản đồ',
    invalid_coordinates: 'Tọa độ thiếu hoặc không hợp lệ', ambiguous: 'Vị trí thuộc nhiều tỉnh',
    not_evaluated: 'Chưa đủ dữ liệu để kiểm tra vị trí', unverified: 'Chưa xác minh được dữ liệu',
  } as Record<string,string>)[location.spatial_validation_status] ?? 'Chưa xác định được vị trí'
}
