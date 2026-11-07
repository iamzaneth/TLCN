import { useEffect, useState, type FormEvent } from 'react'
import { supabase } from './client'
import { useAuth } from './AuthProvider'

function destination(role: string | null) { return role === 'admin' ? '/admin' : role === 'expert' ? '/expert' : '/user' }
export function AuthPage({ signup }: { signup: boolean }) {
  const auth = useAuth()
  const [name, setName] = useState(''), [email, setEmail] = useState(''), [password, setPassword] = useState(''), [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [message, setMessage] = useState('')
  useEffect(() => { if (!auth.loading && auth.isAuthenticated) window.location.replace(destination(auth.role)) }, [auth.loading, auth.isAuthenticated, auth.role])
  async function submit(event: FormEvent) {
    event.preventDefault(); setError(''); setMessage('')
    if (!supabase) { setError('Chưa cấu hình xác thực. Vui lòng liên hệ quản trị viên.'); return }
    if (signup && (!name.trim() || password.length < 6 || password !== confirm)) { setError('Vui lòng nhập họ tên, mật khẩu tối thiểu 6 ký tự và xác nhận mật khẩu trùng khớp.'); return }
    setBusy(true)
    try {
      if (signup) {
        const { data, error } = await supabase.auth.signUp({ email: email.trim(), password, options: { data: { full_name: name.trim() } } })
        if (error) setError('Không thể đăng ký. Vui lòng kiểm tra thông tin và thử lại.')
        else if (!data.session) setMessage('Nếu đăng ký thành công, hãy kiểm tra email để xác nhận tài khoản trước khi đăng nhập.')
      } else {
        const { error } = await supabase.auth.signInWithPassword({ email: email.trim(), password })
        if (error) setError('Không thể đăng nhập. Vui lòng kiểm tra email và mật khẩu.')
      }
    } catch { setError('Không thể kết nối. Vui lòng thử lại.') } finally { setBusy(false) }
  }
  return <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-5 px-6 py-10"><a className="text-sm text-accent" href="/user">← Trang người dùng</a><h1 className="text-2xl font-semibold text-heading">{signup ? 'Đăng ký tài khoản' : 'Đăng nhập'}</h1><form className="grid gap-4" onSubmit={submit}>
    {signup && <label>Họ tên<input className="mt-1 w-full rounded-lg border border-border bg-surface p-3" required autoComplete="name" value={name} onChange={e => setName(e.target.value)} /></label>}
    <label>Email<input className="mt-1 w-full rounded-lg border border-border bg-surface p-3" type="email" required autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} /></label>
    <label>Mật khẩu<input className="mt-1 w-full rounded-lg border border-border bg-surface p-3" type="password" required autoComplete={signup ? 'new-password' : 'current-password'} value={password} onChange={e => setPassword(e.target.value)} /></label>
    {signup && <label>Xác nhận mật khẩu<input className="mt-1 w-full rounded-lg border border-border bg-surface p-3" type="password" required autoComplete="new-password" value={confirm} onChange={e => setConfirm(e.target.value)} /></label>}
    {(error || auth.error) && <p role="alert" className="text-red-600">{error || auth.error}</p>}{message && <p role="status">{message}</p>}
    <button disabled={busy || auth.loading} className="rounded-lg bg-accent p-3 font-medium text-surface disabled:opacity-50">{busy ? 'Đang xử lý…' : signup ? 'Đăng ký' : 'Đăng nhập'}</button>
  </form><p className="text-sm">{signup ? 'Đã có tài khoản?' : 'Chưa có tài khoản?'} <a className="text-accent underline" href={signup ? '/login' : '/signup'}>{signup ? 'Đăng nhập' : 'Đăng ký'}</a></p></main>
}
