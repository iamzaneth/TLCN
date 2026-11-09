import { useEffect, useState, type FormEvent } from 'react'
import { supabase } from './client'
import { useAuth } from './AuthProvider'

function destination(role: string | null) { return role === 'admin' ? '/admin' : role === 'expert' ? '/expert' : '/' }
export function AuthPage() {
  const auth = useAuth()
  const [email, setEmail] = useState(''), [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  useEffect(() => { if (!auth.loading && auth.isAuthenticated) window.location.replace(destination(auth.role)) }, [auth.loading, auth.isAuthenticated, auth.role])
  async function submit(event: FormEvent) {
    event.preventDefault(); setError('')
    if (!supabase) { setError('Chưa cấu hình xác thực. Vui lòng liên hệ quản trị viên.'); return }
    setBusy(true)
    try {
      const { error } = await supabase.auth.signInWithPassword({ email: email.trim(), password })
      if (error) setError('Không thể đăng nhập. Vui lòng kiểm tra email và mật khẩu.')
    } catch { setError('Không thể kết nối. Vui lòng thử lại.') } finally { setBusy(false) }
  }
  return <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-5 px-6 py-10"><a className="text-sm text-accent" href="/">← Về trang chủ</a><h1 className="text-2xl font-semibold text-heading">Đăng nhập</h1><form className="grid gap-4" onSubmit={submit}>
    <label>Email<input className="mt-1 w-full rounded-lg border border-border bg-surface p-3" type="email" required autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} /></label>
    <label>Mật khẩu<input className="mt-1 w-full rounded-lg border border-border bg-surface p-3" type="password" required autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} /></label>
    {(error || auth.error) && <p role="alert" className="text-red-600">{error || auth.error}</p>}
    <button disabled={busy || auth.loading} className="rounded-lg bg-accent p-3 font-medium text-surface disabled:opacity-50">{busy ? 'Đang xử lý…' : 'Đăng nhập'}</button>
  </form></main>
}
