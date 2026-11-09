import { useState } from 'react'
import './pageLoading.css'

export function PageLoading({ message = 'Đang tải dữ liệu…', overlay = false }: { message?: string; overlay?: boolean }) {
  return <div role="status" aria-live="polite" aria-label={message} className={`page-loading${overlay ? ' page-loading-overlay' : ''}`}>
    <div className="page-loading-content"><span className="page-loading-spinner" aria-hidden="true" /><p>{message}</p></div>
  </div>
}

/** Cover the first data read only; keep filter changes and refreshes in place. */
export function InitialPageLoading({ loading, message }: { loading: boolean; message?: string }) {
  const [settled, setSettled] = useState(!loading)
  if (!loading && !settled) setSettled(true)
  return loading && !settled ? <PageLoading overlay message={message} /> : null
}
