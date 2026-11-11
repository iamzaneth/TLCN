export type Grain = 'hourly' | 'daily' | 'monthly' | 'yearly'
export type AqiRow = {
  unit: string; location_id: string; province_id: string | null; name: string; latitude: number | null; longitude: number | null; mapping_status: string
  value: number | null; value_kind: string; source_system: string; series_id: string; dataset_id: string
  location_grain: 'province' | 'station'; method_version: string; quality_status: string
  coverage_kind?: string; coverage_ratio: number | null; period_start: string; period_end?: string; publication_id: string
}
export type AqiResponse = { publication_id: string; granularity: Grain; rows: AqiRow[]; next_cursor: string | null }
export function sourceOptions(grain: 'province' | 'station') {
  return grain === 'province' ? [{ value: 'cams', label: 'CAMS EAC4 · mô hình' }, { value: 'api_ninjas', label: 'API Ninjas · đại diện thành phố' }]
    : [{ value: 'waqi', label: 'WAQI · chọn series để phân biệt Historical/Live' }]
}
export function valueLabel(row: AqiRow) {
  if (row.unit !== 'AQI') return `Giá trị ${row.unit}; giữ phương pháp tổng hợp của nguồn`
  if ((row.value_kind === 'native_daily_provider_component' || row.value_kind === 'native_hourly_provider_component')) return 'IAQI thành phần theo nguồn; không phải nồng độ'
  if (row.value_kind === 'analytical_mean_daily_aqi') return 'Trung bình phân tích từ AQI ngày'
  if (row.value_kind === 'provider_daily_hourly_mean') return 'Trung bình AQI provider theo giờ'
  if (row.value_kind === 'model_daily_aqi') return 'AQI ngày từ mô hình CAMS'
  if (row.value_kind === 'native_daily_aqi') return 'AQI ngày gốc WAQI Historical'
  return 'AQI theo giờ của nguồn'
}
export function coverageLabel(value: number | null) { return value === null ? 'Không có coverage' : `${(value * 100).toFixed(1)}%` }
export function compatibleRows(rows: AqiRow[], series: string) { return rows.filter(r => r.series_id === series) }

export function dailyCalendar(rows: AqiRow[], start: string, end: string): AqiRow[] {
  if (!rows.length) return []
  const first = Date.parse(`${start}T00:00:00Z`), until = Date.parse(`${end}T00:00:00Z`)
  if (!Number.isFinite(first) || !Number.isFinite(until) || until <= first || until - first > 366 * 86400000) return rows
  const byDate = new Map(rows.map(row => [row.period_start.slice(0, 10), row]))
  const result: AqiRow[] = []
  for (let at = first; at < until; at += 86400000) {
    const day = new Date(at).toISOString().slice(0, 10)
    result.push(byDate.get(day) ?? { ...rows[0], period_start: day, period_end: new Date(at + 86400000).toISOString().slice(0, 10), value: null, coverage_ratio: null, quality_status: 'unpublished_or_missing_day' })
  }
  return result
}

export function coverageDescription(kind?: string) {
  return ({ spatial_area: 'Độ phủ diện tích của grid mô hình', valid_hour_slots: 'Số slot giờ hợp lệ / 24 giờ', eligible_daily_values: 'Số ngày hợp lệ / số ngày lịch', source_samples: 'Số mẫu nguồn hợp lệ / số mẫu kỳ vọng', native_availability: 'Nguồn ngày gốc không có độ phủ giờ', not_applicable: 'Không áp dụng cho giá trị giờ' } as Record<string, string>)[kind ?? ''] ?? 'Độ phủ chưa xác định'
}
