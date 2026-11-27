import { useState } from 'react'

type Day = { date: string; evaluated: number; exceeded: number }
type TimelineBucket = { start: string; summary: string; evaluated: number; exceeded: number }
export type Period = '1h' | '8h' | '24h'
type Area = { code: string; name: string; evaluated: number; exceeded: number }
type Peak = { location_id: string; start: string; end: string; location_name: string; concentration: string; limit: string; amount: string; percentage: string }
type Episode = { location: string; start: string; end: string; windows: number; peak: Peak }
export type RegulatoryAnalysis = {
  period: Period
  data_basis: 'cams_assumed' | 'verified'
  limits: { limit: string }[]
  evaluated: number
  exceeded: number | null
  days_with_exceedance: number | null
  episode_count: number | null
  peak: Peak | null
  timeline: Day[]
  areas: Area[]
  episodes: Episode[]
  page_size: number
}

const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const fmt = (value: number | string) => number.format(Number(value))
const localDay = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short' })
const localHour = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short', timeStyle: 'short' })
const periodUnit: Record<Period, string> = { '1h': 'giờ', '8h': 'cửa sổ 8 giờ', '24h': 'ngày' }
function intervalLabel(value: string, period: Period, inclusiveEnd = false) {
  const time = Date.parse(value)
  return period === '24h' ? localDay.format(time - (inclusiveEnd ? 1000 : 0)) : localHour.format(time)
}
const dateLabel = (value: string, includeYear = false) =>
  `${value.slice(8, 10)}/${value.slice(5, 7)}${includeYear ? `/${value.slice(0, 4)}` : ''}`
const box = 'min-w-0 rounded-xl border border-border bg-surface p-4 sm:p-5'
const button = 'min-h-10 rounded-lg border border-border px-3 text-sm font-medium text-accent hover:bg-accent-soft disabled:opacity-50'

function Timeline({ days, dayUnit }: { days: Day[]; dayUnit: string }) {
  const [selected, setSelected] = useState<number | null>(null)
  const stride = days.length > 35 ? (days.length > 245 ? 14 : 7) : 1
  const buckets: TimelineBucket[] = []
  for (let i = 0; i < days.length; i += stride) {
    const chunk = days.slice(i, i + stride)
    const start = chunk[0].date
    const end = chunk[chunk.length - 1].date
    buckets.push({
      start,
      summary: start === end ? dateLabel(start, true) : `${dateLabel(start, true)} – ${dateLabel(end, true)}`,
      evaluated: chunk.reduce((sum, day) => sum + day.evaluated, 0),
      exceeded: chunk.reduce((sum, day) => sum + day.exceeded, 0),
    })
  }
  const max = Math.max(1, ...buckets.map(bucket => bucket.exceeded))
  const active = selected === null ? null : buckets[selected]
  const describe = (bucket: TimelineBucket) => bucket.evaluated
    ? `${fmt(bucket.exceeded)}/${fmt(bucket.evaluated)} ${dayUnit} vượt`
    : 'Chưa có dữ liệu'
  return <section className={box} aria-labelledby="model-timeline">
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <h2 id="model-timeline" className="font-semibold">Thời điểm vượt ngưỡng</h2>
      <span className="text-sm text-muted">{dayUnit} vượt{stride > 1 && ` · nhóm ${stride} ngày`}</span>
    </div>
    <div className="mt-5 flex gap-2">
      <div className="flex h-40 shrink-0 flex-col justify-between text-right text-xs tabular-nums text-muted" aria-hidden="true">
        <span>{fmt(max)}</span><span>0</span>
      </div>
      <div className="min-w-0 flex-1 overflow-x-auto">
        <div style={{ minWidth: buckets.length * 24 }}>
          <div className="flex h-40 items-end gap-0.5 border-y border-border bg-surface-subtle/50 px-0.5 sm:gap-1">
            {buckets.map((bucket, index) => <button key={bucket.start} type="button"
              className="flex h-full min-w-0 flex-1 items-end justify-center rounded-sm px-0.5 hover:bg-accent-soft focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent aria-pressed:bg-accent-soft"
              title={`${bucket.summary} · ${describe(bucket)}`} aria-label={`${bucket.summary} · ${describe(bucket)}`}
              aria-pressed={selected === index} onClick={() => setSelected(index)}>
              <span aria-hidden="true"
                className={`w-full max-w-12 rounded-t-sm ${bucket.exceeded ? 'bg-accent' : bucket.evaluated ? 'bg-accent-border' : 'border-t-2 border-dashed border-muted'}`}
                style={{ height: bucket.exceeded ? `${100 * bucket.exceeded / max}%` : '3px' }} />
            </button>)}
          </div>
          <div className="flex justify-between pt-2 text-xs tabular-nums text-muted" aria-hidden="true">
            <span>{dateLabel(days[0].date)}</span>
            {days.length > 1 && <span>{dateLabel(days[days.length - 1].date)}</span>}
          </div>
        </div>
      </div>
    </div>
    <p className="mt-3 min-h-5 text-sm text-muted" aria-live="polite">
      {active ? <><strong className="text-heading">{active.summary}</strong> · {describe(active)}</> : 'Chọn một cột để xem số liệu của kỳ.'}
    </p>
  </section>
}

function Ranking({ areas, unit, onProvince }: { areas: Area[]; unit: string; onProvince: (code: string) => void }) {
  const [expanded, setExpanded] = useState(false)
  return <section className={box} aria-labelledby="model-ranking">
    <h2 id="model-ranking" className="font-semibold">Khu vực vượt thường xuyên</h2>
    {areas.length ? <>
      <p className="mt-1 text-sm text-muted">Xếp theo số {unit} vượt</p>
      <ol className={`mt-4 space-y-3 ${expanded ? 'max-h-96 overflow-y-auto pr-2' : ''}`}>
        {(expanded ? areas : areas.slice(0, 6)).map(area => <li key={area.code}>
          <div className="flex items-baseline justify-between gap-2 text-sm">
            <button type="button" className="min-w-0 text-left font-medium text-accent hover:underline"
              onClick={() => onProvince(area.code)} aria-label={`Lọc theo ${area.name}`}>{area.name}</button>
            <span className="shrink-0 tabular-nums text-muted"><strong className="text-heading">{area.exceeded}</strong>/{area.evaluated} {unit} · {fmt(100 * area.exceeded / area.evaluated)}%</span>
          </div>
          <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-subtle" aria-hidden="true">
            <div className="h-full rounded-full bg-accent" style={{ width: `${100 * area.exceeded / areas[0].exceeded}%` }} />
          </div>
        </li>)}
      </ol>
      {areas.length > 6 && <button type="button" className="mt-4 text-sm font-medium text-accent underline underline-offset-4"
        aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? 'Thu gọn' : `Xem cả ${areas.length} khu vực`}</button>}
    </> : <p className="mt-3 text-sm text-muted">Chưa ghi nhận khu vực vượt ngưỡng.</p>}
  </section>
}

type Props = {
  data: RegulatoryAnalysis
  offset: number
  paging: boolean
  start: string
  end: string
  pollutant: string
  province?: string
  onProvince: (code: string) => void
  onPage: (offset: number) => void
}

export function RegulatoryResults({ data, offset, paging, start, end, pollutant, province, onProvince, onPage }: Props) {
  const { period, peak } = data
  const modeled = data.data_basis === 'cams_assumed'
  const locationLabel = modeled ? 'Khu vực mô hình' : 'Điểm quan trắc'
  const unit = periodUnit[period]
  const reportedUnit = `lượt ${unit}`
  const scope = <p className="text-sm text-muted" aria-label="Phạm vi kết quả">
    <strong className="text-heading">{pollutant} · {province ?? 'Tất cả tỉnh, thành'}</strong>
    {' · '}{dateLabel(start, true)} – {dateLabel(end, true)}
    {' · '}Giới hạn {data.limits.map(rule => fmt(rule.limit)).join(' / ')} µg/Nm³
  </p>
  if (!data.evaluated) return <section className={box}>
    {scope}
    <h2 className="mt-3 font-semibold">Chưa đủ dữ liệu để đánh giá</h2>
    <p role="status" className="mt-1 text-sm text-muted">{modeled
      ? 'Bản công bố CAMS chưa có kỳ nào đủ mẫu theo giờ cho chất và phạm vi này.'
      : 'Bản công bố hiện không có kỳ nào đủ giờ quan trắc đã xác minh với đơn vị µg/Nm³ trong phạm vi này.'}</p>
  </section>

  const cards = [
    { label: period === '8h' ? 'Lượt cửa sổ 8 giờ vượt' : 'Số đợt vượt',
      value: fmt((period === '8h' ? data.exceeded : data.episode_count) ?? 0),
      detail: period === '8h' ? 'Các cửa sổ có thể chồng lấp' : `Các ${unit} vượt liên tiếp tại cùng một điểm` },
    { label: period === '8h' ? 'Lượt ngày có cửa sổ vượt' : `Lượt ${unit} vượt`,
      value: fmt((period === '8h' ? data.days_with_exceedance : data.exceeded) ?? 0),
      detail: period === '8h' ? 'Mỗi điểm có vượt được tính một lần mỗi ngày' : `Trên ${fmt(data.evaluated)} ${reportedUnit} đủ điều kiện` },
    { label: 'Tỷ lệ vượt', value: `${fmt(100 * (data.exceeded ?? 0) / data.evaluated)}%`, detail: `Tính trên ${reportedUnit} đủ điều kiện` },
    { label: 'Mức vượt cao nhất', value: peak ? `+${fmt(peak.percentage)}%` : '—',
      detail: peak ? `+${fmt(peak.amount)} µg/Nm³ · ${peak.location_name}, ${intervalLabel(peak.start, period)}`
        : 'Không ghi nhận vượt ngưỡng' },
  ]
  const total = data.episode_count ?? 0
  return <div className="space-y-5">
    {scope}
    <dl className="grid grid-cols-2 gap-2 sm:gap-3 xl:grid-cols-4">
      {cards.map(card => <div className="min-w-0 rounded-xl border border-border bg-surface p-3 sm:p-5" key={card.label}>
        <dt className="text-sm font-medium text-muted">{card.label}</dt>
        <dd className="mt-1 break-words text-2xl font-semibold tracking-tight text-heading tabular-nums sm:text-3xl">{card.value}</dd>
        <dd className="mt-1 text-sm text-muted">{card.detail}</dd>
      </div>)}
    </dl>
    <div className={`grid gap-4 ${province ? '' : 'lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]'}`}>
      <Timeline days={data.timeline} dayUnit={reportedUnit} />
      {!province && <Ranking areas={data.areas} unit={unit} onProvince={onProvince} />}
    </div>
    <section className={box} aria-labelledby="model-events" aria-busy={paging}>
      <h2 id="model-events" className="font-semibold">{period === '8h' ? 'Cửa sổ 8 giờ vượt ngưỡng' : 'Các đợt vượt ngưỡng'}</h2>
      {data.episodes.length ? <>
        <div className="mt-3 overflow-x-auto">
          <table className="data-table w-full min-w-[620px] text-left text-sm tabular-nums">
            <thead className="border-b border-border text-muted">
              <tr>{[locationLabel, 'Bắt đầu', period === '24h' ? 'Ngày cuối' : 'Kết thúc', ...(period === '8h' ? [] : [`Số ${unit}`]), 'Nồng độ', 'Giới hạn', 'Kỳ có mức vượt cao nhất'].map(label => <th key={label} scope="col" className="px-2 py-2 font-medium">{label}</th>)}</tr>
            </thead>
            <tbody>{data.episodes.map(event => <tr key={`${event.peak.location_name}/${event.start}/${event.peak.location_id}`}>
              <th scope="row" className="px-2 py-2.5 font-medium">{event.location}</th>
              <td className="px-2 py-2.5">{intervalLabel(event.start, period)}</td>
              <td className="px-2 py-2.5">{intervalLabel(event.end, period, true)}</td>
              {period !== '8h' && <td className="px-2 py-2.5">{event.windows}</td>}
              <td className="px-2 py-2.5">{fmt(event.peak.concentration)} µg/Nm³</td>
              <td className="px-2 py-2.5">{fmt(event.peak.limit)} µg/Nm³</td>
              <td className="px-2 py-2.5">{intervalLabel(event.peak.start, period)}</td>
            </tr>)}</tbody>
          </table>
        </div>
        {total > data.page_size && <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm">
          <span className="text-muted" aria-live="polite">{fmt(offset + 1)}–{fmt(offset + data.episodes.length)} / {fmt(total)} {period === '8h' ? 'cửa sổ' : 'đợt'}</span>
          <div className="flex gap-2">
            <button type="button" className={button} disabled={paging || !offset} onClick={() => onPage(Math.max(0, offset - data.page_size))}>Trang trước</button>
            <button type="button" className={button} disabled={paging || offset + data.page_size >= total}
              onClick={() => onPage(offset + data.page_size)}>Trang sau</button>
          </div>
        </div>}
      </> : <p className="mt-3 text-sm text-muted">Không ghi nhận vượt ngưỡng trong kỳ.</p>}
    </section>
    <details className="text-sm text-muted">
      <summary className="cursor-pointer font-medium text-accent">Cách tính</summary>
      <p className="mt-2 max-w-prose">Một kỳ vượt khi trung bình số học lớn hơn giới hạn áp dụng. Mỗi kỳ tại mỗi {locationLabel.toLowerCase()} được tính một lượt. Phân tích yêu cầu đủ các giờ hợp lệ trong kỳ và dùng giờ Việt Nam.
        {period === '8h' && ' Cửa sổ trượt từng giờ, được gán vào ngày của giờ cuối cùng.'}</p>
    </details>
  </div>
}
