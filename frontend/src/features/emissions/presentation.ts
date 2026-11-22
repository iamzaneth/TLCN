import type { EmissionOverview } from './api'

export const EMISSION_POLLUTANTS = { co2: 'CO₂', pm2_5: 'PM2.5', so2: 'SO₂' }
const SECTORS: Record<string, string> = {
  agriculture: 'Nông nghiệp', buildings: 'Công trình và nhà ở',
  'forestry-and-land-use': 'Lâm nghiệp và sử dụng đất', 'fossil-fuel-operations': 'Khai thác, chế biến nhiên liệu',
  manufacturing: 'Sản xuất công nghiệp', 'mineral-extraction': 'Khai thác khoáng sản',
  power: 'Sản xuất điện', transportation: 'Giao thông vận tải', waste: 'Chất thải',
  'fluorinated-gases': 'Khí chứa flo',
}
const SUBSECTORS: Record<string, string> = {
  'crop-residues': 'Phụ phẩm cây trồng', 'cropland-fires': 'Cháy trên đất canh tác',
  'enteric-fermentation-cattle-pasture': 'Tiêu hóa của gia súc chăn thả', 'manure-applied-to-soils': 'Phân chuồng bón đất',
  'manure-left-on-pasture-cattle': 'Phân gia súc trên đồng cỏ', 'rice-cultivation': 'Trồng lúa',
  'synthetic-fertilizer-application': 'Sử dụng phân bón tổng hợp',
  'non-residential-onsite-fuel-usage': 'Nhiên liệu tại công trình ngoài nhà ở', 'residential-onsite-fuel-usage': 'Nhiên liệu sinh hoạt tại nhà ở',
  'forest-land-clearing': 'Phát quang đất rừng', 'forest-land-degradation': 'Suy thoái rừng', 'forest-land-fires': 'Cháy rừng',
  'net-forest-land': 'Biến động ròng đất rừng', 'net-shrubgrass': 'Biến động ròng đồng cỏ và cây bụi',
  'net-soil-organic-carbon': 'Biến động ròng carbon hữu cơ trong đất', 'net-wetland': 'Biến động ròng đất ngập nước',
  removals: 'Hấp thụ carbon', 'shrubgrass-fires': 'Cháy đồng cỏ và cây bụi', 'water-reservoirs': 'Hồ chứa nước', 'wetland-fires': 'Cháy đất ngập nước',
  'coal-mining': 'Khai thác than', 'oil-and-gas-refining': 'Lọc dầu và khí', aluminum: 'Nhôm', cement: 'Xi măng',
  chemicals: 'Hóa chất', 'iron-and-steel': 'Sắt và thép', 'petrochemical-steam-cracking': 'Cracking hơi nước hóa dầu',
  'pulp-and-paper': 'Bột giấy và giấy', 'textiles-leather-apparel': 'Dệt may và da', 'bauxite-mining': 'Khai thác bauxite',
  'copper-mining': 'Khai thác đồng', 'iron-mining': 'Khai thác sắt', 'electricity-generation': 'Phát điện',
  'domestic-aviation': 'Hàng không nội địa', 'domestic-shipping': 'Vận tải thủy nội địa',
  'international-aviation': 'Hàng không quốc tế', 'international-shipping': 'Vận tải biển quốc tế', 'road-transportation': 'Giao thông đường bộ',
  'domestic-wastewater-treatment-and-discharge': 'Xử lý và xả nước thải sinh hoạt',
  'industrial-wastewater-treatment-and-discharge': 'Xử lý và xả nước thải công nghiệp', 'solid-waste-disposal': 'Xử lý chất thải rắn',
  'enteric-fermentation-cattle-operation': 'Tiêu hóa của gia súc nuôi tập trung', 'enteric-fermentation-other': 'Tiêu hóa của vật nuôi khác',
  'manure-management-cattle-operation': 'Quản lý phân gia súc nuôi tập trung', 'manure-management-other': 'Quản lý phân vật nuôi khác',
  'other-agricultural-soil-emissions': 'Phát thải khác từ đất nông nghiệp', 'other-onsite-fuel-usage': 'Sử dụng nhiên liệu tại chỗ khác',
  'fluorinated-gases': 'Khí chứa flo', 'oil-and-gas-production': 'Khai thác dầu và khí', 'oil-and-gas-transport': 'Vận chuyển dầu và khí',
  'other-fossil-fuel-operations': 'Hoạt động nhiên liệu hóa thạch khác', 'other-solid-fuels': 'Nhiên liệu rắn khác',
  'food-beverage-tobacco': 'Thực phẩm, đồ uống và thuốc lá', glass: 'Thủy tinh', lime: 'Vôi',
  'other-chemicals': 'Hóa chất khác', 'other-manufacturing': 'Sản xuất khác', 'other-metals': 'Kim loại khác',
  'wood-and-wood-products': 'Gỗ và sản phẩm từ gỗ', 'other-mining-quarrying': 'Khai thác khoáng sản khác',
  'rock-quarrying': 'Khai thác đá', 'sand-quarrying': 'Khai thác cát', 'heat-plants': 'Nhà máy nhiệt', 'other-energy-use': 'Sử dụng năng lượng khác',
  'non-broadcasting-vessels': 'Tàu không phát tín hiệu nhận dạng', 'other-transport': 'Vận tải khác', railways: 'Đường sắt',
  'biological-treatment-of-solid-waste-and-biogenic': 'Xử lý sinh học chất thải rắn và hữu cơ',
  'incineration-and-open-burning-of-waste': 'Đốt và đốt ngoài trời chất thải',
}
export const emissionSectorLabel = (value: string) => SECTORS[value] ?? 'Ngành khác'
export const emissionSubsectorLabel = (value: string) => SUBSECTORS[value] ?? 'Phân ngành khác'
export const emissionNumber = (value: number | null | undefined) => value == null ? '—' : value.toLocaleString('vi-VN', { maximumFractionDigits: 2 })
export const emissionUnit = (unit: string | null | undefined, pollutant?: keyof typeof EMISSION_POLLUTANTS) => {
  const declared = unit?.trim()
  if (declared) return declared === 't' && pollutant ? `t ${EMISSION_POLLUTANTS[pollutant]}` : declared
  return pollutant ? `t ${EMISSION_POLLUTANTS[pollutant]} (tham chiếu)` : 'Chưa xác minh đơn vị'
}
export const sourceName = (id: string, regional: boolean, subsector?: string | null, province?: string | null) => {
  const category = subsector ? ` ${emissionSubsectorLabel(subsector).toLocaleLowerCase('vi-VN')}` : ''
  const place = province ? ` tại ${province}` : ''
  return `${regional ? 'Vùng tổng hợp' : 'Nguồn'}${category}${place} · #${id.split(':').at(-1)}`
}

// Preserve missing months as gaps, and never turn missing observations into zero.
export function emissionTrend(data: EmissionOverview) {
  const rows = new Map(data.trend.map(row => [row.period.slice(0, data.period_type === 'month' ? 7 : 4), row]))
  const keys = data.period_type === 'month'
    ? Array.from({ length: 12 }, (_, index) => `${data.year}-${String(index + 1).padStart(2, '0')}`)
    : [...rows.keys()].sort()
  return keys.map(key => ({ key, label: data.period_type === 'month' ? key.slice(5) : key,
    value: rows.get(key)?.quantity ?? null, partial: rows.get(key)?.partial ?? false }))
}
