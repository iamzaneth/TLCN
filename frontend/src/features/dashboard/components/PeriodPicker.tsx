import { RESOLUTION_OPTIONS } from '../model/resolution'
import { useCallback, useId, useRef, useState } from 'react'
import type { DashboardFiltersValue, DashboardMetadata } from '../types'
import { FilterPopover } from '../../../components/ui/FilterPopover'
import { Button, SegmentedControl } from '../../../components/ui/Button'
import { DateInput } from '../../../components/ui/FormControls'
import { DashboardIcon } from '../../../components/ui/DashboardIcon'
import { alignHourlyPeriod, presetPeriod, selectPeriodDate, shiftPeriod, shortPeriod, sourceBounds, validatePeriod, type PeriodPreset } from '../model/filterPeriods'
import { formatDate, formatDateTime, vietnamInput, utcInput } from '../../../utils/dates'

interface Props {
  value: DashboardFiltersValue
  years: number[]
  metadata?: DashboardMetadata | null
  onChange: (value: DashboardFiltersValue) => void
}
const HOURS = Array.from({ length: 8 }, (_, i) => `${String(i * 3).padStart(2, '0')}:00`)
function PeriodEditor({ value, metadata, onApply, onClose }: Props & { onApply: (next: DashboardFiltersValue) => void; onClose: () => void }) {
  const [draft, setDraft] = useState(() => alignHourlyPeriod(value))
  const [single, setSingle] = useState(Boolean(value.startDate && value.startDate === value.endDate && (value.resolution === '3h' || value.resolution === 'hourly')))
  const [pickingEnd, setPickingEnd] = useState(false)
  const [editingTime, setEditingTime] = useState<'startDate' | 'endDate' | null>(null)
  const [quickOpen, setQuickOpen] = useState(false)
  const dateId = useId()
  const timeButtons = useRef<Partial<Record<'startDate' | 'endDate', HTMLButtonElement | null>>>({})
  const bounds = sourceBounds(metadata, draft.resolution)
  const error = validatePeriod(draft, metadata)
  const previous = shiftPeriod(draft, -1, metadata)
  const next = shiftPeriod(draft, 1, metadata)
  const presets: Array<{ id: PeriodPreset; label: string }> = [
    ...(draft.resolution === 'hourly' ? [{ id: '24h' as const, label: '24 giờ gần nhất' }, { id: '48h' as const, label: '48 giờ gần nhất' }] : []),
    { id: '7d', label: '7 ngày gần nhất' }, { id: '30d', label: '30 ngày gần nhất' },
    { id: 'month', label: 'Tháng gần nhất' }, ...((draft.resolution !== '3h' && draft.resolution !== 'hourly') ? [{ id: 'year' as const, label: 'Năm gần nhất' }] : []),
    ...(['monthly', 'yearly'].includes(draft.resolution) ? [{ id: 'history' as const, label: 'Toàn bộ thời gian' }] : []),
  ]
  const updateDate = (key: 'startDate' | 'endDate', date: string) => {
    const next = selectPeriodDate(draft, key, date)
    setDraft(single ? { ...next, startDate: next[key], endDate: next[key] } : next)
  }
  const latest = () => {
    const next = presetPeriod(draft, 'latest', metadata)
    setDraft(next); setPickingEnd(false); setEditingTime(null)
  }
  return <form className="period-editor" onSubmit={(event) => { event.preventDefault(); if (!error) onApply(draft) }}>
    <div className="flex shrink-0 items-center justify-between gap-3 border-b border-border px-4 py-3"><div><h2 className="text-sm font-semibold text-heading">Chọn thời gian</h2><p className="mt-1 text-xs text-muted">{draft.resolution === 'hourly' ? 'Giờ Việt Nam (UTC+7)' : 'Ngày tổng hợp theo lịch nguồn'} · {(draft.resolution === '3h' || draft.resolution === 'hourly') ? 'Tối đa 31 ngày' : draft.resolution === 'daily' ? 'Tối đa 366 ngày' : draft.resolution === 'yearly' ? 'Lịch sử theo năm' : 'Lịch sử theo tháng'}</p></div><Button onClick={onClose} aria-label="Đóng lịch">✕</Button></div>
    <div className="period-editor-body">
      <div className="period-mode-controls"><SegmentedControl aria-label="Xem dữ liệu theo">
        {RESOLUTION_OPTIONS.map((option) => <Button key={option.value} variant="segment" aria-pressed={draft.resolution === option.value} onClick={() => {
          onApply({ ...draft, resolution: option.value, year: 'all', month: 'all', startDate: '', endDate: '' })
        }}>{option.label}</Button>)}
      </SegmentedControl>
      {(draft.resolution === '3h' || draft.resolution === 'hourly') && <SegmentedControl aria-label="Cách chọn thời gian">
        <Button variant="segment" aria-label="Chọn khoảng thời gian" aria-pressed={!single} onClick={() => { setSingle(false); setPickingEnd(false); setEditingTime(null) }}>Khoảng ngày</Button>
        <Button variant="segment" aria-pressed={single} onClick={() => {
          setSingle(true); setPickingEnd(false); setEditingTime(null)
          const date = draft.endDate || bounds.end.slice(0, 16)
          setDraft({ ...draft, year: 'all', month: 'all', startDate: date, endDate: date })
        }}>Một thời điểm</Button>
      </SegmentedControl>}
      </div>
      {!single && <div className="period-presets">
        <div className="flex items-center justify-between gap-2"><button type="button" className="period-quick-toggle" aria-expanded={quickOpen} aria-controls={quickOpen ? `${dateId}-presets` : undefined} onClick={() => setQuickOpen(!quickOpen)}>Chọn nhanh khoảng thời gian <DashboardIcon name={quickOpen ? 'chevronUp' : 'chevronDown'} size="tiny" /></button><button type="button" className="cursor-pointer text-xs text-accent underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-accent" onClick={latest}>Đặt lại</button></div>
        {quickOpen && <div id={`${dateId}-presets`} className="mt-2"><div className="flex flex-wrap gap-1.5" aria-label="Chọn nhanh khoảng thời gian">{presets.map((preset) => <Button key={preset.id} className="min-h-8! text-xs!" onClick={() => {
        const next = alignHourlyPeriod(presetPeriod(draft, preset.id, metadata))
        setDraft(next); setPickingEnd(false); setEditingTime(null); setQuickOpen(false)
      }}>{preset.label}</Button>)}</div>
        {bounds.end && <p className="mt-2 text-[.7rem] leading-relaxed text-muted">Tính đến ngày có dữ liệu gần nhất: {formatDate(bounds.end)}.</p>}</div>}
      </div>}
      <div className="period-endpoints" data-single={single} role="group" aria-label={single ? 'Thời điểm quan sát' : 'Ngày bắt đầu và ngày kết thúc'}>
        {!single && <span className="period-endpoint-connector" aria-hidden="true"><DashboardIcon name="arrowRight" size="small" /></span>}
        {(single ? ['startDate'] as const : ['startDate', 'endDate'] as const).map((key) => <div key={key} className="period-endpoint" data-endpoint={key} data-active={single || (key === 'endDate') === pickingEnd} onFocusCapture={() => { if (!single) setPickingEnd(key === 'endDate') }}>
          <label htmlFor={`${dateId}-${key}`} className="period-endpoint-label">{!single && <span className="period-endpoint-number" aria-hidden="true">{key === 'startDate' ? '1' : '2'}</span>}{single ? 'Thời điểm quan sát' : key === 'startDate' ? 'Bắt đầu' : 'Kết thúc'}</label>
          <div className="period-date-control">
            <DateInput id={`${dateId}-${key}`} aria-label={single ? 'Ngày quan sát' : key === 'startDate' ? 'Từ ngày' : 'Đến ngày'} value={draft[key].split('T')[0]} onValueChange={(date) => updateDate(key, date)} aria-describedby={error ? 'period-error' : undefined} />
            {(draft.resolution === '3h' || draft.resolution === 'hourly') && <button type="button" className="period-time-toggle" ref={(button) => { timeButtons.current[key] = button }} aria-label={`Chọn ${single ? 'giờ quan sát' : key === 'startDate' ? 'giờ bắt đầu' : 'giờ kết thúc'} UTC+7`} aria-expanded={editingTime === key} aria-controls={editingTime === key ? `${dateId}-${key}-hours` : undefined} disabled={!/^\d{4}-\d{2}-\d{2}/.test(draft[key])} onClick={() => setEditingTime(editingTime === key ? null : key)}><DashboardIcon name="clock" size="tiny" />{draft[key].split('T')[1] || (key === 'startDate' ? '00:00' : draft.resolution === 'hourly' ? '23:00' : '21:00')}<DashboardIcon name={editingTime === key ? 'chevronUp' : 'chevronDown'} size="tiny" /></button>}
          </div>
          {(draft.resolution === '3h' || draft.resolution === 'hourly') && editingTime === key && <div id={`${dateId}-${key}-hours`} className={`mt-2 grid ${single ? 'grid-cols-4 sm:grid-cols-8' : 'grid-cols-4'} gap-1`} role="group" aria-label={`${single ? 'Giờ quan sát' : key === 'startDate' ? 'Giờ bắt đầu' : 'Giờ kết thúc'} UTC+7`}>{(draft.resolution === 'hourly' ? Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, '0')}:00`) : HOURS).map((hour) => <button key={hour} type="button" className="period-hour" aria-pressed={draft[key].split('T')[1] === hour} disabled={!/^\d{4}-\d{2}-\d{2}/.test(draft[key])} onClick={() => {
            const instant = `${draft[key].split('T')[0]}T${hour}`
            setDraft({ ...draft, ...(single ? { startDate: instant, endDate: instant } : { [key]: instant }) })
            setEditingTime(null)
            timeButtons.current[key]?.focus({ preventScroll: true })
          }}>{hour}</button>)}</div>}
        </div>)}
      </div>
      <p className="mt-2 text-[.7rem] text-muted">Nhập ngày theo dd/mm/yyyy. Khoảng ngày thay thế bộ lọc năm/tháng và bao gồm cả hai ngày đầu, cuối.{draft.resolution === 'yearly' && ' AQI năm là trung bình các AQI tháng hợp lệ trong khoảng chọn; tháng thiếu dữ liệu không được thay bằng 0.'}{draft.resolution === 'monthly' && ' Dữ liệu là trung bình tháng: hiển thị toàn bộ các tháng giao với khoảng ngày, chưa có số liệu riêng từng ngày.'}</p>
      {error && <p id="period-error" role="alert" className="mt-3 rounded-lg bg-danger-soft p-2.5 text-xs leading-relaxed text-danger">{error}</p>}
      <div className="mt-3 flex gap-2 sm:hidden">{([{ value: previous, label: 'Khoảng trước', icon: 'chevronLeft' }, { value: next, label: 'Khoảng sau', icon: 'chevronRight' }] as const).map((period) => <Button key={period.label} disabled={!period.value} onClick={() => {
        if (!period.value) return
        setDraft(period.value); setPickingEnd(false)
      }}><DashboardIcon name={period.icon} size="small" />{period.label}</Button>)}</div>
      {bounds.start && bounds.end && <p className="mt-3 text-[.7rem] text-muted">Dữ liệu có từ {formatDate(bounds.start)} đến {formatDate(bounds.end)}.</p>}
    </div>
    <div className="flex shrink-0 items-center justify-between gap-3 border-t border-border bg-surface px-4 py-3"><Button onClick={onClose}>Hủy</Button><Button type="submit" disabled={Boolean(error)} className="border-accent! bg-accent! px-5! text-surface! enabled:hover:bg-accent-hover!">Áp dụng</Button></div>
  </form>
}

export function PeriodPicker(props: Props) {
  const id = useId()
  const anchor = useRef<HTMLButtonElement>(null)
  const [open, setOpen] = useState(false)
  const close = useCallback(() => setOpen(false), [])
  const zone = props.value.resolution === 'hourly' || props.value.resolution === '3h' ? 'UTC+7' : props.metadata?.timezone === 'Asia/Ho_Chi_Minh' ? 'UTC+7' : props.metadata?.timezone ?? 'UTC'
  return <div className="min-w-0">
    <button type="button" ref={anchor} disabled={!props.value.endDate && !sourceBounds(props.metadata, props.value.resolution).end} className="filter-select" title={`${formatDateTime(props.value.startDate)} → ${formatDateTime(props.value.endDate)} ${zone}`} aria-label="Chọn khoảng thời gian" aria-haspopup="dialog" aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => setOpen(!open)}>
      <DashboardIcon name="calendar" size="small" /><span className="min-w-0"><span className="hidden truncate sm:block">{shortPeriod(props.value)}</span><span className="grid text-left text-xs leading-tight sm:hidden">{props.value.startDate ? <><span>{formatDate(props.value.resolution === 'hourly' ? vietnamInput(props.value.startDate) : props.value.startDate)}</span>{(props.value.resolution === '3h' || props.value.resolution === 'hourly') && props.value.startDate === props.value.endDate && <span>{vietnamInput(props.value.endDate).slice(11, 16)}</span>}{props.value.startDate.slice(0, 10) !== props.value.endDate.slice(0, 10) && <span>{formatDate(props.value.resolution === 'hourly' ? vietnamInput(props.value.endDate) : props.value.endDate)}</span>}</> : shortPeriod(props.value)}</span></span><span className="shrink-0 text-[.65rem] text-muted"><span className="sm:hidden">{props.value.resolution === 'hourly' ? '1 giờ' : props.value.resolution === '3h' ? '3 giờ' : props.value.resolution === 'daily' ? 'Ngày' : props.value.resolution === 'yearly' ? 'Năm' : 'Tháng'} · </span>{zone}</span>
    </button>
    {open && <FilterPopover id={id} label="Chọn khoảng thời gian" anchor={anchor} onClose={close} centered><PeriodEditor {...props} value={props.value.resolution === 'hourly' ? { ...props.value, startDate: vietnamInput(props.value.startDate), endDate: vietnamInput(props.value.endDate) } : props.value}
      metadata={props.value.resolution === 'hourly' && props.metadata ? { ...props.metadata, start: vietnamInput(props.metadata.start), end: vietnamInput(props.metadata.end), observationStart: vietnamInput(props.metadata.observationStart ?? props.metadata.start), observationEnd: vietnamInput(props.metadata.observationEnd ?? props.metadata.end) } : props.metadata}
      onClose={close} onApply={(next) => { props.onChange(next.resolution === 'hourly' ? { ...next, startDate: utcInput(next.startDate), endDate: utcInput(next.endDate) } : next); close() }} /></FilterPopover>}
  </div>
}
