import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import type { Session, User } from '@supabase/supabase-js'
import { supabase } from './client'

export type Role = 'user' | 'expert' | 'admin'
export type Profile = { id: string; full_name: string | null; role: Role; is_active: boolean }
type AuthState = { session: Session | null; user: User | null; profile: Profile | null; role: Role | null; loading: boolean; isAuthenticated: boolean; error: string | null }
const initial: AuthState = { session: null, user: null, profile: null, role: null, loading: true, isAuthenticated: false, error: null }
const Context = createContext<AuthState>(initial)
// The hook and provider intentionally share this context.
// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => useContext(Context)
export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>(() => supabase ? initial : { ...initial, loading: false, error: 'Hệ thống xác thực chưa sẵn sàng.' })
  useEffect(() => {
    let active = true, generation = 0
    const apply = async (session: Session | null) => {
      const version = ++generation
      if (!session || !supabase) { if (active) setState({ ...initial, loading: false }); return }
      setState({ ...initial, loading: true })
      const { data, error } = await supabase.from('profiles').select('id,full_name,role,is_active').eq('id', session.user.id).maybeSingle()
      if (!active || version !== generation) return
      const valid = !error && data && data.id === session.user.id && data.is_active === true && ['user', 'expert', 'admin'].includes(data.role)
      if (!valid) { setState({ ...initial, loading: false, error: 'Hồ sơ không khả dụng hoặc tài khoản đã bị vô hiệu hóa.' }); return }
      const profile = data as Profile
      setState({ session, user: session.user, profile, role: profile.role, loading: false, isAuthenticated: true, error: null })
    }
    if (!supabase) return
    const client = supabase
    // Defer profile queries until the auth callback releases the Supabase auth lock.
    const { data: listener } = client.auth.onAuthStateChange((_event, session) => { setTimeout(() => { if (active) void apply(session) }, 0) })
    const refresh = () => { if (document.visibilityState === 'visible') void client.auth.getSession().then(({ data }) => apply(data.session)) }
    document.addEventListener('visibilitychange', refresh)
    return () => { active = false; generation++; listener.subscription.unsubscribe(); document.removeEventListener('visibilitychange', refresh) }
  }, [])
  return <Context.Provider value={state}>{children}</Context.Provider>
}
