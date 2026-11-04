export type Source = 'waqi' | 'api_ninjas'
export type FreshnessStatus = 'fresh' | 'stale' | 'unavailable' | 'invalid' | 'partially_valid'
export interface Measurement { pollutant: string; aqi: number | null; concentration_native: number | null; native_unit: string | null; concentration_standard: number | null; standard_unit: string | null }
export interface LiveLocation {
  measurements?: Measurement[]; weather?: Record<string, number | null>
  id: string; source: Source; source_key: string; display_name: string
  latitude: number | null; longitude: number | null
  province_code: string | null; province_name: string | null
  declared_province_code: string | null; declared_province_name: string | null
  spatial_candidates: string[]; spatial_representation: 'station' | 'city_proxy'
  spatial_validation_status: string; mapped: boolean; boundary_version: string
  overall_aqi: number | null; aqi_scheme: string; applicability_profile: string
  dominant_pollutant: string | null; observed_at_utc: string | null; scheduled_at_utc: string | null
  collected_at_utc: string | null; latest_collected_at_utc: string | null; latest_snapshot_id: string | null
  snapshot_id: string | null; attempt_number: number | null; collection_status: string | null
  validation_status: string; freshness: { status: FreshnessStatus; basis: string; age_seconds: number | null; threshold_seconds: number }
  version: string
  verification_status?: 'verified' | 'unavailable' | 'invalid' | 'not_applicable'
  verification_issue?: string | null
  serving_previous_verified?: boolean
}
export interface LiveDetail extends LiveLocation {
  measurements: { pollutant: string; aqi: number | null; concentration_native: number | null; native_unit: string | null; concentration_standard: number | null; standard_unit: string | null }[]
  weather: Record<string, number | null>; attribution: { name: string; url: string | null }[]
  source_url: string | null; measurement_semantics: string; unit_contract_url: string | null; historical_available: boolean
}
export interface ProviderState { source: Source; status: 'available' | 'partial' | 'unavailable'; issues: string[]; latest_run_status: string | null }
export interface LocationResponse { cache?: Record<string, CacheInfo>; summary?: LiveSummary; providers?: ProviderState[]; generated_at_utc: string; locations: LiveLocation[]; total: number; limit: number; offset: number }
export interface CacheInfo { revalidation_pending?: boolean; state: string; generation: string | null; locations: number; cache_age_seconds: number | null; refresh_seconds: number; error_code: string | null; persisted: boolean }
export interface LiveSummary {
  cache?: Record<string, CacheInfo>
  generated_at_utc: string
  providers: { source: Source; configured: number | null; serving_status?: 'available' | 'partial' | 'unavailable'; verification_issues?: string[]; scheduler_status?: 'healthy' | 'failed' | 'unknown'; scheduler_checked_at_utc?: string | null; available: number; fresh: number; stale: number; unavailable: number; partially_valid: number; invalid: number; geographic_issues: number; latest_successful_collection_utc: string | null; latest_run_status: string | null; expected_records: number | null; successful_records: number | null; failed_records: number | null }[]
  diagnostics: LiveLocation[]
}
export type Connection = 'connecting' | 'connected' | 'reconnecting' | 'polling' | 'paused'
export interface LiveState { cache?: Record<string, CacheInfo>; summary?: LiveSummary; locations: LiveLocation[]; generated: string | null; loading: boolean; error: string | null; connection: Connection; providers?: ProviderState[]; lastEvent?: string | null }
export interface LiveEvent { source: Source; location_id: string; version: string }
