/** Shared numeric display palette, using WAQI's documented color bands:
 * https://aqicn.org/scale/ . Provider indices retain their original schemes.
 * Reusing colors does not assert equivalent provider methodologies, classify
 * API Ninjas health risk, or convert either provider's AQI to VN_AQI.
 */
export const LIVE_AQI_BANDS = [
  { maximum: 50, range: '≤ 50', background: '#009966', foreground: '#111111' },
  { maximum: 100, range: '> 50–100', background: '#ffde33', foreground: '#111111' },
  { maximum: 150, range: '> 100–150', background: '#ff9933', foreground: '#111111' },
  { maximum: 200, range: '> 150–200', background: '#cc0033', foreground: '#ffffff' },
  { maximum: 300, range: '> 200–300', background: '#660099', foreground: '#ffffff' },
  { maximum: Infinity, range: '> 300', background: '#7e0023', foreground: '#ffffff' },
] as const

export const MISSING_AQI_COLOR = { background: '#e2e8e5', foreground: '#40554c' }
export function liveAqiColor(value: number | null | undefined) {
  if (value == null || !Number.isFinite(value) || value < 0) return null
  return LIVE_AQI_BANDS.find(band => value <= band.maximum) ?? null
}
