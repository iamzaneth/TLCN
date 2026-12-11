import { authenticatedFetch } from '../auth/client'
import { onDataScopeChange, protectedDataScope } from '../auth/dataScope'
import { QueryCache, type ReadOptions } from './queryCache'
import { queryErrorMessage } from '../features/dashboard/model/presentation'

const publicReads = new QueryCache(), protectedReads = new QueryCache()
onDataScopeChange(() => protectedReads.clear())
export class ApiReadError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

export async function readJSON<T>(path: string, options: ReadOptions & { protected?: boolean; timeout?: number; validate?: (raw: unknown) => T } = {}): Promise<T> {
  const url = new URL(path, window.location.origin)
  url.searchParams.sort()
  const canonical = url.pathname + url.search
  const secured = options.protected ?? /^\/api\/(admin\/|expert\/|exceedances\/|standards\/|gold\/admin\/|gold\/native\/emissions)/.test(canonical)
  const scope = secured ? protectedDataScope() : 'public'
  const cache = secured ? protectedReads : publicReads
  const published = /^\/api\/(dashboard(?:\/|\?|$)|history\/|gold\/|admin\/dashboard)/.test(canonical)
  return cache.read<T>(`${scope}:${canonical}`, async (signal, previous) => {
    const response = await (secured ? authenticatedFetch : fetch)(canonical, {
      signal: AbortSignal.any([signal, AbortSignal.timeout(options.timeout ?? 120_000)]),
      cache: 'no-cache', headers: previous?.etag ? { 'If-None-Match': previous.etag } : {},
    })
    if (secured && protectedDataScope() !== scope) throw new DOMException('Phiên đã thay đổi.', 'AbortError')
    if (response.status === 304 && previous) return previous
    if (!response.ok) {
      const body = await response.json().catch(() => null)
      throw new ApiReadError(response.status, response.status === 422 ? queryErrorMessage(body?.detail) : typeof body?.detail === 'string' ? body.detail : 'Chưa tải được dữ liệu. Vui lòng thử lại.')
    }
    const body = await response.text()
    const raw: unknown = JSON.parse(body)
    if (secured && protectedDataScope() !== scope) throw new DOMException('Phiên đã thay đổi.', 'AbortError')
    // Estimate retained object size without traversing and encoding it again.
    return { data: options.validate ? options.validate(raw) : raw as T, bytes: body.length * 4,
      etag: response.headers.get('ETag') ?? undefined }
  }, { ...options, ttl: options.ttl ?? (published ? 5_000 : 15_000), revalidate: secured || options.revalidate })
}
