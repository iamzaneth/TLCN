import { useMemo } from 'react'
import type { LiveLocation } from './types'
import { eligibleLocation, liveCoverage } from './provinceModel'
import { currentFreshness, observationClock, sourceInstant } from './relativeTime'
import { SourceAge } from './SourceAge'
import { useSourceClock } from './useSourceClock'

export function ProviderAges({ locations }: { locations: LiveLocation[] }) {
  return <div className="live-provider-ages" role="group" aria-label="Thời điểm cập nhật nguồn">{(['api_ninjas','waqi'] as const).map(source => {
    const latest = locations.filter(l => l.source === source && eligibleLocation(l)).sort((a,b) => (sourceInstant(observationClock(b).timestamp) ?? 0) - (sourceInstant(observationClock(a).timestamp) ?? 0))[0]
    return <span key={source}><strong>{source === 'waqi' ? 'WAQI' : 'API Ninjas'}</strong>{latest ? <SourceAge location={latest} quality /> : <span>Chưa có dữ liệu đủ điều kiện</span>}</span>
  })}</div>
}
export function LiveCoverage({ locations, codes }: { locations: LiveLocation[]; codes: ReadonlySet<string> }) {
  const now = useSourceClock()
  const coverage = useMemo(() => liveCoverage(locations, codes), [locations, codes])
  const fresh = new Set(locations.filter(l => eligibleLocation(l) && currentFreshness(l, now) === 'fresh').map(l => l.province_code).filter(c => c && codes.has(c))).size
  return <details className="live-coverage"><summary>Phủ tỉnh: API Ninjas {coverage.proxyProvinces}/{codes.size} · WAQI {coverage.waqiProvinces}/{codes.size} · Thiếu màu tỉnh: {coverage.missing}</summary><div>
    <span>Trạm WAQI có vị trí: <b>{coverage.waqiMapped}</b></span><span>Điểm API Ninjas có vị trí: <b>{coverage.proxyMapped}</b></span>
    <span>Phủ kết hợp: <b>{coverage.combined}/{codes.size}</b></span><span>Phủ quan trắc đủ điều kiện: <b>{coverage.eligible}/{codes.size}</b></span><span>Phủ dữ liệu mới: <b>{fresh}/{codes.size}</b></span>
  </div></details>
}
