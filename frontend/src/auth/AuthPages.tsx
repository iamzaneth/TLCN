import { useEffect, useState, type FormEvent } from 'react'
import { Button } from '../components/ui/Button'
import { Brand, PageHeader, Panel } from '../components/ui/Workspace'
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
  return <div className="auth-shell">
    <header className="shell-width auth-header"><Brand /><a href="/" className="text-sm text-accent underline underline-offset-4">Về bản đồ</a></header>
    <main className="auth-main">
      <Panel className="auth-panel">
        <PageHeader title="Đăng nhập" description="Sử dụng email và mật khẩu của tài khoản." />
        <form className="auth-form" onSubmit={submit}>
          <label>Email<input className="ui-control" type="email" required autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} /></label>
          <label>Mật khẩu<input className="ui-control" type="password" required autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} /></label>
          {(error || auth.error) && <p role="alert" className="auth-error">{error || auth.error}</p>}
          <Button type="submit" variant="primary" disabled={busy || auth.loading}>{busy ? 'Đang đăng nhập…' : 'Đăng nhập'}</Button>
        </form>
      </Panel>
    </main>
  </div>
}
