import type { LiveLocation } from './types'

/** Accept explicit UTC/offset instants only, never browser-local timestamps. */
export function sourceInstant(timestamp: string | null | undefined): number | null {
  if (!timestamp || !/(?:Z|[+-]\d{2}:\d{2})$/i.test(timestamp)) return null
  const instant = Date.parse(timestamp)
  return Number.isFinite(instant) ? instant : null
}
export function formatRelativeObservationTime(timestamp: string | null | undefined, now = Date.now(), options: { futureToleranceSeconds?: number } = {}): string {
  const instant = sourceInstant(timestamp)
  if (instant === null) return 'Không có thời gian cập nhật'
  const seconds = (now - instant) / 1000
  if (seconds < -(options.futureToleranceSeconds ?? 300)) return 'Sai lệch đồng hồ · thời gian trong tương lai'
  if (seconds < 0) return 'Thời gian ở phía trước đồng hồ'
  const minutes = Math.floor(seconds / 60)
  if (!minutes) return 'Dưới 1 phút trước'
  if (minutes < 5) return `${minutes} phút trước`
  if (minutes < 60) return `${Math.floor(minutes / 5) * 5} phút trước`
  const hours = Math.floor(minutes / 60), remainder = Math.floor(minutes % 60 / 5) * 5
  if (hours < 24) return `${hours} giờ${remainder ? ` ${remainder} phút` : ''} trước`
  const days = Math.floor(hours / 24), remainingHours = hours % 24
  return `${days} ngày${days < 7 && remainingHours ? ` ${remainingHours} giờ` : ''} trước`
}
export function observationClock(location: LiveLocation) {
  return location.source === 'waqi' && sourceInstant(location.observed_at_utc) !== null
    ? { label: 'Quan trắc', timestamp: location.observed_at_utc }
    : { label: 'Thu thập', timestamp: location.collected_at_utc }
}
export function currentFreshness(location: LiveLocation, now = Date.now()) {
  const instant = sourceInstant(observationClock(location).timestamp)
  if (location.validation_status === 'invalid' || (instant !== null && instant - now > 300_000)) return 'invalid'
  if (instant === null || location.validation_status === 'unavailable') return 'unavailable'
  if ((now - instant) / 1000 > location.freshness.threshold_seconds) return 'stale'
  return location.validation_status === 'partial' || location.source === 'waqi' && !location.observed_at_utc ? 'partially_valid' : 'fresh'
}
