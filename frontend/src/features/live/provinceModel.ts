import type { LiveLocation } from './types'
import { markerPosition } from './model'
import { currentFreshness, sourceInstant } from './relativeTime'
import { liveAqiColor, MISSING_AQI_COLOR } from './aqiColors'

export const PROXY_NO_DATA = MISSING_AQI_COLOR.background
/** Shared display bands only; keep provider values and methodology unchanged. */
export function proxyAqiColor(value: number | null | undefined): string {
  return liveAqiColor(value)?.background ?? PROXY_NO_DATA
}
export function eligibleLocation(location: LiveLocation) {
  return Boolean(markerPosition(location) && ['valid','partial'].includes(location.validation_status)
    && location.verification_status === 'verified'
    && ['valid','assigned'].includes(location.spatial_validation_status)
    && location.overall_aqi !== null && Number.isFinite(location.overall_aqi) && location.overall_aqi >= 0
    && sourceInstant(location.collected_at_utc) !== null && currentFreshness(location) !== 'invalid')
}
/** One configured operational row per canonical province. On duplicate catalogs,
 * prefer the newest eligible collection, then stable source_key; never average.
 */
export function provinceProxies(locations: LiveLocation[], canonicalCodes: ReadonlySet<string>): Map<string, LiveLocation> {
  const result = new Map<string, LiveLocation>()
  const proxies = locations.filter(l => l.source === 'api_ninjas' && l.spatial_representation === 'city_proxy' && eligibleLocation(l) && l.province_code && canonicalCodes.has(l.province_code))
    .sort((a,b) => (sourceInstant(b.collected_at_utc)! - sourceInstant(a.collected_at_utc)!) || a.source_key.localeCompare(b.source_key))
  for (const proxy of proxies) if (!result.has(proxy.province_code!)) result.set(proxy.province_code!, proxy)
  return result
}
export function liveCoverage(locations: LiveLocation[], canonicalCodes: ReadonlySet<string>) {
  const waqi = locations.filter(l => l.source === 'waqi' && markerPosition(l)), proxies = provinceProxies(locations, canonicalCodes)
  const waqiCodes = new Set(waqi.map(l => l.province_code).filter((c): c is string => !!c && canonicalCodes.has(c)))
  return { waqiMapped: waqi.length, proxyMapped: locations.filter(l => l.source === 'api_ninjas' && markerPosition(l)).length,
    waqiProvinces: waqiCodes.size, proxyProvinces: proxies.size, combined: new Set([...waqiCodes, ...proxies.keys()]).size,
    missing: canonicalCodes.size - proxies.size,
    eligible: new Set(locations.filter(eligibleLocation).map(l => l.province_code).filter(c => c && canonicalCodes.has(c))).size }
}
