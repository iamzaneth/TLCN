import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import type { Session, User } from '@supabase/supabase-js'
import { supabase } from './client'
import { ProfileSessionCache, type Profile, type Role } from './profileSession'
import { updateDataScope } from './dataScope'

export type { Profile, Role } from './profileSession'
type AuthState = { session: Session | null; user: User | null; profile: Profile | null; role: Role | null; loading: boolean; isAuthenticated: boolean; error: string | null }
const initial: AuthState = { session: null, user: null, profile: null, role: null, loading: true, isAuthenticated: false, error: null }
const Context = createContext<AuthState>(initial)
const profileCache = new ProfileSessionCache(() => {
  try { return window.sessionStorage } catch { return null }
}, `clkk.profile.v1:${import.meta.env.VITE_SUPABASE_URL ?? ''}`)
// The hook and provider intentionally share this context.
// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => useContext(Context)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>(() => supabase ? initial : { ...initial, loading: false, error: 'Hệ thống xác thực chưa sẵn sàng.' })
  useEffect(() => {
    if (!supabase) return
    const client = supabase
    let active = true, generation = 0, needsVerification = false
    let verificationTimer: ReturnType<typeof setTimeout> | undefined
    let expiryTimer: ReturnType<typeof setTimeout> | undefined

    const apply = async (session: Session | null, version: number, force = false) => {
      if (!active || version !== generation) return
      clearTimeout(verificationTimer)
      clearTimeout(expiryTimer)
      if (!session) {
        updateDataScope()
        needsVerification = false
        profileCache.clear()
        setState({ ...initial, loading: false })
        return
      }
      // Only Supabase restores/refreshes credentials. The cached profile controls UI;
      // each privileged backend endpoint still validates the token and current role.
      setState(current => current.isAuthenticated && current.user?.id === session.user.id
        && (current.session?.expires_at ?? 0) * 1000 > Date.now()
        ? { ...current, session, user: session.user }
        : { ...initial, loading: true })
      expiryTimer = setTimeout(() => {
        if (!active || version !== generation) return
        profileCache.clear()
        updateDataScope()
        setState({ ...initial, loading: false, error: 'Phiên đã hết hạn. Vui lòng đăng nhập lại.' })
      }, Math.max(0, (session.expires_at ?? 0) * 1000 - Date.now()))
      try {
        const verified = await profileCache.get(session, async () => {
          const { data, error } = await client.from('profiles').select('id,full_name,role,is_active').eq('id', session.user.id).abortSignal(AbortSignal.timeout(20_000)).maybeSingle()
          if (error) throw new Error('Không thể xác minh hồ sơ. Vui lòng thử lại.')
          return data ? { ...data, full_name: data.full_name ?? null } : data
        }, force || needsVerification)
        if (!active || version !== generation) return
        needsVerification = false
        updateDataScope(session.user.id, verified.profile.role, session.access_token, (session.expires_at ?? 0) * 1000)
        setState({ session, user: session.user, profile: verified.profile, role: verified.profile.role, loading: false, isAuthenticated: true, error: null })
        verificationTimer = setTimeout(() => refresh(false), Math.max(100, verified.expiresAt - Date.now() + 1))
      } catch (error) {
        if (!active || version !== generation) return
        updateDataScope()
        setState({ ...initial, loading: false, error: error instanceof Error ? error.message : 'Không thể khôi phục phiên.' })
      }
    }
    const refresh = (force = true) => {
      if (!active || document.visibilityState !== 'visible') return
      if (force) needsVerification = true
      const version = ++generation
      void client.auth.getSession().then(({ data, error }) => {
        if (error) throw error
        return apply(data.session, version, force)
      }).catch(() => {
        if (!active || version !== generation) return
        profileCache.clear()
        updateDataScope()
        setState({ ...initial, loading: false, error: 'Không thể khôi phục phiên. Vui lòng đăng nhập lại.' })
      })
    }
    // Defer work until Supabase releases its auth lock. INITIAL_SESSION and
    // SIGNED_IN for the same access token share cache/in-flight profile requests.
    const { data: listener } = client.auth.onAuthStateChange((event, session) => {
      const version = ++generation
      if (event === 'SIGNED_OUT') { profileCache.clear(); updateDataScope() }
      setTimeout(() => { void apply(session, version) }, 0)
    })
    const visible = () => refresh(true)
    const denied = () => { updateDataScope(); refresh(true) }
    const rejected = () => {
      ++generation
      clearTimeout(verificationTimer)
      clearTimeout(expiryTimer)
      profileCache.clear()
      updateDataScope()
      setState({ ...initial, loading: false, error: 'Phiên không còn hợp lệ. Vui lòng đăng nhập lại.' })
      void client.auth.signOut({ scope: 'local' })
    }
    document.addEventListener('visibilitychange', visible)
    window.addEventListener('auth:permission-denied', denied)
    window.addEventListener('auth:session-rejected', rejected)
    return () => {
      active = false
      generation++
      clearTimeout(verificationTimer)
      clearTimeout(expiryTimer)
      listener.subscription.unsubscribe()
      document.removeEventListener('visibilitychange', visible)
      window.removeEventListener('auth:permission-denied', denied)
      window.removeEventListener('auth:session-rejected', rejected)
    }
  }, [])
  return <Context.Provider value={state}>{children}</Context.Provider>
}
