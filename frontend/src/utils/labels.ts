const SECTOR_LABELS: Record<string, string> = {
  Manufacturing: 'Sản xuất công nghiệp', Power: 'Sản xuất điện',
  Transport: 'Giao thông vận tải', Residential: 'Sinh hoạt dân cư',
}
export const sectorLabel = (value: string) => SECTOR_LABELS[value] ?? value
export const sourceLabel = (value?: string | null) => ({
  'CAMS EAC4 hourly': 'CAMS EAC4 · 1 giờ', cams: 'CAMS EAC4 · mô hình',
  hourly_fixture: 'Dữ liệu kiểm thử', 'CAMS EAC4 sample': 'Dữ liệu mẫu CAMS EAC4',
  waqi: 'WAQI', api_ninjas: 'API Ninjas', 'api-ninjas': 'API Ninjas', climate_trace: 'Climate TRACE',
} as Record<string, string>)[value ?? ''] ?? 'Chưa xác định nguồn'
export const aggregationLabel = (value?: string | null) => ({
  hourly_native_samples: 'Mẫu dữ liệu theo giờ', daily_available_sample_mean: 'Trung bình mẫu thực trong ngày (giờ Việt Nam)', monthly_sample_weighted_mean: 'Trung bình mẫu thực trong tháng (giờ Việt Nam)', yearly_monthly_mean: 'Trung bình năm từ các tháng hợp lệ', monthly_mean: 'Trung bình tháng', daily_mean: 'Trung bình ngày', hourly: 'Dữ liệu mỗi giờ', hourly_mean: 'Trung bình giờ', '3_hourly': 'Dữ liệu mỗi 3 giờ',
} as Record<string, string>)[value ?? ''] ?? 'Chưa có thông tin tổng hợp'

// Unknown metadata must never fall back to raw backend codes in the interface.
export const qualityLabel = (value?: string | null) => ({
  ok: 'Hợp lệ', valid: 'Hợp lệ', validated: 'Đã kiểm tra', eligible: 'Đủ điều kiện',
  invalid: 'Không hợp lệ', bad: 'Không hợp lệ', unavailable: 'Chưa có dữ liệu',
  missing: 'Thiếu dữ liệu', not_calculable: 'Chưa đủ điều kiện tính',
  insufficient_spatial_coverage: 'Chưa đủ dữ liệu theo khu vực',
} as Record<string, string>)[value ?? ''] ?? 'Chưa xác định'

export const aqiOriginLabel = (origin?: string | null, source?: string | null) => {
  if (origin === 'model_estimated' || source === 'cams') return 'AQI ước tính từ mô hình CAMS'
  if (origin === 'provider' || origin === 'provider_reported') return 'AQI do nguồn dữ liệu cung cấp'
  if (origin === 'computed' || origin === 'calculated') return 'AQI tính từ nồng độ các chất ô nhiễm'
  return 'Chưa có thông tin phương pháp tính AQI'
}

export const missingReasonLabel = (value?: string | null) => ({
  requires_eligible_pm: 'Dữ liệu bụi chưa đủ điều kiện tính AQI.',
  missing_endpoint: 'Thiếu dữ liệu để ước tính nồng độ trung bình.',
  interval_not_yet_available: 'Chưa đủ dữ liệu cho khoảng thời gian này.',
  insufficient_data: 'Chưa đủ dữ liệu hợp lệ để tính AQI.',
  insufficient_coverage: 'Độ phủ dữ liệu chưa đủ để tính AQI.',
  spatial_coverage_below_policy: 'Chưa đủ dữ liệu đại diện cho khu vực.',
  provider_value_missing: 'Nguồn chưa cung cấp chỉ số AQI.',
  source_blank: 'Nguồn chưa cung cấp giá trị.',
  monthly_aqi_not_defined: 'AQI không được tổng hợp theo tháng.',
} as Record<string, string>)[value ?? ''] ?? 'Chưa đủ dữ liệu hợp lệ để tính AQI.'

export const verticalSupportLabel = (value?: string | null) => ({
  model_surface: 'Bề mặt mô hình', surface: 'Bề mặt', surface_field: 'Bề mặt',
  model_level_60: 'Tầng khí quyển của mô hình', atmospheric_column: 'Toàn cột khí quyển',
  height_2m: 'Độ cao 2 m', height_10m: 'Độ cao 10 m',
} as Record<string, string>)[value ?? ''] ?? 'Chưa có thông tin độ cao'

export const unitLabel = (value?: string | null) => ({
  'ug/m3': 'µg/m³', 'µg/m³': 'µg/m³', 'μg/m³': 'µg/m³',
  'mg/m3': 'mg/m³', 'mg/m³': 'mg/m³', 'mg/m2': 'mg/m²', 'mg/m²': 'mg/m²',
  'kg/m2': 'kg/m²', 'kg/m²': 'kg/m²', 'kg/kg': 'kg/kg',
  degC: '°C', '°C': '°C', K: 'K', hPa: 'hPa', Pa: 'Pa', 'm/s': 'm/s',
  '1': 'Không đơn vị', '%': '%',
} as Record<string, string>)[value ?? ''] ?? 'Chưa xác định đơn vị'

export const metricLabel = (value: string) => ({
  aqi: 'AQI', pm1: 'PM1', pm25: 'PM2.5', pm10: 'PM10', co: 'CO', no2: 'NO₂', so2: 'SO₂', o3: 'O₃',
  cocolumn: 'CO tổng cột', no2column: 'NO₂ tổng cột', so2column: 'SO₂ tổng cột', o3column: 'O₃ tổng cột',
  t2m: 'Nhiệt độ 2 m', d2m: 'Điểm sương 2 m', tmodel: 'Nhiệt độ tầng khí quyển',
  qmodel: 'Độ ẩm riêng tầng khí quyển', sp: 'Áp suất bề mặt', mslp: 'Áp suất mực biển',
  u10: 'Gió 10 m hướng đông', v10: 'Gió 10 m hướng bắc', aod550: 'Độ dày quang học khí dung 550 nm',
} as Record<string, string>)[value.toLowerCase().replace(/[_.]/g, '')] ?? 'Chỉ số khác'
