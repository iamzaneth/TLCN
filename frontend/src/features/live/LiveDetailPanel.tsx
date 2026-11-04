import { LiveLocationExplorer } from './LiveLocationExplorer'
import { locationLabel, proxyCityLabel } from './locationLabels'
import { useEffect, useRef, useState } from 'react'
import { RelativeTime, SourceAge } from './SourceAge'
import { liveRead, liveStore } from './transport'
import type { LiveDetail, LiveLocation } from './types'
import { verificationLabels } from './errors'
import { displayValue, hasGeographicIssue, spatialStatusLabel, freshnessLabels, localTime, sourceLabels } from './model'

export function LiveDetailPanel({ selected, locations, onSelect, onClose, active }: { selected: LiveLocation | null; locations: LiveLocation[]; onSelect: (id: string) => void; onClose: () => void; active: boolean }) {
  const [state, setState] = useState<{ id: string; version: string; data?: LiveDetail; error?: string } | null>(null)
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
  if (!selected) return <LiveLocationExplorer locations={locations} onSelect={onSelect} />
  const ready = state?.id === id && state?.version === version
  const detail = ready && state?.data ? state.data : selected.measurements ? { ...selected, measurements: selected.measurements, weather: selected.weather ?? {}, attribution: [], unit_contract_url: null, source_url: null } : null
  return <aside className="live-detail" aria-label="Chi tiết địa điểm">
    <button onClick={onClose} className="mb-3 min-h-9 rounded border border-border px-3 text-xs text-accent">← Danh sách địa điểm</button>
    <p className="text-xs font-semibold text-accent">{sourceLabels[selected.source]}</p>
    <h2 ref={heading} tabIndex={-1} className="mt-1 text-lg font-semibold text-heading outline-none">{locationLabel(selected)}</h2>
    {selected.source === 'api_ninjas' && <p className="mt-1 text-sm text-secondary">Điểm đại diện: {proxyCityLabel(selected)}</p>}
    <p className="mt-1 text-xs text-muted">{selected.province_name ?? selected.declared_province_name ?? 'Chưa xác định tỉnh'} · {selected.source === 'waqi' ? 'UID' : 'Location'} {selected.source_key}</p>
    <div className="mt-3 text-sm"><SourceAge location={selected} quality /></div><div className="live-aqi"><span><strong>{displayValue(selected.overall_aqi)}</strong><small>AQI do nguồn báo cáo</small></span><span className="live-freshness" data-status={selected.freshness.status}>{freshnessLabels[selected.freshness.status]}</span></div>
    {selected.verification_issue && <p role="status" className="my-2 text-xs text-highlight">{verificationLabels[selected.verification_issue] ?? 'Chưa xác minh được dữ liệu'}{selected.serving_previous_verified ? ' · Đang giữ dữ liệu đã xác minh trước đó.' : ''}</p>}
    {!selected.mapped && <p role="status" className={`my-2 text-xs ${hasGeographicIssue(selected) ? 'text-danger' : 'text-muted'}`}>Chưa hiển thị trên bản đồ: {spatialStatusLabel(selected)}.{hasGeographicIssue(selected) && <> Tỉnh theo vị trí: {selected.spatial_candidates.join(', ') || 'Không có'}.</>}</p>}
    {selected.source === 'api_ninjas' && <p className="mt-2 text-xs text-muted">AQI tại điểm đại diện tỉnh · không phải trung bình toàn tỉnh.</p>}
    <dl className="live-clock-list">
      <dt>Quan trắc · UTC+7</dt><dd><RelativeTime timestamp={selected.observed_at_utc} /><small className="block">{localTime(selected.observed_at_utc)}</small></dd>
      <dt>Lịch thu thập · UTC+7</dt><dd>{localTime(selected.scheduled_at_utc)}</dd>
      <dt>Thu thập · UTC+7</dt><dd><RelativeTime timestamp={selected.collected_at_utc} /><small className="block">{localTime(selected.collected_at_utc)}</small></dd>
      <dt>Cơ sở độ mới</dt><dd>{selected.freshness.basis === 'observation' ? 'Thời gian quan trắc' : selected.freshness.basis === 'collection' ? 'Thời gian thu thập' : 'Không có'}</dd>
      <dt>Vĩ độ / Kinh độ</dt><dd>{selected.latitude ?? '—'} / {selected.longitude ?? '—'}</dd>
      {selected.dominant_pollutant && <><dt>Chất chi phối</dt><dd>{selected.dominant_pollutant.toUpperCase()}</dd></>}
    </dl>
    {!ready && !selected.measurements && <p role="status" className="my-4 text-sm text-muted">Đang tải chất ô nhiễm…</p>}
    {ready && state?.error && <p role="alert" className="my-3 text-sm text-danger">{state?.error}</p>}
    {detail && <>
      <table className="live-pollutants"><caption>Chất ô nhiễm</caption><thead><tr><th>Chất</th><th>Chỉ số AQI</th>{selected.source === 'api_ninjas' && <th>Nồng độ µg/m³</th>}</tr></thead><tbody>{detail.measurements.map(m => <tr key={m.pollutant}><th>{m.pollutant === 'pm25' ? 'PM2.5' : m.pollutant.toUpperCase()}</th><td>{displayValue(m.aqi)}</td>{selected.source === 'api_ninjas' && <td>{displayValue(m.concentration_native)}</td>}</tr>)}</tbody></table>
      {selected.source === 'waqi' && <p className="mt-2 text-[11px] text-muted">IAQI là chỉ số, không phải nồng độ.</p>}
      {Object.values(detail.weather).some(v => v !== null) && <div className="mt-3 text-xs text-secondary"><h3 className="mb-2 font-semibold">Thời tiết · giá trị nguồn</h3>{Object.entries(detail.weather).filter(([,v]) => v != null).map(([k,v]) => <span key={k} className="mr-3 inline-block">{({ t: 'Nhiệt độ', h: 'Độ ẩm', p: 'Áp suất', w: 'Gió', wd: 'Hướng gió' } as Record<string,string>)[k] ?? k}: {displayValue(v)}</span>)}</div>}
      <div className="mt-4 border-t border-border pt-3 text-xs text-muted">
        {detail.attribution.map((a,i) => <span key={i} className="mr-2">{a.url ? <a href={a.url} target="_blank" rel="noreferrer" className="text-accent underline">{a.name}</a> : a.name}</span>)}
        {detail.unit_contract_url && <a href={detail.unit_contract_url} target="_blank" rel="noreferrer" className="mt-2 block text-accent underline">Hợp đồng đơn vị từ nguồn ↗</a>}
        {detail.source_url && <a href={detail.source_url} target="_blank" rel="noreferrer" className="mt-2 block text-accent underline">Thông tin từ nguồn ↗</a>}
        <p className="mt-2">Lịch sử trạm đã công bố: chưa xác nhận.</p>
      </div>
    </>}
  </aside>
}
