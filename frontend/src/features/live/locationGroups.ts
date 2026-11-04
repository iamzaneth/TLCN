import type { LiveLocation } from './types'

export interface ExplorerProvince { code: string; name: string }
export interface LocationGroup {
  code: string | null
  name: string
  proxies: LiveLocation[]
  stations: LiveLocation[]
}

/** Presentation grouping only. Unmapped rows use their declared province and
 * retain their validation warning; this never changes geographic assignment.
 * Canonical names come from the existing mainland province catalog.
 */
export function groupLocationsByProvince(locations: LiveLocation[], provinces: ExplorerProvince[]): LocationGroup[] {
  const names = new Map(provinces.map(province => [province.code, province.name]))
  const groups = new Map<string | null, LocationGroup>()
  for (const location of locations) {
    const assigned = Boolean(location.province_code && ['valid', 'assigned'].includes(location.spatial_validation_status))
    const code = (assigned ? location.province_code : location.declared_province_code) || null
    const name = code ? names.get(code) || (assigned ? location.province_name : location.declared_province_name) || `Tỉnh/thành ${code}` : 'Chưa xác định tỉnh/thành'
    let group = groups.get(code)
    if (!group) {
      group = { code, name, proxies: [], stations: [] }
      groups.set(code, group)
    }
    group[location.source === 'api_ninjas' ? 'proxies' : 'stations'].push(location)
  }
  return [...groups.values()].sort((a, b) => {
    if (a.code === null || b.code === null) return Number(a.code === null) - Number(b.code === null)
    return a.name.localeCompare(b.name, 'vi') || a.code.localeCompare(b.code)
  })
}
