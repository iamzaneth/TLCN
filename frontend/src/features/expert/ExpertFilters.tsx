import { useCallback, useId, useRef, useState } from 'react'
import { FilterPopover } from '../../components/ui/FilterPopover'
import { initialConfig, monthEnd, periodPreset } from './config'
import type { Catalog, Config } from './types'
import { metricName } from './formatting'
import { monthLabel } from './temporal'

function MultiSelect({ label, selected, options, limit, onChange }: { label: string; selected: string[]; options: { value: string; label: string }[]; limit: number; onChange: (values: string[]) => void }) {
  const [open, setOpen] = useState(false), [search, setSearch] = useState('')
  const anchor = useRef<HTMLButtonElement>(null), id = useId(), close = useCallback(() => setOpen(false), [])
  const normalize = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLocaleLowerCase('vi')
  const matches = options.filter(o => normalize(o.label + ' ' + o.value).includes(normalize(search)))
  const names = selected.map(v => options.find(o => o.value === v)?.label ?? v)
  return <div className="ex-select"><span className="ex-field-label">{label} <small>{selected.length}/{limit}</small></span>
    <button ref={anchor} type="button" aria-label={`Chọn ${label.toLowerCase()}`} aria-haspopup="dialog" aria-expanded={open} onClick={() => { setSearch(''); setOpen(!open) }} title={names.join(', ')}><span>{names.length ? names.join(', ') : 'Chọn ít nhất một'}</span><span aria-hidden="true">⌄</span></button>
    {open && <FilterPopover id={id} label={`Chọn ${label.toLowerCase()}`} anchor={anchor} onClose={close}>
      <div className="ex-multi-panel"><div className="ex-multi-head"><strong>{label} · {selected.length}/{limit}</strong><button type="button" onClick={close} aria-label="Đóng lựa chọn">✕</button></div>
        <input data-autofocus type="search" aria-label={`Tìm ${label.toLowerCase()}`} placeholder="Tìm kiếm…" value={search} onChange={e => setSearch(e.target.value)} />
        <div className="ex-multi-options">{matches.map(o => <label key={o.value}><input type="checkbox" checked={selected.includes(o.value)} disabled={!selected.includes(o.value) && selected.length >= limit} onChange={e => onChange(e.target.checked ? [...selected, o.value] : selected.filter(v => v !== o.value))} />{o.label}</label>)}{!matches.length && <p>Không có kết quả phù hợp.</p>}</div>
        <div className="ex-multi-head"><button type="button" onClick={() => onChange([])}>Xóa lựa chọn</button><button type="button" onClick={close}>Xong</button></div>
      </div>
    </FilterPopover>}
  </div>
}
export function ExpertFilters({ catalog, draft, module, loading, dirty, onChange, onRun }: { catalog: Catalog; draft: Config; module: string; loading: boolean; dirty: boolean; onChange: (config: Config) => void; onRun: () => void }) {
  const [expanded, setExpanded] = useState(false)
  const catalogBounds = draft.timeline_id === catalog.timeline
  const update = (patch: Partial<Config>) => onChange({ ...draft, ...patch })
  return <section id="expert-filters" className="ex-panel ex-filters" data-expanded={expanded} data-filter-container>
    <div className="ex-filter-heading"><h2>Dữ liệu & điều kiện phân tích</h2><span>CAMS · Tháng</span><button type="button" className="ex-mobile-filter" data-filter-toggle aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>Bộ lọc {expanded ? '−' : '+'}</button></div>
    <form onSubmit={e => { e.preventDefault(); onRun(); if (window.matchMedia('(max-width: 700px)').matches) setExpanded(false) }}>
      <div className="ex-primary-filters">
        <MultiSelect label="Tỉnh" selected={draft.locations} limit={8} options={catalog.locations.map(p => ({ value: p.code, label: p.name }))} onChange={locations => update({ locations })} />
        <MultiSelect label="Biến" selected={draft.metrics} limit={4} options={Object.entries(catalog.metrics).map(([value, meta]) => ({ value, label: `${metricName(value)} · ${meta.unit}` }))} onChange={metrics => update({ metrics })} />
        <label>Khoảng phân tích · từ<input type="month" required value={draft.start.slice(0, 7)} min={catalogBounds ? catalog.start.slice(0, 7) : undefined} max={catalogBounds ? [draft.end.slice(0, 7), catalog.end.slice(0, 7)].sort()[0] : draft.end.slice(0, 7)} onChange={e => { if (e.target.value && e.target.value <= draft.end.slice(0, 7)) update({ start: e.target.value + '-01' }) }} /></label>
        <label>Đến tháng<input type="month" required value={draft.end.slice(0, 7)} min={catalogBounds ? [draft.start.slice(0, 7), catalog.start.slice(0, 7)].sort().at(-1) : draft.start.slice(0, 7)} max={catalogBounds ? catalog.end.slice(0, 7) : undefined} onChange={e => { if (e.target.value >= draft.start.slice(0, 7)) update({ end: monthEnd(e.target.value) }) }} /></label>
        <div className="ex-filter-actions"><button className="ex-primary" disabled={loading || !draft.locations.length || !draft.metrics.length}>{loading ? 'Đang phân tích…' : 'Phân tích dữ liệu →'}</button><button type="button" onClick={() => onChange(initialConfig(catalog))}>Đặt lại</button></div>
      </div>
      <details className="ex-advanced"><summary>Điều kiện nâng cao <span>{Math.round(draft.min_coverage * 100)}% độ phủ{module === 'correlation' ? ` · ≥${draft.min_pairs} cặp` : module === 'timeseries' ? ` · trượt ${draft.rolling_window} tháng` : ''}</span></summary>
      <div className="ex-filter-secondary"><div className="ex-presets"><span>Khoảng nhanh</span>{[12, 36, 60].map(months => <button type="button" key={months} onClick={() => update(periodPreset(catalog, months))}>{months / 12} năm</button>)}<button type="button" onClick={() => update({ start: catalog.start.slice(0, 7) + '-01', end: monthEnd(catalog.end.slice(0, 7)) })}>Toàn kỳ</button></div></div>
        <div className="ex-filter-grid">
          <label>Độ phủ tháng tối thiểu (%)<input type="number" min="0" max="100" required value={Math.round(draft.min_coverage * 100)} onChange={e => update({ min_coverage: Number(e.target.value) / 100 })} /></label>
          {module === 'correlation' && <label>Số cặp tối thiểu<input type="number" min="3" max="120" required value={draft.min_pairs} onChange={e => update({ min_pairs: Number(e.target.value) })} /></label>}
          {['', 'timeseries'].includes(module) && <label>Cửa sổ trượt (tháng)<input type="number" min="2" max="12" required value={draft.rolling_window} onChange={e => update({ rolling_window: Number(e.target.value) })} /></label>}
          {module === 'spatial' && <label>Năm so sánh với năm liền trước<input type="number" min="1900" max="2200" required value={draft.comparison_year ?? ''} onChange={e => update({ comparison_year: Number(e.target.value) || null })} /></label>}
        </div><p className="ex-note">Độ phủ = số tháng có giá trị / số tháng được chọn; không đo độ đầy đủ mẫu giờ/ngày. Ngưỡng là điều kiện khám phá, không phải quy chuẩn.</p>
      </details>
    </form>
    <p className={`ex-filter-summary ${dirty ? 'is-dirty' : ''}`} role="status">{dirty ? 'Bạn đang chỉnh cấu hình. Kết quả và xuất dữ liệu vẫn theo bộ lọc đã áp dụng.' : `${draft.locations.length} tỉnh · ${draft.metrics.map(metricName).join(', ')} · ${monthLabel(draft.start.slice(0, 7))} – ${monthLabel(draft.end.slice(0, 7))}`}</p>
    {draft.timeline_id !== catalog.timeline && <p className="ex-notice">Liên kết dùng phiên {draft.timeline_id}. Đặt lại để dùng phiên mới nhất: {catalog.timeline}.</p>}
  </section>
}
