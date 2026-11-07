import { useAuth } from './AuthProvider'
import { supabase } from './client'
export function AccountBar() {
  const auth = useAuth()
  return <nav aria-label="Tài khoản" className="flex flex-wrap items-center justify-end gap-3 border-b border-border bg-surface px-4 py-2 text-sm">
    <a href="/user" className="text-accent">Trang người dùng</a>
    {auth.isAuthenticated && (auth.role === 'expert' || auth.role === 'admin') && <a href="/expert" className="text-accent">Chuyên gia</a>}
    {auth.role === 'admin' && <a href="/admin" className="text-accent">Quản trị</a>}
    {auth.loading ? <span>Đang kiểm tra tài khoản…</span> : auth.isAuthenticated ? <><span>{auth.profile?.full_name || auth.user?.email} ({auth.role})</span><button className="text-accent underline" onClick={() => { void supabase?.auth.signOut().then(() => window.location.assign('/user')) }}>Đăng xuất</button></> : <><a href="/login" className="text-accent">Đăng nhập</a><a href="/signup" className="text-accent">Đăng ký</a></>}
  </nav>
}
