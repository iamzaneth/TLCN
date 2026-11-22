import { useId } from 'react'
import { useChartWidth } from '../analytics/chartLayout'
import { ExportActions } from '../../components/ui/ExportActions'
import type { EmissionOverview } from './api'
import { emissionNumber, emissionTrend, emissionUnit } from './presentation'

export function EmissionTrend({ data }: { data: EmissionOverview }) {
  const id = `emission-trend-${useId().replaceAll(':', '')}`
  const { containerRef, width } = useChartWidth(680)
  const points = emissionTrend(data)
  const values = points.flatMap(point => point.value == null ? [] : [point.value])
  const low = Math.min(0, ...values), high = Math.max(1, ...values)
  const left = 64, right = 12, top = 20, bottom = 225
  const plotWidth = Math.max(1, width - left - right)
  const step = plotWidth / Math.max(points.length, 1)
  const y = (value: number) => top + (high - value) / (high - low) * (bottom - top)
  const unit = emissionUnit(data.unit, data.pollutant)
  return <section className="min-w-0 rounded-card border border-border bg-surface p-4 shadow-card" aria-label="Xu hướng phát thải">
    <div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="font-semibold text-heading">Xu hướng theo {data.period_type === 'month' ? 'tháng' : 'năm'}</h2><p className="mt-1 text-xs text-muted">Tổng quốc gia · {unit}</p></div><ExportActions chartId={id} fileName={`phat-thai-${data.pollutant}-${data.period_type}-${data.year}`} csvRows={points.map(point => ({ 'Kỳ': point.key, 'Giá trị': point.value, 'Đơn vị': unit, 'Trạng thái': point.value == null ? 'Chưa có dữ liệu' : point.partial ? 'Chưa đủ kỳ' : 'Đã báo cáo' }))} /></div>
    <div ref={containerRef} className="mt-4 min-w-0">
      <svg id={id} viewBox={`0 0 ${width} 264`} className="block h-auto w-full" role="img" aria-label={`Phát thải theo ${data.period_type === 'month' ? 'tháng' : 'năm'}, ${unit}`} fontFamily="Arial, sans-serif">
        <rect width={width} height="264" fill="var(--color-surface)" />
        {[0, .25, .5, .75, 1].map(ratio => {
          const value = low + (high - low) * ratio
          return <g key={ratio}><line x1={left} x2={width - right} y1={y(value)} y2={y(value)} stroke="var(--color-border)" strokeDasharray="3 4" /><text x={left - 8} y={y(value) + 4} textAnchor="end" fontSize="11" fill="var(--color-muted)">{value.toLocaleString('vi-VN', { notation: 'compact', maximumFractionDigits: 1 })}</text></g>
        })}
        <line x1={left} x2={width - right} y1={y(0)} y2={y(0)} stroke="var(--color-border-strong)" />
        {points.map((point, index) => {
          const x = left + step * index + step * .18
          const label = `${point.key}: ${emissionNumber(point.value)} · ${point.value == null ? 'Chưa có dữ liệu' : unit}${point.partial ? ' · Chưa đủ kỳ' : ''}`
          return <g key={point.key} tabIndex={0} role="img" aria-label={label} className="focus-visible:outline-2 focus-visible:outline-accent"><title>{label}</title>
            {point.value == null ? <text x={x + step * .32} y={bottom - 6} textAnchor="middle" fontSize="12" fill="var(--color-muted)">—</text> : <rect x={x} y={Math.min(y(0), y(point.value))} width={Math.max(1, step * .64)} height={Math.max(point.value === 0 ? 1 : 0, Math.abs(y(point.value) - y(0)))} rx="3" fill="var(--color-accent)" fillOpacity={point.partial ? .5 : .9} />}
            <text x={x + step * .32} y={bottom + 22} textAnchor="middle" fontSize="11" fill="var(--color-muted)">{point.label}</text>
          </g>
        })}
      </svg>
    </div>
    <p className="mt-1 text-xs text-muted">Dấu — là kỳ chưa có dữ liệu. Cột nhạt là số liệu chưa đủ kỳ.</p>
  </section>
}
