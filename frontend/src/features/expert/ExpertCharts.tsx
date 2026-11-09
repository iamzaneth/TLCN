import { num } from './formatting'
import { useEffect, useState } from 'react'
import { loadVietnamProvinceMapData, type ProvinceFeatureCollection } from '../geography/provinceMapData'
import type { Correlation, Series } from './types'
const colors = ['#087f8c', '#bd572d', '#7356a4', '#427c41', '#b44772', '#867324', '#2867ab', '#595e66']

export function LineChart({ series, rolling = false }: { series: Series[]; rolling?: boolean }) {
  const values = series.flatMap(s => s.points.flatMap(p => [p.value, ...rolling ? [p.rolling] : []])).filter((v): v is number => v !== null)
  if (!values.length) return <p className="ex-empty">Không có giá trị hợp lệ trong kỳ đã chọn.</p>
  const lo = Math.min(...values), hi = Math.max(...values), scale = (v: number) => 210 - (v - lo) / (hi - lo || 1) * 170
  const count = series[0]?.points.length ?? 0, x = (i: number) => 55 + i / (Math.max(count - 1, 1)) * 690
  return <>
    <svg viewBox="0 0 790 265" role="img" aria-label={`Chuỗi thời gian ${series.map(s => s.name).join(', ')}; có bảng số liệu bên dưới`}>
      {[0, .5, 1].map(t =>
        <g key={t}>
          <line x1="55" x2="745" y1={40 + t * 170} y2={40 + t * 170} stroke="#d7e5e1" />
          <text x="48" y={44 + t * 170} textAnchor="end">{num(hi - t * (hi - lo))}</text>
        </g>)}
      {series.map((s, j) =>
        <g key={s.location + s.metric}>{s.points.map((p, i) => p.value === null ? null : <g key={p.date}>{i > 0 && s.points[i - 1].value !== null && <line x1={x(i - 1)} x2={x(i)} y1={scale(s.points[i - 1].value!)} y2={scale(p.value)} stroke={colors[j % 8]} strokeWidth="2" />}<circle cx={x(i)} cy={scale(p.value)} r="3" fill={colors[j % 8]}>
          <title>{s.name} · {p.date}: {num(p.value)} {s.unit}</title>
        </circle>{rolling && p.rolling !== null && i > 0 && s.points[i - 1].rolling !== null && <line x1={x(i - 1)} x2={x(i)} y1={scale(s.points[i - 1].rolling!)} y2={scale(p.rolling)} stroke={colors[j % 8]} strokeDasharray="6 4" strokeWidth="2" />}</g>)}</g>)}
      <text x="55" y="245">{series[0]?.points[0]?.date}</text>
      <text x="745" y="245" textAnchor="end">{series[0]?.points.at(-1)?.date}</text>
    </svg>
    <div className="ex-legend">{series.map((s, j) =>
      <span key={s.location + s.metric}>
        <i style={{ background: colors[j % 8] }} />{s.name} · {s.unit}</span>)}</div>{rolling && <p className="ex-note">Nét đứt: trung bình trượt trên cửa sổ tháng liên tiếp đầy đủ.</p>}</>
}
export function Distribution({ series, histogram = true }: { series: Series[]; histogram?: boolean }) {
  const values = series.flatMap(s => [s.statistics.minimum, s.statistics.maximum]).filter((v): v is number => v !== null)
  if (!values.length) return <p className="ex-empty">Chưa có dữ liệu phân bố.</p>
  const lo = Math.min(...values), hi = Math.max(...values), x = (v: number) => 150 + (v - lo) / (hi - lo || 1) * 540
  return <>
    <svg viewBox={`0 0 790 ${series.length * 52 + 55}`} role="img" aria-label="Box Plot: min, P25, median, P75, max; thống kê giá trị tháng">
      {series.map((s, i) => {
        const st = s.statistics, y = 25 + i * 52; return <g key={s.location + s.metric}>
          <text x="140" y={y + 5} textAnchor="end">{s.name} (n={st.n})</text>{st.minimum !== null && <>
            <line x1={x(st.minimum)} x2={x(st.maximum!)} y1={y} y2={y} stroke={colors[i % 8]} />
            <rect x={x(st.p25!)} y={y - 10} width={Math.max(1, x(st.p75!) - x(st.p25!))} height="20" fill={colors[i % 8]} opacity=".25" />
            <line x1={x(st.median!)} x2={x(st.median!)} y1={y - 13} y2={y + 13} stroke={colors[i % 8]} strokeWidth="3" />
            <title>{s.name}: min {num(st.minimum)}, P25 {num(st.p25)}, median {num(st.median)}, P75 {num(st.p75)}, max {num(st.maximum)}</title>
          </>}</g>
      })}
      <text x="150" y={series.length * 52 + 35}>{num(lo)}</text>
      <text x="690" y={series.length * 52 + 35} textAnchor="end">{num(hi)} {series[0]?.unit}</text>
    </svg>
    <p className="ex-note">Hộp P25–P75; vạch giữa là median; hai đầu là min–max. Đây là phân bố các giá trị tháng.</p>
    {histogram && <div className="ex-histograms">{series.map(s =>
      <div key={s.location + s.metric}>
        <h3>{s.name} · n={s.statistics.n}</h3>
        <div className="ex-bars" role="img" aria-label={`Histogram ${s.name}`}>{s.histogram.map((b, i) =>
          <div key={i} title={`${num(b.min)} – ${num(b.max)} ${s.unit}: ${b.count} tháng`}>
            <span>{b.count}</span>
            <i style={{ height: Math.max(2, b.count / Math.max(...s.histogram.map(x => x.count), 1) * 100) }} />
            <small>{num(b.min)}</small>
          </div>)}</div>
      </div>)}</div>}</>
}
export function Seasonality({ series, coverage = false }: { series: Series[]; coverage?: boolean }) {
  return <>{series.map(s => {
    const years = [...new Set(s.points.map(p => p.date.slice(0, 4)))], valid = s.points.map(p => p.value).filter((v): v is number => v !== null), lo = Math.min(...valid), hi = Math.max(...valid); return <section key={s.location + s.metric} className="ex-season">
      <h3>{s.name} · {s.unit}</h3>
      <div className="ex-scroll">
        <table className="ex-heatmap">
          <caption>{coverage ? 'Khả dụng của giá trị tháng; không phải độ phủ mẫu giờ' : 'Năm × tháng · màu tăng dần theo giá trị; — là thiếu'}</caption>
          <thead>
            <tr>
              <th>Năm</th>{Array.from({ length: 12 }, (_, i) =>
                <th key={i}>T{i + 1}</th>)}</tr>
          </thead>
          <tbody>{years.map(year =>
            <tr key={year}>
              <th scope="row">{year}</th>{Array.from({ length: 12 }, (_, i) => { const p = s.points.find(p => p.date === `${year}-${String(i + 1).padStart(2, '0')}`), v = p?.value; return <td key={i} style={{ background: v == null ? '#edf1f0' : coverage ? '#d1ebe5' : `hsl(178 42% ${94 - (v - lo) / (hi - lo || 1) * 48}%)` }} title={`${year}-${i + 1}: ${num(v)} ${s.unit}`}>{v == null ? '—' : coverage ? 'Có' : num(v)}</td> })}</tr>)}</tbody>
        </table>
      </div>{!coverage && <Distribution histogram={false} series={s.seasonal.map(m => ({ ...s, name: `Tháng ${m.month}`, location: `${s.location}-${m.month}`, statistics: m }))} />}
      {!coverage && <div className="ex-scroll">
        <table>
          <caption>Thống kê theo tháng qua các năm</caption>
          <thead>
            <tr>
              <th>Tháng</th>
              <th>n / kỳ vọng</th>
              <th>Mean</th>
              <th>Median</th>
              <th>P25</th>
              <th>P75</th>
              <th>P90</th>
            </tr>
          </thead>
          <tbody>{s.seasonal.map(m =>
            <tr key={m.month}>
              <th>{m.month}</th>
              <td>{m.n} / {m.expected}</td>{[m.mean, m.median, m.p25, m.p75, m.p90].map((v, i) =>
                <td key={i}>{num(v)}</td>)}</tr>)}</tbody>
        </table>
      </div>}</section>
  })}</>
}
export function Scatter({ pair }: { pair: Correlation | undefined }) {
  if (!pair || !pair.pairs.length) return <p className="ex-empty">Chưa có cặp đồng thời để vẽ scatter.</p>
  const xs = pair.pairs.map(p => p.x), ys = pair.pairs.map(p => p.y), loX = Math.min(...xs), loY = Math.min(...ys), dx = Math.max(...xs) - loX || 1, dy = Math.max(...ys) - loY || 1
  return <svg viewBox="0 0 790 300" role="img" aria-label={`Scatter ${pair.x} và ${pair.y}, ${pair.n} cặp`}>
    <path d="M65 20V250H745" fill="none" stroke="#a4bcb6" />{pair.pairs.map(p =>
      <circle key={p.date} cx={65 + (p.x - loX) / dx * 660} cy={240 - (p.y - loY) / dy * 210} r="4" fill="#087f8c" opacity=".65">
        <title>{p.date}: {pair.x}={num(p.x)}, {pair.y}={num(p.y)}</title>
      </circle>)}<text x="65" y="275">{num(loX)}</text>
    <text x="725" y="275" textAnchor="end">{num(Math.max(...xs))}</text>
    <text x="30" y="40">{num(Math.max(...ys))}</text>
    <text x="30" y="245">{num(loY)}</text>
  </svg>
}
export function DifferenceMap({ series }: { series: Series[] }) {
  const [geo, setGeo] = useState<ProvinceFeatureCollection | null>(null), [error, setError] = useState(false)
  useEffect(() => { let active = true; loadVietnamProvinceMapData().then(x => { if (active) setGeo(x) }).catch(() => { if (active) setError(true) }); return () => { active = false } }, [])
  if (error) return <p role="alert">Không tải được ranh giới bản đồ. Xem bảng chênh lệch bên dưới.</p>
  if (!geo) return <p role="status">Đang tải ranh giới tỉnh…</p>
  const rows = new Map(series.map(s => [s.location, s])), max = Math.max(...series.map(s => Math.abs(s.comparison?.delta ?? 0)), 1)
  return <div className="ex-difference">
    <svg viewBox="0 0 420 470" role="img" aria-label="Bản đồ chênh lệch: xanh giảm, đỏ tăng, xám chưa đủ dữ liệu">{geo.features.map(f => {
      const s = rows.get(f.properties.parentProvinceCode ?? f.id), d = s?.comparison?.delta, path = f.geometry.coordinates.map(poly => poly.map(ring => ring.map(([lon, lat], i) => `${i ? 'L' : 'M'}${(lon - 101) * 24},${(24 - lat) * 28}`).join(' ') + 'Z').join(' ')).join(' '); return <path key={f.id} d={path} stroke="white" strokeWidth=".6" fill={d == null ? '#dce4e1' : d === 0 ? '#f4f4f0' : d > 0 ? `hsl(15 65% ${91 - Math.abs(d) / max * 42}%)` : `hsl(200 60% ${91 - Math.abs(d) / max * 42}%)`}>
        <title>{f.properties.name}: {d == null ? 'Chưa đủ dữ liệu' : `${num(d)} ${s?.unit}`}</title>
      </path>
    })}</svg>
    <div>
      <h3>Chênh lệch trung bình tháng</h3>
      <p>Thang màu đối xứng: −{num(max)} đến +{num(max)} {series[0]?.unit}.</p>
      <p>🔵 Giảm · 🔴 Tăng · Xám: chưa đủ dữ liệu hoặc ngoài phạm vi chọn.</p>
      <p>Chỉ tính khi cả hai kỳ đạt điều kiện độ phủ đã chọn.</p>
    </div>
  </div>
}

export function CorrelationMatrix({ result, onSelect }: { result: import('./types').Analysis; onSelect: (key: string) => void }) {
  return <div className="ex-scroll">{result.query.locations.map(location => {
    const local = result.series.filter(s => s.location === location); return <table key={location}>
      <caption>Ma trận Pearson · {local[0]?.name} · chọn ô để xem scatter và số cặp</caption>
      <thead>
        <tr>
          <th>Biến</th>{local.map(s =>
            <th key={s.metric}>{s.metric} ({s.unit})</th>)}</tr>
      </thead>
      <tbody>{local.map(a =>
        <tr key={a.metric}>
          <th>{a.metric}</th>{local.map(b => { const pair = result.correlations.find(p => p.location === location && ((p.x === a.metric && p.y === b.metric) || (p.y === a.metric && p.x === b.metric))); return <td key={b.metric}>{a.metric === b.metric ? (a.eligible && a.statistics.n >= result.query.min_pairs && a.statistics.std !== null && a.statistics.std > 0 ? '1' : '—') : <button disabled={!pair} title={pair ? `n=${pair.n}; ${pair.reason ?? 'Ghép cùng tỉnh và tháng'}` : 'Chưa có cặp'} onClick={() => pair && onSelect(`${pair.location}:${pair.x}:${pair.y}`)}>{num(pair?.pearson)}</button>}</td> })}</tr>)}</tbody>
    </table>
  })}</div>
}
