import type { DashboardFiltersValue } from '../types'
import { loadAdminDashboardData } from '../api/adminDashboardApi'
import { useScopedDashboard } from './useScopedDashboard'

export function useAdminDashboardData(selection: Partial<DashboardFiltersValue> = {}) {
  return useScopedDashboard(loadAdminDashboardData, selection, true)
}
