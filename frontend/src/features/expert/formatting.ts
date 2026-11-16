import { METRIC_META } from '../../services/metricMetadata'
import type { Pollutant } from '../dashboard/types'
export const num = (v: number | null | undefined) => v == null || !Number.isFinite(v) ? '—' : v.toLocaleString('vi-VN', { maximumFractionDigits: 3 })
export const metricName = (m: string) => m === 'aqi' ? 'AQI trung bình' : METRIC_META[m as Pollutant]?.label ?? m
