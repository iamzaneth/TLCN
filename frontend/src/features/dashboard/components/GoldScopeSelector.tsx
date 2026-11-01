import { useEffect, useState } from 'react'
import { goldRead } from '../api/goldApi'
import type { DashboardFiltersValue } from '../types'
interface Scope { compatibility_id: string; method_version: string; series: { source_system: string; applicability_profile: string }[]; withdrawn?: boolean }
export function GoldScopeSelector({ value, onChange }: { value: Partial<DashboardFiltersValue>; onChange: (scope: Partial<DashboardFiltersValue>) => void }) {
  const [scopes, setScopes] = useState<Scope[]>([])
  useEffect(() => {
    const controller = new AbortController()
    goldRead('history/catalog', controller.signal).then(raw => {
      const data = raw as { segments?: Scope[] }
      if (Array.isArray(data.segments)) setScopes(data.segments.filter(s => !s.withdrawn && typeof s.compatibility_id === 'string' && Array.isArray(s.series)))
    }).catch(() => { /* Dashboard exposes Gold availability errors and retry. */ })
    return () => controller.abort()
  }, [])
  const unique = [...new Map(scopes.map(s => [s.compatibility_id, s])).values()]
  if (!unique.length) return null
  return <label className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted">Nguồn / phạm vi
    <select className="filter-select max-w-full md:max-w-lg" value={value.compatibilityId ?? ''} onChange={e => {
      const scope = unique.find(s => s.compatibility_id === e.target.value)
      onChange({ timelineId: undefined, seriesId: undefined, compatibilityId: scope?.compatibility_id, source: scope?.series[0]?.source_system, methodVersion: scope?.method_version, startDate: '', endDate: '' })
    }}><option value="">Chọn contract Gold tương thích</option>{unique.map(s => <option key={s.compatibility_id} value={s.compatibility_id}>{[...new Set(s.series.map(v => `${v.source_system} · ${v.applicability_profile}`))].join(', ')} · {s.method_version}</option>)}</select>
  </label>
}
