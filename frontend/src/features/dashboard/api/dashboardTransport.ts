import type { DashboardData } from '../types'
import { ApiReadError, readJSON } from '../../../services/requests'

export interface LoadOptions { signal?: AbortSignal; force?: boolean }
export type DashboardLoader<T extends DashboardData = DashboardData> = (query: string, options?: LoadOptions) => Promise<T>

export function createDashboardLoader<T extends DashboardData>(endpoint: string, parse: (raw: unknown) => T, errorMessage: string): DashboardLoader<T> {
  return async (query, options = {}) => {
    try {
      const params = new URLSearchParams(query)
      return await readJSON<T>(`${endpoint}?${params}`, { ...options, validate: parse,
        timeout: ['daily', 'monthly', 'yearly'].includes(params.get('resolution') ?? '') ? 120_000 : 30_000 })
    } catch (error) {
      if (error instanceof ApiReadError && error.status === 422) throw error
      if (error instanceof DOMException && error.name === 'TimeoutError') throw new Error('Nguồn dữ liệu phản hồi quá lâu. Vui lòng thử lại hoặc chọn khoảng thời gian ngắn hơn.', { cause: error })
      if (error instanceof DOMException && error.name === 'AbortError') throw error
      throw new Error(errorMessage, { cause: error })
    }
  }
}
