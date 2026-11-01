import { aqiLevel } from '../../geography/mapColorScale'
import { METRIC_META } from '../model/dashboardSelectors'
import type { DashboardMetadata, ProvinceSnapshot } from '../types'
const metrics = ['pm25', 'pm10', 'co', 'no2', 'so2', 'o3'] as const
export function ProvinceInformation({ province, metadata, detailHref }: { province: ProvinceSnapshot; metadata?: DashboardMetadata | null; detailHref?: string }) {
  const level = aqiLevel(province.aqi)
  return <section className="province-information rounded-card border border-border bg-surface p-4" aria-label={`Thông tin ${province.provinceName}`}>
    <h2 className="font-semibold text-heading">{province.provinceName}</h2>
    <p className="my-2 flex items-center gap-2"><strong className="rounded-lg px-3 py-2 text-2xl" style={{ backgroundColor: level?.color ?? 'var(--color-map-province-fill)', color: level?.foreground ?? '#111' }}>{province.aqi ?? '—'}</strong><span className="text-sm">AQI · {level?.label ?? 'Chưa đủ điều kiện tính'}</span></p>
    {province.aqi == null && <p className="mb-2 text-xs text-muted">{province.aqiMissingReason ?? 'AQI chưa đủ điều kiện; nồng độ được hiển thị độc lập.'}</p>}
    <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">{metrics.map(metric => <div key={metric}><dt className="text-muted">{METRIC_META[metric].label}</dt><dd className="font-semibold">{province[metric]?.toLocaleString('vi-VN', { maximumFractionDigits: 3 }) ?? '—'} <span className="font-normal">{metadata?.metrics[metric]?.unit ?? ''}</span></dd></div>)}</dl>
    <p className="mt-3 text-xs text-muted">{metadata?.snapshotDate ?? province.observationTime ?? 'Chưa có thời điểm'} · {province.source ?? metadata?.source ?? '—'}</p>
    <p className="mt-1 text-xs text-muted">QC: {province.qualityStatus ?? '—'} · Coverage: {province.coverage == null ? '—' : `${(province.coverage * 100).toFixed(1)}%`}</p>
    {province.dominantPollutants?.length ? <p className="mt-1 text-xs">Chi phối: {province.dominantPollutants.join(', ')}</p> : null}
    {province.aqiOrigin && <p className="mt-1 text-xs text-muted">{province.aqiOrigin} · {province.aqiMethodVersion}</p>}
    {detailHref && <a className="mt-3 inline-flex min-h-10 items-center font-semibold text-accent underline" href={detailHref} target="_blank" rel="noopener noreferrer">Xem chi tiết ↗</a>}
  </section>
}
