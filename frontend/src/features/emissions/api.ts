import { readJSON } from '../../services/requests'
import { useEffect, useRef, useState } from 'react'
import { useWorkspaceActive } from '../../services/workspaceActivity'

export type EmissionPollutant = 'co2' | 'pm2_5' | 'so2'
export type EmissionPeriod = 'month' | 'year'
export type EmissionSourceType = 'point-source' | 'gadm-aggregation'
export interface EmissionCatalog {
  release_id: string
  periods: Array<{ pollutant: EmissionPollutant; period_type: EmissionPeriod; year: number; periods: number; partial_periods: number }>
  source_options: Array<{ pollutant: EmissionPollutant; year: number; source_type: EmissionSourceType; records: number }>
  sectors: string[]
}
export interface EmissionOverview {
  release_id: string; pollutant: EmissionPollutant; period_type: EmissionPeriod; year: number; unit: string | null
  total: number | null; previous_total: number | null; change_percent: number | null
  periods: number; expected_periods: number; partial: boolean
  sectors: Array<{ sector: string; quantity: number; periods: number }>
  trend: Array<{ period: string; quantity: number; partial: boolean }>
  subsectors: Array<{ subsector: string; quantity: number; periods: number }>
}
export interface EmissionSources {
  release_id: string; pollutant: EmissionPollutant; year: number; source_type: EmissionSourceType; unit: string | null
  records: number; maximum: number | null; partial_records: number; page: number; page_size: number
  rows: Array<{ source_id: string; sector: string; subsector: string; quantity: number; unit: string | null; period_status: string; latitude: number | null; longitude: number | null; province_code: string | null; province_name: string | null; province_status: string; boundary_version: string | null }>
}

// Data from a different query is hidden immediately while the next scope loads.
export function useEmissions<T>(path: string | null) {
  const active = useWorkspaceActive()
  const [attempt, setAttempt] = useState(0)
  const lastAttempt = useRef(0)
  const [state, setState] = useState<{ key: string; data?: T; error?: string }>()
  const key = `${path}|${attempt}`
  useEffect(() => {
    if (!path || !active) return
    const controller = new AbortController()
    const force = attempt > lastAttempt.current
    lastAttempt.current = attempt
    readJSON(`/api/admin/emissions/${path}`, { signal: controller.signal, timeout: 30_000, force })
      .then(data => {
        if (!data || typeof data !== 'object' || !('release_id' in data) || typeof data.release_id !== 'string') throw new Error('Dữ liệu chưa hợp lệ.')
        const payload = data as Record<string, unknown>
        const arrays = path === 'catalog' ? ['periods', 'source_options', 'sectors'] : path.startsWith('overview?') ? ['sectors', 'subsectors', 'trend'] : ['rows']
        if (arrays.some(field => !Array.isArray(payload[field]))) throw new Error('Dữ liệu chưa hợp lệ.')
        if (!controller.signal.aborted) setState({ key, data: data as T })
      })
      .catch(() => { if (!controller.signal.aborted) setState({ key, error: 'Chưa tải được dữ liệu phát thải. Vui lòng thử lại.' }) })
    return () => controller.abort()
  }, [path, key, active, attempt])
  const current = state?.key === key
  return { data: current ? state.data : undefined, error: current ? state.error : undefined,
    loading: Boolean(path) && !current, retry: () => setAttempt(value => value + 1) }
}
