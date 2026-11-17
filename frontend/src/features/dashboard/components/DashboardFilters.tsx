import { useWorkspaceActive } from '../../../services/workspaceActivity'
import { metricCategory } from '../model/dashboardSelectors'
import { RESOLUTION_OPTIONS } from '../model/resolution'
import { useEffect, useId, useRef, useState } from 'react'
import type { DashboardFiltersValue, DashboardMetadata, Pollutant, ProvinceSnapshot } from '../types'
import { DashboardIcon } from '../../../components/ui/DashboardIcon'
import { Button, SegmentedControl } from '../../../components/ui/Button'
import { SearchSelect } from '../../../components/ui/SearchSelect'
import { PeriodPicker } from './PeriodPicker'
import { shiftPeriod, shortPeriod } from '../model/filterPeriods'
import { vietnamInput, utcInput, formatDateTime } from '../../../utils/dates'
import { presetPeriod } from '../model/filterPeriods'
import { sectorLabel } from '../model/presentation'

interface DashboardFiltersProps {
  variant?: 'user' | 'admin'
  years: number[]
  pollutantOptions: Array<{ value: Pollutant; label: string }>
  dataReady?: boolean
  loading?: boolean
  metadata?: DashboardMetadata | null
  value: DashboardFiltersValue
  provinces: ProvinceSnapshot[]
  sectors?: string[]
  onChange: (value: DashboardFiltersValue) => void
  onReset: () => void
  onRetry?: () => void
}

export function DashboardFilters({ variant = 'admin', years, pollutantOptions, dataReady = true, loading = false, metadata, value, provinces, sectors = [], onChange, onReset, onRetry }: DashboardFiltersProps) {
  const active = useWorkspaceActive()
  const sentinel = useRef<HTMLDivElement>(null)
  const panel = useRef<HTMLElement>(null)
  const controlsId = useId()
  const [stuck, setStuck] = useState(false)
  const [expanded, setExpanded] = useState(false)
  useEffect(() => {
    if (!active) return
    const observer = new IntersectionObserver(([entry]) => {
      const next = !entry.isIntersecting && entry.boundingClientRect.top < 12
      setStuck(next)
      if (!next) setExpanded(false)
    }, { rootMargin: '-12px 0px 0px 0px', threshold: 0 })
    if (sentinel.current) observer.observe(sentinel.current)
    return () => observer.disconnect()
  }, [active])
  useEffect(() => {
    if (!active) return
    const resize = new ResizeObserver(([entry]) => {
      document.documentElement.style.setProperty('--filter-scroll-offset', `${entry.target.getBoundingClientRect().height + 28}px`)
    })
    if (panel.current) resize.observe(panel.current)
    return () => { resize.disconnect(); document.documentElement.style.removeProperty('--filter-scroll-offset') }
  }, [active])
  const province = value.provinceCode === 'all' ? 'Toàn quốc' : provinces.find((province) => province.provinceCode === value.provinceCode)?.provinceName ?? 'Khu vực đang chọn'
  const metric = pollutantOptions.find((option) => option.value === value.pollutant)?.label ?? 'Chỉ số đang chọn'
  const previous = shiftPeriod(value, -1, metadata)
  const next = shiftPeriod(value, 1, metadata)
  return <><div ref={sentinel} className="filter-sentinel" aria-hidden="true" />
  <section ref={panel} className="dashboard-filters mb-4 rounded-xl border border-border bg-surface shadow-card" data-filter-container data-stuck={stuck} data-expanded={expanded} aria-label="Bộ lọc bảng thông tin">
    <button type="button" className="filter-collapsed-toggle" data-filter-toggle aria-expanded={expanded} aria-controls={controlsId} onClick={() => setExpanded((value) => !value)}>
      <span className="min-w-0"><span className="block truncate text-xs font-semibold text-heading">{province} · {metric}</span><span className="mt-1 block truncate text-[.68rem] text-muted">{shortPeriod(value)}</span></span>
      <span className="flex shrink-0 items-center gap-1.5 text-xs font-medium text-accent"><DashboardIcon name="filter" size="small" />{expanded ? 'Thu gọn' : 'Bộ lọc'}</span>
    </button>
    <div id={controlsId} className="filter-toolbar-shell">
    <div className="filter-toolbar">
      <div className="filter-resolution hidden min-w-0 items-center gap-2 sm:flex">
        <DashboardIcon name="filter" size="small" className="max-sm:hidden text-accent" />
        <SegmentedControl aria-label="Xem dữ liệu theo" className="min-w-0! shrink!">
          {RESOLUTION_OPTIONS.map((option) =>
            <Button variant="segment" key={option.value} aria-pressed={value.resolution === option.value} onClick={() => onChange({ ...value, resolution: option.value, year: 'all', month: 'all', startDate: '', endDate: '' })}>{option.label}</Button>)}
        </SegmentedControl>
      </div>
      <div className="filter-province min-w-0"><SearchSelect label="Khu vực" value={value.provinceCode} disabled={!dataReady && !provinces.length}
        options={[{ value: 'all', label: 'Toàn quốc' }, ...provinces.map((province) => ({ value: province.provinceCode, label: province.provinceName }))]} onChange={(provinceCode) => onChange({ ...value, provinceCode })} /></div>
      <div className="filter-pollutant flex min-w-0 items-center gap-1">
        <select aria-label="Nhóm dữ liệu" title="Ô nhiễm bề mặt, tổng cột / AOD và khí tượng" className="h-10 max-w-32 shrink-0 rounded-lg border border-border bg-surface px-1 text-xs text-secondary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent" value={metricCategory(value.pollutant)} onChange={event => {
          const option = pollutantOptions.find(option => metricCategory(option.value) === event.target.value)
          if (option) onChange({ ...value, pollutant: option.value })
        }}>{([{value:'pollutants',label:'Ô nhiễm'},{value:'columns',label:'Tổng cột / AOD'},{value:'weather',label:'Khí tượng'}] as const).map(group=>{
          const available=pollutantOptions.some(option=>metricCategory(option.value)===group.value)
          const unavailable = loading ? 'đang tải' : metadata?.environmentalStatus === 'unavailable' ? 'lỗi tải dữ liệu'
            : metadata?.environmentalStatus === 'not_published' ? 'chưa công bố' : metadata?.environmentalStatus === 'empty' ? 'chưa có mẫu hợp lệ' : 'chưa xác định'
          return <option key={group.value} value={group.value} disabled={!available}>{group.label}{available ? '' : ` (${unavailable})`}</option>
        })}</select>
        <div className="min-w-0 flex-1"><SearchSelect label="Chỉ số" value={value.pollutant} disabled={!pollutantOptions.length} options={pollutantOptions.filter(option => metricCategory(option.value) === metricCategory(value.pollutant))} onChange={(pollutant) => onChange({ ...value, pollutant: pollutant as Pollutant })} /></div></div>
      <div className="filter-period flex min-w-0 items-center gap-1">
        <Button variant="icon" className="filter-period-arrow max-sm:hidden" aria-label="Khoảng thời gian trước" title="Xem khoảng thời gian trước" disabled={!previous || loading} onClick={() => previous && onChange(previous)}><DashboardIcon name="chevronLeft" /></Button>
        <div className="min-w-0 flex-1"><PeriodPicker value={value} years={years} metadata={metadata} onChange={onChange} /></div>
        <Button variant="icon" className="filter-period-arrow max-sm:hidden" aria-label="Khoảng thời gian sau" title="Xem khoảng thời gian sau" disabled={!next || loading} onClick={() => next && onChange(next)}><DashboardIcon name="chevronRight" /></Button>
      </div>
      <div className="filter-actions flex items-center justify-end gap-2">
        <span role="status" aria-live="polite" className="filter-status" aria-label={loading ? 'Đang cập nhật dữ liệu' : 'Bộ lọc đã áp dụng'}><span className={`filter-status-dot ${loading ? 'filter-status-loading' : ''}`} /></span>
        <Button aria-label="Đặt lại bộ lọc" title="Đặt lại bộ lọc" className="min-h-10! min-w-10!" onClick={onReset}><DashboardIcon name="reset" size="small" /></Button>
      </div>
    </div>
    {metadata?.environmentalNote && <div role={metadata.environmentalStatus === 'unavailable' ? 'alert' : 'status'} className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-3 py-2 text-xs text-secondary">
      <span>{metadata.environmentalNote}</span>
      {metadata.environmentalStatus === 'unavailable' && onRetry && <Button disabled={loading} onClick={onRetry}>Tải lại dữ liệu</Button>}
    </div>}
    {value.resolution === 'hourly' && <div className="hourly-workbench flex flex-wrap items-center gap-2 border-t border-border bg-accent-soft/40 px-3 py-2.5">
      <label className="flex min-w-0 items-center gap-2 text-xs font-medium text-heading">Mốc giờ <input aria-label="Mốc giờ Việt Nam" type="datetime-local" step="3600" className="min-w-0 rounded-lg border border-border bg-surface px-2 py-1.5 text-xs" value={vietnamInput(value.endDate)} min={vietnamInput(metadata?.observationStart ?? '')} max={vietnamInput(metadata?.observationEnd ?? '')} onChange={(event) => {
        if (!event.target.value) return
        const date = utcInput(event.target.value)
        onChange({ ...value, year: 'all', month: 'all', startDate: date, endDate: date })
      }} /></label>
      <Button aria-label="Giờ trước" disabled={loading || !value.endDate || Boolean(metadata?.observationStart && Date.parse(`${value.endDate}Z`) <= Date.parse(metadata.observationStart))} onClick={() => {
        const date = new Date(Date.parse(`${value.endDate}Z`) - 3600000).toISOString().slice(0, 16)
        onChange({ ...value, startDate: date, endDate: date })
      }}>← 1 giờ</Button>
      <Button aria-label="Giờ sau" disabled={loading || !value.endDate || Boolean(metadata?.observationEnd && Date.parse(`${value.endDate}Z`) >= Date.parse(metadata.observationEnd))} onClick={() => {
        const date = new Date(Date.parse(`${value.endDate}Z`) + 3600000).toISOString().slice(0, 16)
        onChange({ ...value, startDate: date, endDate: date })
      }}>1 giờ →</Button>
      {(['24h', '48h', '7d'] as const).map((preset) => <Button key={preset} onClick={() => onChange(presetPeriod(value, preset, metadata))}>{preset === '7d' ? '7 ngày' : preset === '24h' ? '24 giờ' : '48 giờ'}</Button>)}
      <span className="ml-auto text-[.7rem] text-muted">{value.startDate === value.endDate ? 'Một mốc giờ' : 'Trung bình trong kỳ'} · {formatDateTime(value.endDate)} UTC+7</span>
    </div>}
    {variant === 'admin' && sectors.length > 0 && <div className="flex flex-wrap items-center gap-2 border-t border-border px-3 py-2"><span className="text-xs text-muted">Ngành phát thải</span><div className="min-w-0 max-w-full sm:w-64"><SearchSelect label="Ngành" value={value.sector} options={[{ value: 'all', label: 'Tất cả các ngành' }, ...sectors.map((sector) => ({ value: sector, label: sectorLabel(sector) }))]} onChange={(sector) => onChange({ ...value, sector })} /></div></div>}
    </div>
  </section></>
}
