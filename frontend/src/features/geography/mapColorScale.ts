import type { ConcentrationScale, Pollutant } from '../dashboard/types'
import { METRIC_META } from '../dashboard/model/dashboardSelectors'
import { AQI_BANDS, aqiBand } from '../../shared/aqiPalette'

export type MapMetric = 'aqi' | Pollutant
export const MAP_METRIC_LABELS: Record<MapMetric, string> = { aqi: 'AQI', ...Object.fromEntries(Object.entries(METRIC_META).map(([key, metric]) => [key, metric.label])) } as Record<MapMetric, string>
export interface MapColorScale { breakpoints: number[]; colors: string[]; labels: string[]; ranges: string[] }
const AQI_SCALE: MapColorScale = {
  breakpoints: AQI_BANDS.slice(0, -1).map(band => band.maximum),
  colors: AQI_BANDS.map(band => band.background),
  labels: AQI_BANDS.map(band => band.label),
  ranges: AQI_BANDS.map(band => band.range),
}
export function aqiLevel(value: number | null | undefined) {
  const band = aqiBand(value)
  return band ? { foreground: band.foreground, color: band.background, textColor: band.textColor, label: band.label } : null
}
const format = (value: number, metric: MapMetric) => value.toLocaleString('vi-VN', { maximumFractionDigits: metric === 'co' ? 3 : 1 })
export function getMapColorScale(metric: MapMetric, scale?: ConcentrationScale | null): MapColorScale | null {
  if (metric === 'aqi') return AQI_SCALE
  if (!scale || scale.method !== 'absolute_concentration') return null
  const cuts = scale.breakpoints
  if (cuts.length !== 3 || cuts.some((cut, index) => !Number.isFinite(cut) || (index > 0 && cut <= cuts[index - 1]))) return null
  return {
    breakpoints: cuts,
    // Sequential blue display domains are separate from AQI health categories.
    colors: ['#dbeafe', '#93c5fd', '#3b82f6', '#1e3a8a'],
    labels: ['Mức 1', 'Mức 2', 'Mức 3', 'Mức 4'],
    ranges: [`≤ ${format(cuts[0], metric)}`, ...cuts.slice(1).map((cut, index) => `> ${format(cuts[index], metric)}–${format(cut, metric)}`), `> ${format(cuts[cuts.length - 1], metric)}`],
  }
}
export function concentrationColor(value: number | null | undefined, scale: MapColorScale | null): string | null {
  if (value == null || !Number.isFinite(value) || !scale) return null
  const index = scale.breakpoints.findIndex((cut) => value <= cut)
  return scale.colors[index < 0 ? scale.breakpoints.length : index]
}
