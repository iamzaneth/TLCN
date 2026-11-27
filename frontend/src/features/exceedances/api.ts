import { authenticatedFetch } from '../../auth/client'

export const exceedanceApi = '/api/exceedances'

export async function readExceedances<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await authenticatedFetch(`${exceedanceApi}${path}`, { signal })
  if (!response.ok) {
    if (response.status === 404) throw new Error('Máy chủ đang chạy chưa có API phân tích vượt ngưỡng. Hãy thử lại sau khi backend được cập nhật.')
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'Chưa tải được dữ liệu. Vui lòng thử lại.')
  }
  return response.json()
}
