import { AccountBar } from '../../auth/AccountBar'
import { InitialPageLoading } from '../../components/ui/PageLoading'
import { useState } from 'react'
import { AdminNavigation } from './AdminNavigation'
import { Button } from '../../components/ui/Button'
import { DataState } from '../../components/ui/DataState'
import { KpiCard } from '../../features/dashboard/components/KpiCard'
import { AnalyticsTabs } from '../../features/dashboard/components/AnalyticsTabs'
import { HorizontalBarChart } from '../../features/analytics/HorizontalBarChart'
import { useEmissions, type EmissionCatalog, type EmissionOverview, type EmissionPeriod, type EmissionPollutant } from '../../features/emissions/api'
import { EmissionTrend } from '../../features/emissions/EmissionTrend'
import { EmissionSourcesPanel } from '../../features/emissions/EmissionSourcesPanel'
import { EMISSION_POLLUTANTS, emissionNumber, emissionSectorLabel, emissionSubsectorLabel, emissionUnit } from '../../features/emissions/presentation'

function Overview({ catalog, pollutant }: { catalog: EmissionCatalog; pollutant: EmissionPollutant }) {
  const [periodType, setPeriodType] = useState<EmissionPeriod>('month')
  const [selectedYear, setYear] = useState<number>()
  const [sector, setSector] = useState('')
  const available = catalog.periods.filter(row => row.pollutant === pollutant && row.period_type === periodType)
  const years = [...new Set(available.map(row => row.year))].sort((a, b) => b - a)
  const year = selectedYear && years.includes(selectedYear) ? selectedYear : years[0]
  const params = new URLSearchParams({ release_id: catalog.release_id, pollutant, period_type: periodType, year: String(year) })
  if (sector) params.set('sector', sector)
  const { data, loading, error, retry } = useEmissions<EmissionOverview>(year ? `overview?${params}` : null)
  const unit = emissionUnit(data?.unit, pollutant)
  const gas = EMISSION_POLLUTANTS[pollutant]
  const comparison = data?.change_percent
  return <div className="grid gap-4">
    <div className="flex flex-wrap items-end gap-4 rounded-card border border-border bg-surface p-4">
      <label className="grid gap-1.5 text-xs font-medium text-secondary">Kỳ tổng hợp<select aria-label="Kỳ tổng hợp" className="filter-select" value={periodType} onChange={event => { setPeriodType(event.target.value as EmissionPeriod); setYear(undefined); setSector('') }}><option value="month">Theo tháng</option><option value="year">Theo năm</option></select></label>
      <label className="grid gap-1.5 text-xs font-medium text-secondary">Năm tổng hợp<select aria-label="Năm tổng hợp" className="filter-select" value={year ?? ''} onChange={event => setYear(Number(event.target.value))}>{years.map(value => <option key={value}>{value}</option>)}</select></label>
      <p className="text-xs text-muted">Phạm vi: Việt Nam · {periodType === 'year' ? `Số liệu năm gốc ${Math.min(...years)}–${Math.max(...years)}; chọn “Theo tháng” để xem các năm mới hơn.` : 'Các kỳ theo dữ liệu nguồn, độc lập với bộ lọc chất lượng không khí.'}</p>
    </div>
    {error && <p role="alert" className="text-sm text-danger">{error} <Button onClick={retry}>Thử lại</Button></p>}
    <DataState loading={loading} isEmpty={!year || Boolean(data && data.total == null)} emptyMessage="Chưa có số liệu tổng hợp cho lựa chọn này.">
      {data && <>
        <section className="grid grid-cols-4 gap-3 max-lg:grid-cols-2 max-sm:grid-cols-1" aria-label="Tổng quan phát thải">
          <KpiCard icon="emission" tone="yellow" label={`Tổng ${gas} trong các kỳ có dữ liệu`} value={emissionNumber(data.total)} detail={`${year} · ${unit}`} />
          <KpiCard label="So với cùng kỳ năm trước" value={comparison == null ? 'Chưa đủ dữ liệu' : `${comparison > 0 ? '+' : ''}${comparison.toFixed(1)}%`} detail={data.partial ? 'Số liệu chưa đủ kỳ để so sánh' : periodType === 'month' ? `Cùng ${data.periods} tháng có dữ liệu của năm ${year - 1}` : `So với năm ${year - 1}`} />
          <KpiCard icon="layers" label="Kỳ đã có dữ liệu" value={`${data.periods}/${data.expected_periods} ${periodType === 'month' ? 'tháng' : 'năm'}`} detail={data.partial || data.periods < data.expected_periods ? 'Chưa đại diện cho toàn bộ năm' : 'Đủ các kỳ trong năm'} />
          <KpiCard label="Ngành có giá trị cao nhất" value={data.sectors[0] ? emissionSectorLabel(data.sectors[0].sector) : 'Chưa có dữ liệu'} detail={data.sectors[0] ? `${emissionNumber(data.sectors[0].quantity)} · ${unit}` : 'Theo các ngành được cung cấp'} />
        </section>
        <div className="grid min-w-0 grid-cols-2 items-start gap-4 max-lg:grid-cols-1">
          <EmissionTrend data={data} />
          <HorizontalBarChart compact eyebrow={`Các ngành · năm ${year}`} title={`Cơ cấu phát thải ${gas} theo ngành`} description="Mỗi ngành chỉ được tính ở cấp tổng hợp ngành. Chọn ngành để xem các phân ngành bên dưới." points={data.sectors.map(row => ({ id: row.sector, label: emissionSectorLabel(row.sector), value: row.quantity }))} unit={unit} fileName={`phat-thai-nganh-${pollutant}-${year}`} selectedId={sector} onSelect={point => setSector(current => current === point.id ? '' : point.id)} />
        </div>
        <section className="grid gap-3 rounded-card border border-border bg-surface p-4">
          <div className="flex flex-wrap items-end justify-between gap-3"><div><h2 className="font-semibold text-heading">Khám phá phân ngành</h2><p className="mt-1 text-xs text-muted">Chọn một ngành trên biểu đồ hoặc trong danh sách để xem chi tiết. Tổng quốc gia phía trên giữ nguyên phạm vi.</p></div><label className="grid min-w-0 gap-1.5 text-xs font-medium text-secondary">Ngành phân tích<select aria-label="Ngành phân tích" className="filter-select max-w-full" value={sector} onChange={event => setSector(event.target.value)}><option value="">Chọn ngành</option>{data.sectors.map(row => <option key={row.sector} value={row.sector}>{emissionSectorLabel(row.sector)}</option>)}</select></label></div>
          {sector && <HorizontalBarChart compact eyebrow={emissionSectorLabel(sector)} title="Phát thải theo phân ngành" description="Các phân ngành được trình bày riêng, không cộng với số liệu ngành hoặc tổng quốc gia." points={data.subsectors.map(row => ({ id: row.subsector, label: emissionSubsectorLabel(row.subsector), value: row.quantity }))} unit={unit} fileName={`phat-thai-phan-nganh-${pollutant}-${sector}-${year}`} />}
        </section>
      </>}
    </DataState>
  </div>
}

export default function AdminEmissions() {
  const catalog = useEmissions<EmissionCatalog>('catalog')
  const [pollutant, setPollutant] = useState<EmissionPollutant>('co2')
  const [tab, setTab] = useState('overview')
  return <main className="mx-auto w-full max-w-[1800px] px-8 pt-6 pb-8 wrap-anywhere max-md:px-4 max-md:pt-4">
    <InitialPageLoading loading={catalog.loading} />
    <header className="mb-4 flex flex-wrap items-center justify-between gap-3"><div><p className="text-[.7rem] font-semibold tracking-wider text-accent">QUẢN TRỊ · VIỆT NAM</p><h1 className="mt-1 text-xl font-semibold tracking-tight text-heading">Phân tích phát thải</h1></div><div className="flex items-center gap-3"><span className="rounded-full border border-accent-border bg-accent-soft px-3 py-1.5 text-xs text-accent">Nguồn: Climate TRACE</span><AccountBar /></div></header>
    <AdminNavigation active="emissions" />
    {catalog.error && <p role="alert" className="mb-4 text-sm text-danger">{catalog.error} <Button onClick={catalog.retry}>Thử lại</Button></p>}
    <DataState loading={catalog.loading} isEmpty={Boolean(catalog.data && !catalog.data.periods.length)} emptyMessage="Chưa có dữ liệu phát thải được công bố.">
      {catalog.data && <>
        <div className="flex flex-wrap items-center justify-between gap-3"><label className="grid w-48 max-w-full gap-1.5 text-xs font-medium text-secondary">Chất phát thải<select aria-label="Chất phát thải" className="filter-select" value={pollutant} onChange={event => setPollutant(event.target.value as EmissionPollutant)}>{([...new Set(catalog.data.periods.map(row => row.pollutant))]).map(value => <option key={value} value={value}>{EMISSION_POLLUTANTS[value]}</option>)}</select></label></div>
        <p className="mt-4 rounded-xl border border-highlight-border bg-highlight-soft p-3 text-xs leading-relaxed text-secondary">Climate TRACE công bố lượng phát thải theo tấn hệ mét. Nhãn “tham chiếu” cho biết file CSV đang dùng chưa ghi phiên bản nguồn và chưa khai báo đơn vị, nên đơn vị này chưa được xác minh trong Lakehouse. Số liệu phát thải khác với nồng độ không khí và AQI.</p>
        <AnalyticsTabs tabs={[{ id: 'overview', label: 'Tổng quan và ngành' }, { id: 'sources', label: 'Nguồn phát thải' }]} value={tab} onChange={setTab}>
          {tab === 'overview' ? <Overview key={pollutant} catalog={catalog.data} pollutant={pollutant} /> : <EmissionSourcesPanel key={pollutant} catalog={catalog.data} pollutant={pollutant} />}
        </AnalyticsTabs>
      </>}
    </DataState>
  </main>
}
