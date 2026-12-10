import { DataTable, TableRegion } from '../../components/ui/DataTable'
import { useContext } from 'react'
import { HistoryNavigation } from './historyNavigation'
import { LiveLocationExplorer } from './LiveLocationExplorer'
import type { ExplorerProvince } from './locationGroups'
import { locationHeading, proxyCityLabel } from './locationLabels'
import { useEffect, useRef, useState } from 'react'
import { SourceAge } from './SourceAge'
import { liveAqiColor, MISSING_AQI_COLOR } from './aqiColors'
import { liveRead, liveStore } from './transport'
import type { LiveDetail, LiveLocation, Source } from './types'
import { verificationLabels } from './errors'
import { displayValue, hasGeographicIssue, spatialStatusLabel } from './model'
import { PollutantHelp } from './PollutantHelp'
import { StationAirQualityBulletin } from './StationAirQualityBulletin'

export function LiveDetailPanel({ expert = false, loading = false, selected, locations, provinces, onSelect, onClose, active, publicMode }: { expert?: boolean; loading?: boolean; selected: LiveLocation | null; locations: LiveLocation[]; provinces: ExplorerProvince[]; onSelect: (id: string) => void; onClose: () => void; active: boolean; publicMode: boolean }) {
  const historyNavigation = useContext(HistoryNavigation)
  const [state, setState] = useState<{ id: string; version: string; data?: LiveDetail; error?: string } | null>(null)
  const [explorerSource, setExplorerSource] = useState<Source>('waqi')
  const heading = useRef<HTMLHeadingElement>(null)
  const id = selected?.id
  const version = selected?.version
  useEffect(() => {
    if (!id || !active) return
    const controller = new AbortController()
    liveRead<LiveDetail>(`live/locations/${encodeURIComponent(id)}`, controller.signal).then(data => {
      if (!controller.signal.aborted) {
        setState({ id, version: data.version, data })
        if (data.version !== version) liveStore.refresh()
      }
    }, () => { if (!controller.signal.aborted) setState({ id, version: version ?? '', error: 'Không tải được chi tiết. Chọn lại địa điểm hoặc thử cập nhật.' }) })
    return () => controller.abort()
  }, [id, version, active])
  useEffect(() => { if (id) heading.current?.focus({ preventScroll: true }) }, [id])
  if (!selected) return <LiveLocationExplorer loading={loading} locations={locations} provinces={provinces} source={explorerSource} onSourceChange={setExplorerSource} onSelect={onSelect} />
  const ready = state?.id === id && state?.version === version
  const colors = liveAqiColor(selected.overall_aqi) ?? MISSING_AQI_COLOR
  const detail = ready && state?.data ? state.data : selected.measurements ? { ...selected, measurements: selected.measurements, weather: selected.weather ?? {}, attribution: [], unit_contract_url: null, source_url: null } : null
  return <aside className="live-detail" aria-label="Chi tiết địa điểm">
    <button onClick={() => { setExplorerSource(selected.source); onClose() }} className="mb-3 min-h-9 rounded border border-border px-3 text-xs text-accent">← Danh sách địa điểm</button>
    <p className="text-xs font-semibold text-accent">{selected.source === 'waqi' ? 'WAQI' : 'Điểm đại diện · API Ninjas'}</p>
    <h2 ref={heading} tabIndex={-1} className="mt-1 text-lg font-semibold text-heading outline-none">{locationHeading(selected)}</h2>
    {selected.source === 'waqi' && <p className="live-station-address">{selected.display_name}</p>}
    {selected.source === 'api_ninjas' && <p className="mt-1 text-sm text-secondary">Điểm đại diện: {proxyCityLabel(selected)}</p>}
    <div className="live-aqi"><span><strong style={{ backgroundColor: colors.background, color: colors.foreground }}>{displayValue(selected.overall_aqi)}</strong><small>AQI · {'label' in colors ? colors.label : 'Chưa có dữ liệu'}</small></span><SourceAge location={selected} quality /></div>
    {selected.verification_issue && <p role="status" className="my-2 text-xs text-highlight">{verificationLabels[selected.verification_issue] ?? 'Chưa xác minh được dữ liệu'}{selected.serving_previous_verified ? ' · Đang giữ dữ liệu đã xác minh trước đó.' : ''}</p>}
    {!selected.mapped && <p role="status" className={`my-2 text-xs ${hasGeographicIssue(selected) ? 'text-danger' : 'text-muted'}`}>Chưa hiển thị trên bản đồ: {spatialStatusLabel(selected)}.{hasGeographicIssue(selected) && <> Tỉnh theo vị trí: {selected.spatial_candidates.join(', ') || 'Không có'}.</>}</p>}
    {selected.source === 'api_ninjas' && <p className="mt-2 text-xs text-muted">AQI tại điểm đại diện tỉnh · không phải trung bình toàn tỉnh.</p>}
    <div className="live-record-links">
    {expert && selected.source === 'api_ninjas' && <a className="live-record-link" href={historyNavigation.station(selected)}>Chi tiết điểm đại diện →</a>}
    {selected.source === 'api_ninjas' && selected.province_code && <a className="live-record-link" href={historyNavigation.province(selected.province_code)}>
        {historyNavigation.preferStation ? 'Xem lịch sử mô hình CAMS của tỉnh' : 'Xem lịch sử của tỉnh'} →
      </a>}
    {selected.source === 'waqi' && <a className="live-record-link" href={historyNavigation.station(selected)}>Xem lịch sử đầy đủ của trạm →</a>}
    </div>
    {!ready && !selected.measurements && <p role="status" className="my-4 text-sm text-muted">Đang tải chất ô nhiễm…</p>}
    {ready && state?.error && <p role="alert" className="my-3 text-sm text-danger">{state?.error}</p>}
    {detail && <>
      <TableRegion label="Bảng chất ô nhiễm"><DataTable className="live-pollutants"><caption>Chất ô nhiễm</caption><thead><tr><th scope="col">Chất</th><th scope="col" data-align="right">{selected.source === 'waqi' ? 'Chỉ số IAQI' : 'Chỉ số AQI'}</th>{selected.source === 'api_ninjas' && <th scope="col" data-align="right">Nồng độ nguồn</th>}</tr></thead><tbody>{detail.measurements.map(m => <tr key={m.pollutant}><th scope="row">{m.pollutant === 'pm25' ? 'PM2.5' : m.pollutant.toUpperCase()} {publicMode && <PollutantHelp pollutant={m.pollutant} />}</th><td data-align="right">{displayValue(m.aqi)}</td>{selected.source === 'api_ninjas' && <td data-align="right">{displayValue(m.concentration_native)} {m.native_unit ?? '· chưa có đơn vị'}</td>}</tr>)}{!detail.measurements.length && <tr><td data-empty colSpan={selected.source === 'api_ninjas' ? 3 : 2}>Chưa có chỉ số từng chất.</td></tr>}</tbody></DataTable></TableRegion>
      {Object.values(detail.weather).some(v => v !== null) && <div className="mt-3 text-xs text-secondary"><h3 className="mb-2 font-semibold">Thời tiết</h3>{Object.entries(detail.weather).filter(([,v]) => v != null).map(([k,v]) => <span key={k} className="mr-3 inline-block">{({ t: 'Nhiệt độ', h: 'Độ ẩm', p: 'Áp suất', w: 'Gió', wd: 'Hướng gió' } as Record<string,string>)[k] ?? k}: {displayValue(v)}</span>)}</div>}
      {(detail.attribution.length > 0 || detail.source_url) && <div className="mt-4 border-t border-border pt-3 text-xs text-muted">
        {detail.attribution.map((a,i) => <span key={i} className="mr-2">{a.url ? <a href={a.url} target="_blank" rel="noreferrer" className="text-accent underline">{a.name}</a> : a.name}</span>)}
        {detail.source_url && <a href={detail.source_url} target="_blank" rel="noreferrer" className="mt-2 block text-accent underline">Nguồn dữ liệu ↗</a>}
      </div>}
    </>}
    {publicMode && selected.source === 'waqi' && <StationAirQualityBulletin location={selected} />}

  </aside>
}
