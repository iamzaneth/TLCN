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
    database_not_configured: 'Nguồn dữ liệu chưa sẵn sàng.',
    database_connection_failed: 'Không kết nối được nguồn dữ liệu.',
    database_query_failed: 'Không đọc được dữ liệu.',
    boundary_unavailable: 'Chưa tải được ranh giới tỉnh.',
    timeout: 'Dịch vụ dữ liệu phản hồi quá chậm. Vui lòng thử lại.',
    invalid_response: 'Dữ liệu nhận được không hợp lệ.',
    unavailable: 'Dịch vụ dữ liệu tạm thời không khả dụng.',
    network: 'Không kết nối được dịch vụ dữ liệu.',
  } as Record<string,string>)[code] ?? 'Dịch vụ dữ liệu tạm thời không khả dụng.'
  return `${message} ${hasSnapshot ? 'Đang hiển thị dữ liệu gần nhất.' : 'Chưa tải được dữ liệu.'}`
}
export const verificationLabels: Record<string,string> = {
  database_query_failed: 'Không đọc được dữ liệu của nguồn', storage_not_configured: 'Chưa thể đọc dữ liệu của nguồn',
  storage_authentication_failed: 'Không có quyền đọc dữ liệu của nguồn', storage_object_missing: 'Thiếu tệp dữ liệu của nguồn',
  storage_unavailable: 'Không tải được dữ liệu của nguồn', integrity_failed: 'Dữ liệu của nguồn chưa đạt kiểm tra chất lượng',
}
