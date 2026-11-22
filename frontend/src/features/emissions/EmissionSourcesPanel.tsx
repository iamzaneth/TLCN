import { useState } from 'react'
import { Button } from '../../components/ui/Button'
import { DataState } from '../../components/ui/DataState'
import { ExportActions } from '../../components/ui/ExportActions'
import { KpiCard } from '../dashboard/components/KpiCard'
import { useEmissions, type EmissionCatalog, type EmissionPollutant, type EmissionSources, type EmissionSourceType } from './api'
import { EMISSION_POLLUTANTS, emissionNumber, emissionSectorLabel, emissionSubsectorLabel, emissionUnit, sourceName } from './presentation'

const provinceStatus = (status: string) => ({ assigned: 'Đã xác minh theo tọa độ', valid: 'Đã xác minh theo tọa độ', aggregate: 'Vùng tổng hợp chưa xác định tỉnh', historical_position_unavailable: 'Năm trước 2026 không có tọa độ nguồn', invalid_coordinates: 'Tọa độ thiếu hoặc không hợp lệ', out_of_coverage: 'Tọa độ ngoài ranh giới tỉnh', ambiguous: 'Tọa độ thuộc nhiều tỉnh', boundary_unavailable: 'Chưa tải được ranh giới tỉnh' } as Record<string, string>)[status] ?? 'Chưa xác minh được tỉnh'

export function EmissionSourcesPanel({ catalog, pollutant }: { catalog: EmissionCatalog; pollutant: EmissionPollutant }) {
  const [sourceType, setSourceType] = useState<EmissionSourceType>('point-source')
  const [selectedYear, setYear] = useState<number>()
  const [sector, setSector] = useState('')
  const [search, setSearch] = useState('')
  const [draftSearch, setDraftSearch] = useState('')
  const [page, setPage] = useState(0)
  const years = [...new Set(catalog.source_options.filter(row => row.pollutant === pollutant && row.source_type === sourceType).map(row => row.year))].sort((a, b) => b - a)
  const year = selectedYear && years.includes(selectedYear) ? selectedYear : years[0]
  const params = new URLSearchParams({ release_id: catalog.release_id, pollutant, year: String(year), source_type: sourceType, page: String(page), page_size: '25' })
  if (sector) params.set('sector', sector)
  if (search) params.set('search', search)
  const { data, loading, error, retry } = useEmissions<EmissionSources>(year ? `sources?${params}` : null)
  const regional = sourceType === 'gadm-aggregation'
  const unit = emissionUnit(data?.unit, pollutant)
  const pages = Math.ceil((data?.records ?? 0) / 25)
  return <div className="grid gap-4">
    <div className="rounded-card border border-border bg-surface p-4">
      <div className="flex flex-wrap gap-4">
        <label className="grid gap-1.5 text-xs font-medium text-secondary">Loại nguồn<select aria-label="Loại nguồn" className="filter-select" value={sourceType} onChange={event => { setSourceType(event.target.value as EmissionSourceType); setYear(undefined); setPage(0) }}><option value="point-source">Nguồn tại địa điểm cụ thể</option><option value="gadm-aggregation">Vùng tổng hợp</option></select></label>
        <label className="grid gap-1.5 text-xs font-medium text-secondary">Năm nguồn<select aria-label="Năm nguồn" className="filter-select" value={year ?? ''} onChange={event => { setYear(Number(event.target.value)); setPage(0) }}>{years.map(value => <option key={value}>{value}</option>)}</select></label>
        <label className="grid min-w-0 gap-1.5 text-xs font-medium text-secondary">Ngành nguồn<select aria-label="Ngành nguồn" className="filter-select max-w-full" value={sector} onChange={event => { setSector(event.target.value); setPage(0) }}><option value="">Tất cả các ngành</option>{catalog.sectors.map(value => <option key={value} value={value}>{emissionSectorLabel(value)}</option>)}</select></label>
        <form className="flex min-w-0 flex-wrap items-end gap-2" onSubmit={event => { event.preventDefault(); setSearch(draftSearch.trim()); setPage(0) }}><label className="grid min-w-0 gap-1.5 text-xs font-medium text-secondary">Tìm mã nguồn<input aria-label="Tìm mã nguồn" className="filter-select min-w-0 max-w-full" value={draftSearch} maxLength={100} placeholder="Nhập mã nguồn" onChange={event => setDraftSearch(event.target.value)} /></label><Button type="submit">Tìm</Button>{search && <Button onClick={() => { setSearch(''); setDraftSearch(''); setPage(0) }}>Xóa tìm kiếm</Button>}</form>
      </div>
    </div>
    {error && <p role="alert" className="text-sm text-danger">{error} <Button onClick={retry}>Thử lại</Button></p>}
    <DataState loading={loading} isEmpty={!year || Boolean(data && !data.records)} emptyMessage="Không có nguồn phù hợp. Hãy đổi ngành, loại nguồn hoặc mã tìm kiếm.">
      {data && <>
        <section className="grid grid-cols-3 gap-3 max-md:grid-cols-1" aria-label="Tổng quan nhóm nguồn">
          <KpiCard icon="emission" label={regional ? 'Vùng tổng hợp phù hợp' : 'Nguồn phù hợp'} value={data.records.toLocaleString('vi-VN')} detail={`${EMISSION_POLLUTANTS[pollutant]} · năm ${year}`} />
          <KpiCard label="Giá trị lớn nhất trong nhóm" value={emissionNumber(data.maximum)} detail={unit} />
          <KpiCard icon="layers" label="Bản ghi chưa đủ kỳ" value={data.partial_records.toLocaleString('vi-VN')} detail="Chưa được diễn giải thành số liệu cả năm" />
        </section>
        <section className="min-w-0 overflow-hidden rounded-card border border-border bg-surface shadow-card" aria-label="Danh sách nguồn phát thải">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border p-4"><div><h2 className="font-semibold text-heading">{regional ? 'Các vùng tổng hợp' : 'Các nguồn phát thải'}</h2><p className="mt-1 text-xs text-muted">Sắp xếp theo giá trị giảm dần · {unit}. Xuất CSV gồm các dòng trên trang hiện tại.</p></div><ExportActions fileName={`nguon-phat-thai-${pollutant}-${year}-trang-${page + 1}`} csvRows={data.rows.map(row => ({ 'Nguồn': sourceName(row.source_id, regional, row.subsector, row.province_name), 'Tỉnh': row.province_name ?? '', 'Mã tỉnh': row.province_code ?? '', 'Trạng thái tỉnh': provinceStatus(row.province_status), 'Phiên bản ranh giới': row.boundary_version ?? '', 'Loại nguồn': regional ? 'Vùng tổng hợp' : 'Nguồn tại địa điểm cụ thể', 'Năm': year, 'Chất': EMISSION_POLLUTANTS[pollutant], 'Ngành': emissionSectorLabel(row.sector), 'Phân ngành': emissionSubsectorLabel(row.subsector), 'Giá trị': row.quantity, 'Đơn vị': unit, 'Trạng thái': row.period_status === 'actual' ? 'Đã báo cáo' : 'Chưa đủ kỳ', 'Vĩ độ': row.latitude, 'Kinh độ': row.longitude }))} /></div>
          <p className="border-b border-border bg-surface-subtle px-4 py-2 text-xs text-muted sm:hidden">Vuốt ngang để xem giá trị và thông tin nguồn.</p>
          <div className="overflow-auto" tabIndex={0} role="region" aria-label="Bảng nguồn phát thải"><table className="data-table w-full min-w-[700px] text-left text-xs"><thead><tr>{['Nguồn', 'Ngành / phân ngành', `Giá trị (${unit})`, 'Thông tin'].map(label => <th key={label} className="border-b border-border bg-surface-subtle p-3">{label}</th>)}</tr></thead><tbody>{data.rows.map(row => <tr key={row.source_id} className="border-b border-border last:border-0 hover:bg-surface-subtle"><td className="p-3 font-medium text-heading">{sourceName(row.source_id, regional, row.subsector, row.province_name)}</td><td className="p-3"><p>{emissionSectorLabel(row.sector)}</p><p className="mt-1 text-muted">{emissionSubsectorLabel(row.subsector)}</p></td><td className="p-3 text-left font-semibold tabular-nums">{emissionNumber(row.quantity)} <span className="font-normal text-muted">{emissionUnit(row.unit ?? data.unit, pollutant)}</span></td><td className="p-3"><details><summary className="cursor-pointer text-accent">Chi tiết</summary><p className="mt-2 text-muted">{row.period_status === 'actual' ? 'Đã báo cáo' : 'Chưa đủ kỳ'}</p><p className="mt-1 text-muted">{provinceStatus(row.province_status)}</p>{!regional && <p className="mt-1 text-muted">Vị trí: {row.latitude?.toFixed(5) ?? '—'}, {row.longitude?.toFixed(5) ?? '—'}</p>}</details></td></tr>)}</tbody></table></div>
          <div className="flex flex-wrap items-center justify-between gap-3 p-4 text-xs text-muted"><span>{(page * 25 + 1).toLocaleString('vi-VN')}–{Math.min((page + 1) * 25, data.records).toLocaleString('vi-VN')} / {data.records.toLocaleString('vi-VN')} · Trang {page + 1}/{Math.max(1, pages)}</span><div className="flex gap-2"><Button disabled={page === 0 || loading} onClick={() => setPage(value => value - 1)}>Trang trước</Button><Button disabled={page + 1 >= pages || loading} onClick={() => setPage(value => value + 1)}>Trang sau</Button></div></div>
        </section>
      </>}
    </DataState>
  </div>
}
