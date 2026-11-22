import { provinceLink } from './config'
import { percentage, statisticalNumber } from './formatting'
import type { ExpertColumn } from './ExpertDataTable'
import type { Config, Series, Stats } from './types'

// Header, field accessor, precision and explanation stay together: never zip a
// separate array of labels with a positional array of values.
export const statisticFields: { key: keyof Stats; label: string; tooltip: string }[] = [
  { key: 'mean', label: 'Mean', tooltip: 'Trung bình các giá trị tháng hợp lệ; mỗi tháng có trọng số bằng nhau.' },
  { key: 'median', label: 'Median', tooltip: 'Trung vị của các giá trị tháng hợp lệ.' },
  { key: 'std', label: 'Std mẫu', tooltip: 'Độ lệch chuẩn mẫu (n − 1); không xác định nếu chưa đủ hai mẫu.' },
  { key: 'p25', label: 'P25', tooltip: 'Phân vị 25%; nội suy tuyến tính type 7.' },
  { key: 'p75', label: 'P75', tooltip: 'Phân vị 75%; nội suy tuyến tính type 7.' },
  { key: 'p90', label: 'P90', tooltip: 'Phân vị 90%; nội suy tuyến tính type 7.' },
  { key: 'p95', label: 'P95', tooltip: 'Phân vị 95%; nội suy tuyến tính type 7.' },
  { key: 'minimum', label: 'Min', tooltip: 'Giá trị tháng hợp lệ nhỏ nhất.' },
  { key: 'maximum', label: 'Max', tooltip: 'Giá trị tháng hợp lệ lớn nhất.' },
]
export function statisticsColumns(query: Config): ExpertColumn<Series>[] {
  return [
    { key: 'name', label: 'Tỉnh', width: 190, rowHeader: true, value: s => <a href={provinceLink(s.location, query)}>{s.name}</a> },
    { key: 'count', label: 'n / kỳ vọng', width: 125, align: 'right', tooltip: 'Số tháng có giá trị / số tháng lịch trong khoảng đã áp dụng; không phải số mẫu giờ.', value: s => `${s.statistics.n} / ${s.statistics.expected}` },
    { key: 'coverage', label: 'Độ phủ', width: 115, align: 'right', tooltip: 'Tỷ lệ tháng có giá trị / tháng kỳ vọng; không đo độ đầy đủ mẫu giờ/ngày.', value: s => percentage(s.statistics.coverage) },
    ...statisticFields.map(({ key, label, tooltip }): ExpertColumn<Series> => ({ key, label, tooltip, width: 120, align: 'right', value: s => statisticalNumber(s.statistics[key]) })),
    { key: 'eligible', label: 'Điều kiện', width: 185, value: s => s.eligible ? 'Đủ điều kiện' : 'Chưa đủ độ phủ/mẫu' },
  ]
}
export function spatialColumns(query: Config): ExpertColumn<Series>[] {
  return [
    { key: 'name', label: 'Tỉnh', width: 190, rowHeader: true, value: s => <a href={provinceLink(s.location, query)}>{s.name}</a> },
    { key: 'before', label: 'Mean năm trước', width: 145, align: 'right', value: s => statisticalNumber(s.comparison?.a.mean) },
    { key: 'after', label: 'Mean năm chọn', width: 145, align: 'right', value: s => statisticalNumber(s.comparison?.b.mean) },
    { key: 'coverageA', label: 'Độ phủ A', width: 115, align: 'right', value: s => percentage(s.comparison?.a.coverage) },
    { key: 'coverageB', label: 'Độ phủ B', width: 115, align: 'right', value: s => percentage(s.comparison?.b.coverage) },
    { key: 'delta', label: 'Delta', width: 120, align: 'right', tooltip: 'Mean năm chọn − Mean năm trước; chỉ hiển thị khi đủ điều kiện hai kỳ.', value: s => statisticalNumber(s.comparison?.delta) },
    { key: 'percent', label: 'Delta %', width: 125, align: 'right', value: s => s.comparison?.percent == null ? 'Không xác định' : percentage(s.comparison.percent / 100) },
    { key: 'eligible', label: 'Điều kiện', width: 185, value: s => s.comparison?.eligible ? 'Đủ điều kiện' : 'Chưa đủ dữ liệu' },
  ]
}

export type AnnualRow = Series['annual'][number] & { series: Series }
export type MonthlyRow = Series['points'][number] & { series: Series }
export function annualColumns(): ExpertColumn<AnnualRow>[] {
  const annualFields = statisticFields.filter(f => ['mean', 'median', 'std', 'minimum', 'maximum'].includes(f.key))
  return [
    { key: 'name', label: 'Tỉnh', width: 190, rowHeader: true, value: a => a.series.name },
    { key: 'year', label: 'Năm', width: 85, align: 'right', value: a => a.year },
    { key: 'count', label: 'n / kỳ vọng', width: 125, align: 'right', tooltip: 'Tháng có giá trị / tháng được yêu cầu trong năm; năm chưa đầy đủ chỉ đại diện phần kỳ được chọn.', value: a => `${a.n} / ${a.expected}` },
    { key: 'coverage', label: 'Độ phủ', width: 110, align: 'right', value: a => percentage(a.coverage) },
    ...annualFields.map(({ key, label, tooltip }): ExpertColumn<AnnualRow> => ({ key, label: key === 'mean' ? 'Mean năm' : `${label} tháng`, tooltip: key === 'mean' ? 'Mean theo phương pháp của API; AQI năm có trọng số theo số ngày hợp lệ. Xem ghi chú phương pháp.' : tooltip, width: 125, align: 'right', value: a => statisticalNumber(a[key]) })),
    { key: 'eligible', label: 'Điều kiện', width: 185, value: a => a.eligible ? 'Đủ điều kiện' : 'Chưa đủ độ phủ/mẫu' },
  ]
}
export function monthlyColumns(metric: string, unit: string, window: number): ExpertColumn<MonthlyRow>[] {
  return [
    { key: 'name', label: 'Tỉnh', width: 190, rowHeader: true, value: r => r.series.name },
    { key: 'month', label: 'Tháng', width: 105, value: r => r.date },
    { key: 'value', label: `${metric} (${unit})`, width: 170, align: 'right', value: r => statisticalNumber(r.value) },
    { key: 'rolling', label: `Trượt ${window} tháng`, width: 150, align: 'right', tooltip: 'Chỉ tính khi cửa sổ tháng liên tiếp đầy đủ. —: chưa có cửa sổ hợp lệ.', value: r => statisticalNumber(r.rolling) },
    { key: 'status', label: 'Trạng thái', width: 180, value: r => r.value === null ? 'Thiếu' : 'Có giá trị tháng' },
  ]
}
