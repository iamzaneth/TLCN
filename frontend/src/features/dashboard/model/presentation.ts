/** Translate display labels while preserving source identifiers used by filters. */
import { sectorLabel as localSectorLabel } from '../../../utils/labels'
export { sourceLabel, aggregationLabel } from '../../../utils/labels'
const SECTORS: Record<string, string> = {
  manufacturing: 'Sản xuất công nghiệp', industry: 'Công nghiệp', industrial: 'Công nghiệp',
  power: 'Sản xuất điện', electricity: 'Sản xuất điện', energy: 'Năng lượng',
  transport: 'Giao thông', transportation: 'Giao thông', 'road transport': 'Giao thông đường bộ',
  residential: 'Dân sinh', buildings: 'Công trình xây dựng', commercial: 'Thương mại',
  agriculture: 'Nông nghiệp', forestry: 'Lâm nghiệp', 'land use': 'Sử dụng đất',
  waste: 'Chất thải', construction: 'Xây dựng', aviation: 'Hàng không', shipping: 'Hàng hải',
  other: 'Khác', others: 'Khác', all: 'Tất cả các ngành',
}

export function sectorLabel(value: string) {
  const key = value.trim().toLowerCase().replace(/[_-]/g, ' ').replace(/\s+/g, ' ')
  const local = localSectorLabel(value)
  return local !== value ? local : SECTORS[key] ?? value
}

export function queryErrorMessage(detail: unknown) {
  if (typeof detail === 'string') {
    if (detail.includes('start must be before')) return 'Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.'
    if (detail.includes('3h queries support') || detail.includes('hourly queries support')) return 'Chế độ giờ hỗ trợ tối đa 31 ngày. Hãy rút ngắn khoảng thời gian hoặc chọn chế độ ngày.'
    if (detail.includes('daily queries support')) return 'Chế độ ngày hỗ trợ tối đa 366 ngày. Hãy rút ngắn khoảng thời gian hoặc chọn chế độ tháng.'
  }
  return 'Khoảng thời gian không hợp lệ. Vui lòng kiểm tra ngày, giờ và chế độ xem dữ liệu.'
}
