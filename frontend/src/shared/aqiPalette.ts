/** Decision 1459/QĐ-TCMT, Table 1. Use these colors for display; preserve source methods and continuous cutoffs. */
export const AQI_BANDS = [
  { key: 'good', maximum: 50, range: '≤ 50', label: 'Tốt', background: '#00e400', foreground: '#111111', textColor: '#08734e' },
  { key: 'moderate', maximum: 100, range: '> 50–100', label: 'Trung bình', background: '#ffff00', foreground: '#111111', textColor: '#756000' },
  { key: 'poor', maximum: 150, range: '> 100–150', label: 'Kém', background: '#ff7e00', foreground: '#111111', textColor: '#995000' },
  { key: 'unhealthy', maximum: 200, range: '> 150–200', label: 'Xấu', background: '#ff0000', foreground: '#111111', textColor: '#b62026' },
  { key: 'very_unhealthy', maximum: 300, range: '> 200–300', label: 'Rất xấu', background: '#8f3f97', foreground: '#ffffff', textColor: '#660099' },
  { key: 'hazardous', maximum: Infinity, range: '> 300', label: 'Nguy hại', background: '#7e0023', foreground: '#ffffff', textColor: '#7e0023' },
] as const

export const MISSING_AQI_COLOR = { background: '#e2e8e5', foreground: '#40554c' }

export function aqiBand(value: number | null | undefined) {
  if (value == null || !Number.isFinite(value) || value < 0) return null
  return AQI_BANDS.find(band => value <= band.maximum) ?? null
}
