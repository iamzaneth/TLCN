import type { Catalog, Config } from './types'

export function initialConfig(c: Catalog): Config {
  const endYear = Number(c.end.slice(0, 4)), startYear = Math.max(Number(c.start.slice(0, 4)), endYear - 4)
  const metrics = ['pm25', 't2m'].filter(m => m in c.metrics)
  return { source: 'cams', locations: c.locations.slice(0, 3).map(p => p.code), metrics: metrics.length ? metrics : Object.keys(c.metrics).slice(0, 2), start: `${startYear}-${startYear === Number(c.start.slice(0, 4)) ? c.start.slice(5, 7) : '01'}-01`, end: monthEnd(c.end.slice(0, 7)), min_coverage: .8, min_pairs: 6, rolling_window: 3, comparison_year: endYear, timeline_id: c.timeline }
}
export function monthEnd(month: string) {
  const [y, m] = month.split('-').map(Number)
  return `${month}-${new Date(Date.UTC(y, m, 0)).getUTCDate()}`
}
export function restoreConfig(c: Catalog, search: string): Config {
  try {
    const raw = JSON.parse(new URLSearchParams(search).get('config') ?? 'null') as Config | null
    const selection = (values: unknown, max: number, valid: (v: string) => boolean, min = 1): values is string[] => Array.isArray(values) && values.length >= min && values.length <= max && new Set(values).size === values.length && values.every(v => typeof v === 'string' && valid(v))
    if (raw?.source === 'cams' && selection(raw.locations, 8, x => c.locations.some(p => p.code === x), 0) && selection(raw.metrics, 4, x => x in c.metrics) && /^\d{4}-(0[1-9]|1[0-2])-01$/.test(raw.start) && /^\d{4}-(0[1-9]|1[0-2])-\d{2}$/.test(raw.end) && monthEnd(raw.end.slice(0, 7)) === raw.end && raw.start <= raw.end && Number(raw.end.slice(0, 4)) - Number(raw.start.slice(0, 4)) <= 30 && Number.isFinite(raw.min_coverage) && raw.min_coverage >= 0 && raw.min_coverage <= 1 && Number.isInteger(raw.min_pairs) && raw.min_pairs >= 3 && raw.min_pairs <= 120 && Number.isInteger(raw.rolling_window) && raw.rolling_window >= 2 && raw.rolling_window <= 12 && (raw.comparison_year == null || Number.isInteger(raw.comparison_year) && raw.comparison_year >= 1900 && raw.comparison_year <= 2200)) {
      return { source: 'cams', locations: raw.locations, metrics: raw.metrics, start: raw.start, end: raw.end, min_coverage: raw.min_coverage, min_pairs: raw.min_pairs, rolling_window: raw.rolling_window, comparison_year: raw.comparison_year ?? null, timeline_id: typeof raw.timeline_id === 'string' && raw.timeline_id ? raw.timeline_id : c.timeline }
    }
  } catch { /* Untrusted URL input falls back to the published catalog. */ }
  return initialConfig(c)
}
export function periodPreset(c: Catalog, months: number): Pick<Config, 'start' | 'end'> {
  const end = monthEnd(c.end.slice(0, 7)), date = new Date(end.slice(0, 7) + '-01T00:00:00Z')
  date.setUTCMonth(date.getUTCMonth() - months + 1)
  return { start: [date.toISOString().slice(0, 10), c.start.slice(0, 7) + '-01'].sort().at(-1)!, end }
}
export function configSearch(config: Config) { return '?' + new URLSearchParams({ config: JSON.stringify(config) }) }
export function provinceLink(code: string, config?: Config) {
  const params = new URLSearchParams({ source: 'cams', provinceCode: code })
  if (config) {
    params.set('config', JSON.stringify({ ...config, locations: [code] }))
    params.set('metric', config.metrics[0]); params.set('start', config.start); params.set('end', config.end); params.set('resolution', 'monthly')
    if (config.timeline_id) params.set('timeline_id', config.timeline_id)
  }
  return `/expert/province/${encodeURIComponent(code)}?${params}`
}
