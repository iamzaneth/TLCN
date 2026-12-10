import { DataTable, TableRegion } from '../../components/ui/DataTable'
import { Panel } from '../../components/ui/Workspace'
import { LiveCoverage } from './LiveCoverage'
import { RelativeTime, SourceAge } from './SourceAge'
import { verificationLabels } from './errors'
import { locationLabel, proxyCityLabel } from './locationLabels'
import { displayValue, hasGeographicIssue, localTime, sourceLabels, spatialStatusLabel } from './model'
import type { LiveLocation, LiveState } from './types'

export function ProviderOperations({ state, codes }: { state: LiveState; codes: ReadonlySet<string> }) {
  return <Panel className="provider-operations" aria-label="Chẩn đoán vận hành">
    <h2>Thu thập và độ phủ theo nguồn</h2>
    {!state.summary && <p className="text-sm text-muted" role="status">{state.loading ? 'Đang tải trạng thái các nguồn…' : 'Chưa có trạng thái thu thập.'}</p>}
    <div className="provider-rows">
      {state.summary?.providers.map(provider => {
        const latest = state.providers?.find(item => item.source === provider.source)
        const counts = [
          ['Cấu hình', provider.configured], ['Có AQI hợp lệ', provider.available], ['Mới', provider.fresh],
          ['Cũ', provider.stale], ['Chưa có', provider.unavailable], ['Hợp lệ một phần', provider.partially_valid],
          ['Không hợp lệ', provider.invalid], ['Sai lệch địa lý', state.locations.filter(item => item.source === provider.source && hasGeographicIssue(item)).length],
        ] as const
        return <section key={provider.source} className="provider-row">
          <div>
            <h3>{sourceLabels[provider.source]}</h3>
            <p className="provider-state" data-status={latest?.status ?? 'unknown'}>{latest?.status === 'available' ? 'Đang phục vụ' : latest?.status === 'partial' ? 'Chưa đủ dữ liệu' : latest?.status === 'unavailable' ? 'Chưa khả dụng' : 'Chưa xác minh'}</p>
          </div>
          <dl>{counts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value ?? '—'}</dd></div>)}</dl>
          <details className="provider-collector"><summary>Trạng thái thu thập</summary>
            <p>Cron: {provider.scheduler_status === 'failed' ? 'SQL lỗi' : provider.scheduler_status === 'healthy' ? 'SQL đã thực thi' : 'Chưa xác minh'}</p>
            <p>Lượt mới nhất: {provider.latest_run_status ?? 'Không có'} · thành công {provider.successful_records ?? '—'}/{provider.expected_records ?? '—'}</p>
            <p>Kết thúc hợp lệ: <RelativeTime timestamp={provider.latest_successful_collection_utc} /> ({localTime(provider.latest_successful_collection_utc)})</p>
          </details>
          {latest && latest.status !== 'available' && <p className="provider-issues">
            {latest.latest_run_status === 'failed' && 'Lượt thu thập mới nhất thất bại; đang giữ lần đọc hợp lệ trước. '}
            {latest.issues.map(code => verificationLabels[code] ?? 'Chưa xác minh được dữ liệu').join(' · ')}
          </p>}
        </section>
      })}
    </div>
    <LiveCoverage locations={state.locations} codes={codes} />
    {state.cache && <details className="provider-cache">
      <summary>Trạng thái bộ nhớ Live</summary>
      <ul>{Object.entries(state.cache).map(([source, cache]) => <li key={source}>
        {sourceLabels[source as keyof typeof sourceLabels]} · {cache.state} · {cache.locations} địa điểm · xác minh {cache.cache_age_seconds ?? '—'} giây trước
        {cache.persisted && ' · đã lưu trên máy chủ'}{cache.error_code && ` · ${verificationLabels[cache.error_code] ?? 'Chưa kết nối được nguồn'}`}
      </li>)}</ul>
    </details>}
  </Panel>
}

export function LocationDiagnostics({ locations, selected, onSelect, sort, onSort }: {
  locations: LiveLocation[]; selected: string | null; onSelect: (id: string) => void; sort: string; onSort: (sort: string) => void
}) {
  return <Panel className="location-diagnostics">
    <div className="location-diagnostics-header">
      <h2>Địa điểm &amp; chẩn đoán vị trí</h2>
      <label>Sắp xếp<select className="ui-control" value={sort} onChange={event => onSort(event.target.value)}>
        <option value="name">Tên địa điểm</option><option value="aqi">AQI trong từng nguồn</option>
      </select></label>
    </div>
    <TableRegion className="max-h-[420px]" label="Địa điểm và chẩn đoán vị trí">
      <DataTable className="min-w-[900px]">
        <thead><tr>
          <th scope="col">Địa điểm</th><th scope="col">Nguồn</th><th scope="col" data-align="right">AQI</th>
          <th scope="col">Thời điểm dữ liệu / chất lượng</th><th scope="col">Tỉnh khai báo / vị trí</th>
          <th scope="col">Kiểm tra vị trí</th><th scope="col">Thu thập</th>
        </tr></thead>
        <tbody>
          {locations.map(location => <tr key={location.id} data-selected={location.id === selected}>
            <th scope="row"><button className="text-left text-accent underline" onClick={() => onSelect(location.id)}>{locationLabel(location)}</button>
              {location.source === 'api_ninjas' && <small className="block text-muted">Điểm đại diện: {proxyCityLabel(location)}</small>}</th>
            <td>{sourceLabels[location.source]}</td><td data-align="right">{displayValue(location.overall_aqi)}</td>
            <td><SourceAge location={location} quality /></td>
            <td>{location.declared_province_name ?? location.declared_province_code ?? '—'} / {location.province_name ?? (location.spatial_candidates.join(', ') || '—')}</td>
            <td className={location.mapped ? 'text-success' : hasGeographicIssue(location) ? 'text-danger' : 'text-muted'}>{spatialStatusLabel(location)}</td>
            <td><RelativeTime timestamp={location.collected_at_utc} /><small className="block">{localTime(location.collected_at_utc)}</small></td>
          </tr>)}
          {!locations.length && <tr><td colSpan={7} data-empty>Không có địa điểm phù hợp bộ lọc.</td></tr>}
        </tbody>
      </DataTable>
    </TableRegion>
  </Panel>
}
