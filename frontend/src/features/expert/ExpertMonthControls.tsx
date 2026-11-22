import { monthLabel } from './temporal'

export function ExpertMonthControls({ months, first, last, index, timezone, onRange, onSelect }: {
  months: string[]; first: number; last: number; index: number; timezone: string
  onRange: (first: number, last: number) => void; onSelect: (index: number) => void
}) {
  if (!months.length) return null
  return <div className="ex-temporal-controls">
    <fieldset className="ex-month-range"><legend>Khoảng phân tích trên biểu đồ</legend>
      <div className="ex-month-fields"><label>Từ tháng<input aria-label="Bắt đầu khoảng biểu đồ" type="month" min={months[0]} max={months[last]} value={months[first]} onChange={e => { const i = months.indexOf(e.target.value); if (i >= 0 && i <= last) onRange(i, last) }} /></label><span aria-hidden="true">–</span><label>Đến tháng<input aria-label="Kết thúc khoảng biểu đồ" type="month" min={months[first]} max={months.at(-1)} value={months[last]} onChange={e => { const i = months.indexOf(e.target.value); if (i >= first) onRange(first, i) }} /></label></div>
      <span className="ex-range-summary">{monthLabel(months[first])} – {monthLabel(months[last])} · {last - first + 1} tháng</span>
    </fieldset>
    <fieldset className="ex-selected-month"><legend>Tháng đang tra cứu</legend>
      <div className="ex-month-stepper"><button type="button" aria-label="Tháng trước" disabled={index <= first} onClick={() => onSelect(index - 1)}>←</button><label><span>Tháng {monthLabel(months[index])}</span><input aria-label="Tháng đang tra cứu" type="month" min={months[first]} max={months[last]} value={months[index]} onChange={e => { const i = months.indexOf(e.target.value); if (i >= first && i <= last) onSelect(i) }} /></label><button type="button" aria-label="Tháng sau" disabled={index >= last} onClick={() => onSelect(index + 1)}>→</button></div>
      <span className="ex-range-summary">{timezone} · tra cứu trong dữ liệu đã tải</span>
    </fieldset>
  </div>
}
