import { DataTable, TableRegion } from '../../components/ui/DataTable'
import { AQI_BANDS, aqiBand, MISSING_AQI_COLOR } from '../../shared/aqiPalette'
import { num, percentage, statisticalNumber, metricName } from './formatting'
import { useMemo, useState, type PointerEvent } from 'react'
import { ExpertMonthControls } from './ExpertMonthControls'
import { monthIndex, monthLabel, monthRange } from './temporal'
import { ExpertTabs } from './ExpertTabs'
import { monthlyPath } from './seriesGeometry'
import { configSearch } from './config'
import { histogramBins } from './chartMath'
import { ExpertProvinceMap } from './ExpertProvinceMap'
import { chartTextWidth, useChartWidth } from '../analytics/chartLayout'
import type { Correlation, Series } from './types'
const colors = ['#077782', '#956007', '#7356a4', '#15803d', '#b44772', '#867324', '#2867ab', '#595e66']

export function LineChart({ series, rolling = false, month, onMonthChange, timezone = 'Asia/Ho_Chi_Minh' }: { series: Series[]; rolling?: boolean; month?: string; onMonthChange?: (month: string) => void; timezone?: string }) {
  const { containerRef, width: measuredWidth } = useChartWidth(790)
  const width = Math.max(240, measuredWidth)
  const plotHeight = width < 520 ? 180 : 236
  const plotBottom = 30 + plotHeight
  const [hidden, setHidden] = useState<string[]>([]), [start, setStart] = useState(0), [end, setEnd] = useState<number | null>(null), [localMonth, setLocalMonth] = useState('')
  const months = useMemo(() => series[0]?.points.map(p => p.date) ?? [], [series])
  const [first, last] = monthRange(months, start, end ?? months.length - 1)
  const geometry = useMemo(() => {
    const visible = series.filter(s => !hidden.includes(s.location))
    const values = visible.flatMap(s => s.points.slice(first, last + 1).flatMap(p => [p.value, ...rolling ? [p.rolling] : []])).filter((v): v is number => v !== null)
    const minimum = values.length ? Math.min(...values) : 0
    const maximum = values.length ? Math.max(...values) : 1
    const padding = minimum === maximum ? Math.max(.1, Math.abs(minimum) * .05) : 0
    const lo = series[0]?.metric === 'aqi' ? Math.max(0, minimum - padding) : minimum - padding
    const hi = maximum + padding
    const left = Math.min(width * .4, Math.max(64, ...[0, .25, .5, .75, 1].map(t => chartTextWidth(num(hi - t * (hi - lo)), 12) + 14)))
    const plotWidth = Math.max(1, width - left - 20)
    const scale = (v: number) => plotBottom - (v - lo) / (hi - lo || 1) * plotHeight, x = (i: number) => left + (i - first) / Math.max(last - first, 1) * plotWidth
    return { visible, hasValues: values.length > 0, lo, hi, scale, x, left, plotWidth, paths: visible.map(s => ({
      key: s.location + s.metric, color: colors[series.indexOf(s) % 8],
      value: monthlyPath(s.points, 'value', first, last, x, scale),
      rolling: rolling ? monthlyPath(s.points, 'rolling', first, last, x, scale) : null,
    })) }
  }, [series, hidden, first, last, rolling, width, plotBottom, plotHeight])
  const { visible, hasValues, lo, hi, scale, x, left, plotWidth, paths } = geometry
  const index = monthIndex(months, month ?? localMonth, first, last)
  const tickSteps = width < 460 ? 2 : width < 800 ? 3 : 5
  const monthsOnAxis = [...new Set(Array.from({ length: tickSteps + 1 }, (_, tick) =>
    first + Math.round((last - first) * tick / tickSteps)))]
  const selectMonth = (i: number) => { const next = months[i]; if (next) { setLocalMonth(next); onMonthChange?.(next) } }
  const selectRange = (a: number, b: number) => { setStart(a); setEnd(b); selectMonth(Math.max(a, Math.min(b, index))) }
  const inspectMonth = (event: PointerEvent<SVGRectElement>) => {
    const matrix = event.currentTarget.ownerSVGElement?.getScreenCTM()
    if (!matrix) return
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse())
    selectMonth(Math.max(first, Math.min(last, Math.round(first + (point.x - left) / plotWidth * (last - first)))))
  }
  return <div className="ex-line-chart" ref={containerRef}>
    <div className="ex-chart-toolbar"><span>{metricName(series[0]?.metric ?? '')} · {series[0]?.unit} · Tháng</span><button type="button" onClick={() => { setStart(0); setEnd(null); setHidden([]); setLocalMonth(''); onMonthChange?.(months.at(-1) ?? '') }}>Đặt lại thu phóng</button></div>
    {!hasValues ? <p role="status" className="ex-empty">Không có giá trị hợp lệ hoặc tất cả chuỗi đang ẩn.</p> : <div className="ex-chart-scroll"><svg viewBox={`0 0 ${width} ${plotBottom + 45}`} role="img" aria-label={`Chuỗi thời gian ${series.map(s => s.name).join(', ')}; ${series[0]?.unit}; tháng; khoảng trống là thiếu dữ liệu`}>
      {[0, .25, .5, .75, 1].map(t => <g key={t}><line x1={left} x2={width - 20} y1={30 + t * plotHeight} y2={30 + t * plotHeight} stroke="#dce5e7" /><text x={left - 7} y={34 + t * plotHeight} textAnchor="end">{num(hi - t * (hi - lo))}</text></g>)}
      {paths.map(p => <g key={p.key}>
        <path d={p.value.path} fill="none" stroke={p.color} strokeWidth="2" />
        {p.value.isolated.map((v, i) => <circle key={i} cx={v.x} cy={v.y} r="3" fill={p.color} />)}
        {p.rolling && <path d={p.rolling.path} fill="none" stroke={p.color} strokeDasharray="6 4" strokeWidth="2" />}
      </g>)}
      {visible.map((s, j) => { const value = s.points[index]?.value; return value == null ? null : <circle key={s.location} cx={x(index)} cy={scale(value)} r="4" fill={paths[j].color} /> })}
      <rect x={left} y="30" width={plotWidth} height={plotHeight} fill="transparent" onPointerMove={inspectMonth} onPointerDown={inspectMonth} />
      {!!months.length && <line x1={x(index)} x2={x(index)} y1="30" y2={plotBottom} stroke="#526f85" strokeDasharray="3 3" pointerEvents="none" />}
      {monthsOnAxis.map(i => <text key={i} x={x(i)} y={plotBottom + 25} textAnchor={i === first ? 'start' : i === last ? 'end' : 'middle'}>{monthLabel(series[0]?.points[i]?.date ?? '')}</text>)}
    </svg></div>}
    <div className="ex-legend">{series.map((s, j) => <button type="button" key={s.location + s.metric} aria-pressed={!hidden.includes(s.location)} onClick={() => setHidden(old => old.includes(s.location) ? old.filter(k => k !== s.location) : [...old, s.location])}><i style={{ background: colors[j % 8] }} />{s.name}</button>)}</div>
    <div className="ex-time-inspector">
      <ExpertMonthControls months={months} first={first} last={last} index={index} timezone={timezone} onRange={selectRange} onSelect={selectMonth} />
    {!!months.length && <div className="ex-month-details" role="status" aria-live="polite" aria-label={`Giá trị tháng ${monthLabel(months[index])}`}><strong>{monthLabel(months[index])}</strong><ul>{visible.map(s => <li key={s.location}><i aria-hidden="true" style={{ background: colors[series.indexOf(s) % 8] }} /><span>{s.name}</span><b>{s.points[index]?.value == null ? 'Thiếu dữ liệu' : `${num(s.points[index]?.value)} ${s.unit}`}</b>{rolling && <small>Trượt: {s.points[index]?.rolling == null ? 'Thiếu cửa sổ đầy đủ' : `${num(s.points[index]?.rolling)} ${s.unit}`}</small>}</li>)}</ul></div>}
    </div>
    <p className="ex-note">Khoảng trống = thiếu dữ liệu. {rolling && 'Nét đứt: trung bình trượt trên cửa sổ tháng liên tiếp đầy đủ.'}</p>
  </div>
}
export function Distribution({ series, histogram = true }: { series: Series[]; histogram?: boolean }) {
  const [selected, setSelected] = useState(''), [bins, setBins] = useState(8), [view, setView] = useState('box')
  const inspected = series.find(s => s.location === selected)
  const values = series.flatMap(s => [s.statistics.minimum, s.statistics.maximum]).filter((v): v is number => v !== null)
  if (!values.length) return <p className="ex-empty">Chưa có dữ liệu phân bố.</p>
  const lo = Math.min(...values), hi = Math.max(...values), x = (v: number) => 150 + (v - lo) / (hi - lo || 1) * 540
  const box = <>
    <div className="ex-chart-scroll"><svg viewBox={`0 0 790 ${series.length * 52 + 55}`} role="img" aria-label="Box Plot: min, P25, median, P75, max; thống kê giá trị tháng">
      {series.map((s, i) => {
        const st = s.statistics, y = 25 + i * 52; return <g key={s.location + s.metric} role="button" tabIndex={0} aria-label={`${s.name}: median ${num(st.median)}, n=${st.n}`} onClick={() => setSelected(s.location)} onKeyDown={e => { if (['Enter', ' '].includes(e.key)) { e.preventDefault(); setSelected(s.location) } }} opacity={selected && selected !== s.location ? .45 : 1}>
          <text x="140" y={y + 5} textAnchor="end">{s.name} (n={st.n})</text>{st.minimum !== null && <>
            <line x1={x(st.minimum)} x2={x(st.maximum!)} y1={y} y2={y} stroke={colors[i % 8]} />
            <rect x={x(st.p25!)} y={y - 10} width={Math.max(1, x(st.p75!) - x(st.p25!))} height="20" fill={colors[i % 8]} opacity=".25" />
            <line x1={x(st.median!)} x2={x(st.median!)} y1={y - 13} y2={y + 13} stroke={colors[i % 8]} strokeWidth="3" />
            <title>{s.name}: min {num(st.minimum)}, P25 {num(st.p25)}, median {num(st.median)}, P75 {num(st.p75)}, max {num(st.maximum)}</title>
          </>}</g>
      })}
      <text x="150" y={series.length * 52 + 35}>{num(lo)}</text>
      <text x="690" y={series.length * 52 + 35} textAnchor="end">{num(hi)} {series[0]?.unit}</text>
    </svg></div>
    {inspected && <p role="status" className="ex-chart-tooltip">{inspected.name} · n={inspected.statistics.n} · Mean {num(inspected.statistics.mean)} · Median {num(inspected.statistics.median)} · Std mẫu {num(inspected.statistics.std)} {inspected.unit}</p>}
    <p className="ex-note">Hộp P25–P75; vạch giữa là median; hai đầu là min–max. Phân vị nội suy tuyến tính (type 7). Đây là phân bố các giá trị tháng.</p>
  </>
  const histograms = <><div className="ex-chart-toolbar"><label>Số khoảng histogram <select value={bins} onChange={e => setBins(Number(e.target.value))}>{[4, 8, 12, 16, 24].map(n => <option key={n} value={n}>{n}</option>)}</select></label><span>Khoảng [min, max); khoảng cuối bao gồm max</span></div><div className="ex-histograms">{series.map(s => {
      const buckets = histogramBins(s.points.map(p => p.value), bins), maxCount = Math.max(...buckets.map(b => b.count), 1)
      const iqr = s.statistics.p25 == null || s.statistics.p75 == null ? null : s.statistics.p75 - s.statistics.p25
      const outliers = iqr == null ? [] : s.points.filter(p => p.value !== null && (p.value < s.statistics.p25! - 1.5 * iqr || p.value > s.statistics.p75! + 1.5 * iqr))
      return <section key={s.location + s.metric}><h3>{s.name} · n={s.statistics.n}</h3><div className="ex-bars" role="group" aria-label={`Histogram ${s.name}`}>{buckets.map((b, i) => <button type="button" key={i} title={`${num(b.min)} – ${num(b.max)} ${s.unit}: ${b.count} tháng`} aria-label={`${s.name}: ${num(b.min)} đến ${num(b.max)} ${s.unit}: ${b.count} tháng`} onClick={() => setSelected(s.location)}><span>{b.count}</span><i style={{ height: b.count / maxCount * 100 }} /><small>{num(b.min)}</small></button>)}</div>
      <details className="ex-outliers"><summary>Giá trị ngoài 1,5 × IQR ({outliers.length})</summary><p className="ex-note">Ngoài [P25 − 1,5 × IQR, P75 + 1,5 × IQR]; chỉ đánh dấu để kiểm tra, không loại khỏi thống kê. Râu biểu đồ vẫn là min–max.</p>{outliers.length ? <TableRegion label={`Giá trị ngoài IQR · ${s.name}`}><DataTable><thead><tr><th>Tháng</th><th data-align="right">Giá trị ({s.unit})</th></tr></thead><tbody>{outliers.map(p => <tr key={p.date}><th scope="row">{p.date}</th><td data-align="right">{statisticalNumber(p.value)}</td></tr>)}</tbody></DataTable></TableRegion> : <p className="ex-note">Không có giá trị ngoài khoảng này.</p>}</details></section>
    })}</div></>
  return histogram ? <ExpertTabs label="Trực quan hóa phân bố" value={view} onChange={setView} items={[{ key: 'box', label: 'Box Plot · so sánh tỉnh', content: box }, { key: 'histogram', label: 'Histogram & ngoài IQR', content: histograms }]} /> : box

}
export function Seasonality({ series, coverage = false, config }: { series: Series[]; coverage?: boolean; config?: import('./types').Config }) {
  const [selected, setSelected] = useState(''), [province, setProvince] = useState('')
  const currentProvince = series.some(s => s.location === province) ? province : series[0]?.location
  const allValues = series.flatMap(s => s.points.map(p => p.value)).filter((v): v is number => v !== null), globalLo = Math.min(...allValues), globalHi = Math.max(...allValues)
  if (coverage) return <AvailabilityMatrix series={series} config={config} />
  return <><div className="ex-chart-toolbar"><label>Tỉnh đang xem<select value={currentProvince ?? ''} onChange={e => setProvince(e.target.value)}>{series.map(s => <option key={s.location} value={s.location}>{s.name}</option>)}</select></label><span>{series.length} tỉnh · dùng chung thang màu để đối chiếu</span></div>{series[0]?.metric === 'aqi' && <div className="ex-legend" aria-label="Thang màu AQI">{AQI_BANDS.map(band => <span key={band.maximum}><i style={{ backgroundColor: band.background }} />{band.label} {band.range}</span>)}</div>}{series.map(s => {
    const years = [...new Set(s.points.map(p => p.date.slice(0, 4)))], lo = globalLo, hi = globalHi; return <section key={s.location + s.metric} className="ex-season" hidden={s.location !== currentProvince}>
      <h3>{s.name} · {s.unit}</h3>
      <TableRegion label={`Bản đồ nhiệt mùa vụ · ${s.name}`}>
        <DataTable data-matrix className="ex-heatmap">
          <caption>{coverage ? 'Khả dụng của giá trị tháng; không phải độ phủ mẫu giờ' : 'Năm × tháng · cùng thang màu giữa các tỉnh; —: thiếu · ·: ngoài kỳ chọn'}</caption>
          <thead>
            <tr>
              <th>Năm</th>{Array.from({ length: 12 }, (_, i) =>
                <th key={i}>T{i + 1}</th>)}</tr>
          </thead>
          <tbody>{years.map(year =>
            <tr key={year}>
              <th scope="row">{year}</th>{Array.from({ length: 12 }, (_, i) => { const date = `${year}-${String(i + 1).padStart(2, '0')}`, p = s.points.find(p => p.date === date), v = p?.value; return <td key={i} style={s.metric === 'aqi' ? { backgroundColor: (aqiBand(v) ?? MISSING_AQI_COLOR).background, color: (aqiBand(v) ?? MISSING_AQI_COLOR).foreground } : { background: v == null ? 'var(--color-surface-subtle)' : `hsl(172 42% ${94 - (v - lo) / (hi - lo || 1) * 34}%)` }} title={`${year}-${i + 1}: ${num(v)} ${s.unit}`}><button type="button" disabled={!p} aria-pressed={selected === `${s.location}:${p?.date}`} aria-label={`${s.name} ${year}-${i + 1}: ${num(v)} ${s.unit}`} onClick={() => setSelected(`${s.location}:${p?.date}`)}>{!p ? '·' : v == null ? '—' : num(v)}</button></td> })}</tr>)}</tbody>
        </DataTable>
      </TableRegion><p className="ex-note">{s.metric === 'aqi' ? 'Màu AQI dùng chung với Live và lịch sử; giá trị tháng là trung bình.' : `Thang chung: ${num(lo)} → ${num(hi)} ${s.unit}.`} {selected.startsWith(s.location + ':') && `Tháng chọn: ${selected.split(':')[1]} · ${num(s.points.find(p => p.date === selected.split(':')[1])?.value)} ${s.unit}`}</p>{config && selected.startsWith(s.location + ':') && <a className="ex-context-link" href={'/expert/timeseries' + configSearch({ ...config, locations: [s.location], metrics: [s.metric] })}>Xem chuỗi thời gian tỉnh này →</a>}{!coverage && <details><summary>Phân bố và thống kê từng tháng</summary><Distribution histogram={false} series={s.seasonal.map(m => ({ ...s, name: `Tháng ${m.month}`, location: `${s.location}-${m.month}`, statistics: m }))} />
      { <TableRegion label={`Thống kê mùa vụ · ${s.name}`}>
        <DataTable>
          <caption>Thống kê theo tháng qua các năm</caption>
          <thead>
            <tr>
              <th>Tháng</th>
              <th data-align="right">n / kỳ vọng</th>
              <th data-align="right">Mean</th>
              <th data-align="right">Median</th>
              <th data-align="right">P25</th>
              <th data-align="right">P75</th>
              <th data-align="right">P90</th>
            </tr>
          </thead>
          <tbody>{s.seasonal.map(m =>
            <tr key={m.month}>
              <th scope="row">{m.month}</th>
              <td data-align="right">{m.n} / {m.expected}</td>{[m.mean, m.median, m.p25, m.p75, m.p90].map((v, i) =>
                <td key={i} data-align="right">{statisticalNumber(v)}</td>)}</tr>)}</tbody>
        </DataTable>
      </TableRegion>}</details>}</section>
  })}</>
}
export function Scatter({ pair, units }: { pair: Correlation | undefined; units?: Record<string, { unit: string }> }) {
  const [index, setIndex] = useState(0)
  if (!pair || !pair.pairs.length) return <p className="ex-empty">Chưa có cặp đồng thời để vẽ scatter.</p>
  const xs = pair.pairs.map(p => p.x), ys = pair.pairs.map(p => p.y), loX = Math.min(...xs), loY = Math.min(...ys), dx = Math.max(...xs) - loX || 1, dy = Math.max(...ys) - loY || 1
  const point = pair.pairs[Math.min(index, pair.pairs.length - 1)], xLabel = `${metricName(pair.x)} (${units?.[pair.x]?.unit ?? '—'})`, yLabel = `${metricName(pair.y)} (${units?.[pair.y]?.unit ?? '—'})`
  return <><div className="ex-chart-scroll"><svg viewBox="0 0 790 320" role="img" aria-label={`Scatter ${pair.x} và ${pair.y}, ${pair.n} cặp`}>
    <path d="M70 25V255H745" fill="none" stroke="var(--color-border-strong)" />{pair.pairs.map((p, i) => <circle key={p.date} cx={70 + (p.x - loX) / dx * 650} cy={240 - (p.y - loY) / dy * 195} r={p === point ? 6 : 4} fill={p === point ? 'var(--color-highlight)' : 'var(--color-accent)'} opacity=".8" onPointerEnter={() => setIndex(i)} onClick={() => setIndex(i)}><title>{p.date}: {xLabel}={num(p.x)}, {yLabel}={num(p.y)}</title></circle>)}
    <text x="70" y="275">{num(loX)}</text><text x="725" y="275" textAnchor="end">{num(Math.max(...xs))}</text><text x="65" y="40" textAnchor="end">{num(Math.max(...ys))}</text><text x="65" y="245" textAnchor="end">{num(loY)}</text><text x="395" y="305" textAnchor="middle">{xLabel}</text><text x="70" y="15">Y: {yLabel}</text>
  </svg></div><label className="ex-point-inspector">Tra cứu cặp tháng<input aria-label="Tra cứu điểm scatter" type="range" min="0" max={pair.pairs.length - 1} value={Math.min(index, pair.pairs.length - 1)} onChange={e => setIndex(Number(e.target.value))} /></label><p className="ex-chart-tooltip" role="status">{point.date} · {xLabel}: {num(point.x)} · {yLabel}: {num(point.y)}</p></>
}
export function DifferenceMap({ series, config }: { series: Series[]; config?: import('./types').Config }) {
  return <ExpertProvinceMap series={series} config={config} mode="delta" />
}

export function CorrelationMatrix({ result, onSelect, method = 'pearson', selected }: { result: import('./types').Analysis; onSelect: (key: string) => void; method?: 'pearson' | 'spearman'; selected?: string }) {
  const [localLocation, setLocalLocation] = useState('')
  const location = selected?.split(':')[0] || (result.query.locations.includes(localLocation) ? localLocation : result.query.locations[0])
  return <><label className="ex-matrix-location">Tỉnh trên ma trận<select value={location} onChange={e => { setLocalLocation(e.target.value); const pair = result.correlations.find(p => p.location === e.target.value); if (pair) onSelect(`${pair.location}:${pair.x}:${pair.y}`) }}>{result.query.locations.map(code => <option key={code} value={code}>{result.series.find(s => s.location === code)?.name ?? code}</option>)}</select></label><TableRegion className="ex-correlation-matrix" label="Ma trận tương quan"><p className="ex-note">Thang màu đối xứng −1 (xanh) → 0 (trắng) → +1 (cam). —: không đủ cặp/độ phủ hoặc chuỗi không biến thiên.</p>{result.query.locations.filter(code => code === location).map(location => {
    const local = result.series.filter(s => s.location === location); return <DataTable key={location} data-matrix>
      <caption>Ma trận {method === 'pearson' ? 'Pearson' : 'Spearman'} · {local[0]?.name} · chọn ô để xem scatter và số cặp</caption>
      <thead>
        <tr>
          <th>Biến</th>{local.map(s =>
            <th key={s.metric}>{s.metric} ({s.unit})</th>)}</tr>
      </thead>
      <tbody>{local.map(a =>
        <tr key={a.metric}>
          <th>{a.metric}</th>{local.map(b => { const pair = result.correlations.find(p => p.location === location && ((p.x === a.metric && p.y === b.metric) || (p.y === a.metric && p.x === b.metric))); return <td key={b.metric} style={{ background: pair?.[method] == null ? 'var(--color-surface-subtle)' : `hsl(${pair[method]! < 0 ? 215 : 18} 60% ${97 - Math.abs(pair[method]!) * 36}%)` }}>{a.metric === b.metric ? (a.eligible && a.statistics.n >= result.query.min_pairs && a.statistics.std !== null && a.statistics.std > 0 ? '1' : '—') : <button aria-pressed={selected === `${pair?.location}:${pair?.x}:${pair?.y}`} disabled={!pair} title={pair ? `${metricName(pair.x)} × ${metricName(pair.y)}; ${method}=${num(pair[method])}; n=${pair.n}; ${pair.reason ?? 'Ghép cùng tỉnh và tháng'}` : 'Chưa có cặp'} onClick={() => pair && onSelect(`${pair.location}:${pair.x}:${pair.y}`)}>{num(pair?.[method])}</button>}</td> })}</tr>)}</tbody>
    </DataTable>
  })}</TableRegion></>
}

export function AvailabilityMatrix({ series, config }: { series: Series[]; config?: import('./types').Config }) {
  const [selected, setSelected] = useState('')
  const months = series[0]?.points.map(p => p.date) ?? []
  return <><TableRegion label="Khả dụng theo tỉnh và tháng"><DataTable data-matrix className="ex-heatmap ex-availability"><caption>Tỉnh × tháng · ✓: có giá trị · —: thiếu. Khả dụng tháng, không phải độ đầy đủ mẫu giờ/ngày.</caption><thead><tr><th data-pinned scope="col">Tỉnh</th><th data-align="right">Độ phủ</th>{months.map(m => <th key={m}>{m}</th>)}</tr></thead><tbody>{series.map(s => <tr key={s.location}><th data-pinned scope="row">{s.name}</th><td data-align="right">{percentage(s.statistics.coverage)}</td>{s.points.map(p => <td key={p.date} data-available={p.value !== null}><button type="button" aria-pressed={selected === `${s.location}:${p.date}`} title={`${s.name} · ${p.date} · ${num(p.value)} ${s.unit}`} aria-label={`${s.name} ${p.date}: ${p.value === null ? 'Thiếu' : 'Có giá trị'}`} onClick={() => setSelected(`${s.location}:${p.date}`)}>{p.value === null ? '—' : '✓'}</button></td>)}</tr>)}</tbody></DataTable></TableRegion>{selected && <p className="ex-note" role="status">{series.find(s => s.location === selected.split(':')[0])?.name} · {selected.split(':')[1]}: {num(series.find(s => s.location === selected.split(':')[0])?.points.find(p => p.date === selected.split(':')[1])?.value)} {series[0]?.unit}. Không có chẩn đoán nguyên nhân thiếu trong API hiện tại.</p>}{config && <nav className="ex-workflow">{series.filter(s => s.eligible).map(s => <a key={s.location} href={'/expert/timeseries' + configSearch({ ...config, locations: [s.location], metrics: [s.metric] })}>{s.name}: chuỗi đủ độ phủ →</a>)}</nav>}<p className="ex-note">Điều kiện phân tích áp dụng trên toàn khoảng truy vấn. Tương quan còn cần số cặp tối thiểu và chuỗi có biến thiên.</p></>
}
