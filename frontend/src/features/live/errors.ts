/** Safe public diagnostics: never include server internals, URLs or provider payloads. */
export class LiveRequestError extends Error {
  code: string
  status: number | null
  constructor(code: string, status: number | null = null) {
    super(code); this.code = code; this.status = status
  }
}
export function liveErrorMessage(error: unknown, hasSnapshot: boolean) {
  const code = error instanceof LiveRequestError ? error.code : 'network'
  const message = ({
    database_not_configured: 'API Live chưa được cấu hình kết nối Supabase.',
    database_connection_failed: 'API Live không kết nối được PostgreSQL Supabase.',
    database_query_failed: 'API Live chưa đọc được dữ liệu PostgreSQL Supabase.',
    boundary_unavailable: 'API Live thiếu dữ liệu ranh giới tỉnh đã cấu hình.',
    timeout: 'API Live phản hồi quá chậm. Vui lòng thử lại.',
    invalid_response: 'API Live trả về dữ liệu không hợp lệ.',
    unavailable: 'API Live tạm thời không khả dụng.',
    network: 'Không kết nối được API Live. Kiểm tra máy chủ hoặc proxy.',
  } as Record<string,string>)[code] ?? 'API Live tạm thời không khả dụng.'
  return `${message} ${hasSnapshot ? 'Đang giữ bản chụp gần nhất.' : 'Chưa tải được bản chụp nào.'}`
}
export const verificationLabels: Record<string,string> = {
  database_query_failed: 'Không đọc được dữ liệu của nguồn', storage_not_configured: 'Chưa cấu hình quyền đọc Storage',
  storage_authentication_failed: 'Storage từ chối quyền đọc', storage_object_missing: 'Thiếu đối tượng trong Storage',
  storage_unavailable: 'Không kết nối được Storage', integrity_failed: 'Kiểm tra manifest hoặc checksum không đạt',
}
