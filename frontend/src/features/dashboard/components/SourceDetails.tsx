import type { DashboardMetadata, Pollutant } from '../types'
import { formatDateTime } from '../../../utils/dates'
import { aggregationLabel, sourceLabel, unitLabel } from '../../../utils/labels'
import { METRIC_META } from '../model/dashboardSelectors'

export function SourceDetails({metadata,metric}: {metadata?:DashboardMetadata|null;metric:Pollutant}) {
  const info=metadata?.metrics[metric]
  return <details className="relative shrink-0 text-xs">
    <summary className="cursor-pointer list-none rounded-full border border-accent-border bg-accent-soft px-3 py-1.5 text-accent" aria-label="Thông tin nguồn và phương pháp">{sourceLabel(metadata?.source)} ⓘ</summary>
    <div className="absolute right-0 top-full z-[1100] mt-2 max-h-[80vh] overflow-auto w-[min(24rem,calc(100vw-2rem))] max-sm:fixed max-sm:inset-x-4 max-sm:top-20 max-sm:w-auto rounded-xl border border-border bg-surface p-4 text-xs leading-relaxed text-secondary shadow-card">
      <h2 className="mb-3 font-semibold text-heading">Nguồn & phương pháp</h2>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-2"><dt>Nguồn</dt><dd>{sourceLabel(metadata?.source)}</dd><dt>Thời gian</dt><dd>{formatDateTime(metadata?.start)} → {formatDateTime(metadata?.end)} UTC+7</dd><dt>Tổng hợp</dt><dd>{aggregationLabel(metadata?.temporalAggregation)}</dd><dt>Chỉ số</dt><dd>{METRIC_META[metric].label}</dd><dt>Đơn vị</dt><dd>{metric === 'aqi' ? 'Chỉ số AQI' : unitLabel(info?.unit ?? METRIC_META[metric].unit)}</dd></dl>
      {metadata?.temporalOrigin === 'interpolated' && <p className="mt-3">Các mốc giờ trung gian được nội suy từ dữ liệu nguồn, không phải các lần đo độc lập.</p>}
      {metadata?.source === 'cams' && <p className="mt-3">Dữ liệu ước tính từ mô hình CAMS EAC4, không phải số đo trực tiếp từ trạm quan trắc. AQI được tính từ nồng độ các chất ô nhiễm theo phương pháp dành cho dữ liệu mô hình.</p>}
    </div>
  </details>
}
