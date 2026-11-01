import { DEFAULT_RESOLUTION } from '../model/resolution'
import type { DashboardData } from '../types'
import { createDashboardLoader, type LoadOptions } from './dashboardTransport'

const load = createDashboardLoader('/api/dashboard', (raw) => {
  const data = raw as DashboardData
  if (!data || !Array.isArray(data.provinceSnapshots) || !Array.isArray(data.dashboardTrendRecords) || !data.metadata?.publishedTimelineId) throw new Error('Dữ liệu tổng quan chưa hợp lệ. Vui lòng thử lại sau.')
  return data
},
  'Không thể tải dữ liệu theo dõi. Vui lòng kiểm tra kết nối và thử lại.')

/** Share one snapshot across consumers and React StrictMode effect remounts. */
export function loadDashboardData(query = `resolution=${DEFAULT_RESOLUTION}`, options?: LoadOptions): Promise<DashboardData> {
  return load(query, options)
}
