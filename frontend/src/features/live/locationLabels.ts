import type { LiveLocation } from './types'

/** Presentation only: provider query strings and geographic assignments stay intact. */
export function normalizeLocationSearch(value: string): string {
  return value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[đĐ]/g, 'd')
    .toLocaleLowerCase('vi-VN').replace(/[-_]+/g, ' ').replace(/\s+/g, ' ').trim()
}
const CITY_LABELS: Readonly<Record<string, string>> = {
  'rach gia': 'Rạch Giá', 'buon ma thuot': 'Buôn Ma Thuột', 'dien bien phu': 'Điện Biên Phủ',
  'bien hoa': 'Biên Hòa', 'my tho': 'Mỹ Tho', 'quy nhon': 'Quy Nhơn',
  hanoi: 'Hà Nội', 'ha noi': 'Hà Nội', 'da lat': 'Đà Lạt', 'viet tri': 'Việt Trì',
  'ha long': 'Hạ Long', 'dong ha': 'Đông Hà', 'ho chi minh city': 'TP. Hồ Chí Minh',
}
export function locationLabel(location: LiveLocation): string {
  return location.source === 'api_ninjas'
    ? (location.mapped ? location.province_name : null) || location.declared_province_name || proxyCityLabel(location)
    : location.display_name
}
/** Details lead with the current province; the original station address is
 * rendered separately and must never be split, shortened or rewritten.
 */
export function locationHeading(location: LiveLocation): string {
  return location.source === 'waqi'
    ? location.province_name || location.declared_province_name || 'Chưa xác định tỉnh/thành'
    : locationLabel(location)
}
export function proxyCityLabel(location: LiveLocation): string {
  if (location.source !== 'api_ninjas') return location.display_name
  const key = normalizeLocationSearch(location.display_name)
  const province = location.province_name || location.declared_province_name
  if (province && key === normalizeLocationSearch(province)) return province
  return CITY_LABELS[key] ?? location.display_name
}
