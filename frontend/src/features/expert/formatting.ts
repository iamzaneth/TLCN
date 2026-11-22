import { METRIC_META } from '../../services/metricMetadata'
import type { Pollutant } from '../dashboard/types'
export const num = (v: number | null | undefined) => v == null || !Number.isFinite(v) ? '—' : v.toLocaleString('vi-VN', { maximumFractionDigits: 3 })
export const metricName = (m: string) => m === 'aqi' ? 'AQI trung bình' : METRIC_META[m as Pollutant]?.label ?? m

// Display rounding only: API and exported values retain their original precision.
export const statisticalNumber = (v: number | null | undefined) => v == null || !Number.isFinite(v) ? '—' : v.toLocaleString('vi-VN', { minimumFractionDigits: 3, maximumFractionDigits: 3 })
export const percentage = (v: number | null | undefined) => v == null || !Number.isFinite(v) ? '—' : `${(v * 100).toLocaleString('vi-VN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`
