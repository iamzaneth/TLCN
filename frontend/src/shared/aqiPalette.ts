/** Display colors shared with public Live. Source AQI methods are unchanged. */
export const AQI_BANDS = [
  { maximum: 50, range: '≤ 50', label: 'Tốt', background: '#009966', foreground: '#111111', textColor: '#08734e' },
  { maximum: 100, range: '> 50–100', label: 'Trung bình', background: '#ffde33', foreground: '#111111', textColor: '#756000' },
  { maximum: 150, range: '> 100–150', label: 'Kém', background: '#ff9933', foreground: '#111111', textColor: '#995000' },
  { maximum: 200, range: '> 150–200', label: 'Xấu', background: '#cc0033', foreground: '#ffffff', textColor: '#cc0033' },
  { maximum: 300, range: '> 200–300', label: 'Rất xấu', background: '#660099', foreground: '#ffffff', textColor: '#660099' },
  { maximum: Infinity, range: '> 300', label: 'Nguy hại', background: '#7e0023', foreground: '#ffffff', textColor: '#7e0023' },
] as const

export const MISSING_AQI_COLOR = { background: '#e2e8e5', foreground: '#40554c' }

export function aqiBand(value: number | null | undefined) {
  if (value == null || !Number.isFinite(value) || value < 0) return null
  return AQI_BANDS.find(band => value <= band.maximum) ?? null
}
