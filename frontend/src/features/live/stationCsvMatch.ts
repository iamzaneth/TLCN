import { normalizeLocationSearch } from './locationLabels'

export type CsvStation = { station_name: string; source_station_key: string; location_label: string }

// Confirmed WAQI Live IDs and their corresponding historical CSV station labels.
const csvByLiveId: Readonly<Record<string, string>> = {
  '1583': 'hanoi',
  '1584': 'da nang',
  '5506': 'viet tri',
  '8688': 'united nations international school of hanoi',
  '12488': '83 hung vuong',
}

function stationKey(value: string) {
  const basename = value.split(/[\\/]/).at(-1) ?? value
  const stem = basename.replace(/[,\s-]*vietnam-air-quality(?:\.csv)?$/i, '').replace(/\.csv$/i, '')
  const station = stem.includes('_') ? stem.slice(stem.indexOf('_') + 1) : stem
  return normalizeLocationSearch(station.split(/[,(]/)[0]).replace(/[^a-z0-9]+/g, ' ').trim()
}

export function matchCsvStation<T extends CsvStation>(stations: T[], sourceKey: string, liveName: string): T | null {
  const verified = csvByLiveId[sourceKey]
  const wanted = verified ?? stationKey(liveName || sourceKey)
  if (!wanted) return null
  const matches = stations.filter(station => [station.station_name, station.source_station_key, station.location_label]
    .some(label => stationKey(label) === wanted))
  return matches.length === 1 ? matches[0] : null
}
