import { useEffect, useRef, useState } from 'react'
import { useAuth } from './AuthProvider'
import { supabase } from './client'
import { navigateTo } from '../services/navigation'
import './accountMenu.css'

const roles = { user: 'Thành viên', expert: 'Chuyên gia', admin: 'Quản trị viên' }
export function AccountBar() {
  const auth = useAuth()
  const root = useRef<HTMLDetailsElement>(null)
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const close = (event: PointerEvent) => {
      if (root.current && event.target instanceof Node && !root.current.contains(event.target)) root.current.open = false
    }
    document.addEventListener('pointerdown', close)
    return () => document.removeEventListener('pointerdown', close)
  }, [])
  async function logout() {
    if (!supabase || busy) return
    setBusy(true); setError('')
    try {
      const { error } = await supabase.auth.signOut()
      if (error) { setError('Chưa đăng xuất được. Vui lòng thử lại.'); return }
      navigateTo('/', true)
    } catch { setError('Chưa đăng xuất được. Vui lòng thử lại.') } finally { setBusy(false) }
  }
  if (auth.loading) return <span aria-label="Đang khôi phục phiên" className="account-placeholder" />
  if (!auth.isAuthenticated) return <a href="/login" className="account-login">Đăng nhập</a>
  const name = auth.profile?.full_name || auth.user?.email || 'Tài khoản'
  return <details ref={root} className="account-menu" onToggle={event => setOpen(event.currentTarget.open)} onKeyDown={event => {
    if (event.key === 'Escape' && root.current?.open) {
      event.preventDefault(); event.stopPropagation(); root.current.open = false; root.current.querySelector('summary')?.focus()
    }
  }}>
    <summary role="button" aria-label="Tài khoản" aria-expanded={open} aria-haspopup="true" title={name}>
      <span className="account-avatar" aria-hidden="true">{Array.from(name.trim())[0]?.toLocaleUpperCase('vi-VN') || 'U'}</span>
      <svg aria-hidden="true" viewBox="0 0 16 16" width="12" height="12"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
    </summary>
    <div className="account-popover">
      <div className="account-identity"><strong>{name}</strong>{auth.user?.email && auth.user.email !== name && <span>{auth.user.email}</span>}<small>{auth.role ? roles[auth.role] : 'Tài khoản'}</small></div>
      <nav aria-label="Tài khoản">
        <a href="/">Trang công khai</a>
        {(auth.role === 'expert' || auth.role === 'admin') && <a href="/expert">Chuyên gia</a>}
        {auth.role === 'admin' && <a href="/admin">Quản trị</a>}
      </nav>
      <button className="account-logout" disabled={busy} onClick={() => { void logout() }}>{busy ? 'Đang đăng xuất…' : 'Đăng xuất'}</button>
      {error && <p role="alert" className="account-error">{error}</p>}
    </div>
  </details>
}
