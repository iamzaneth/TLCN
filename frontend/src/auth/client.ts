import { createClient } from '@supabase/supabase-js'

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string | undefined
function isPublicKey(value: string) {
  if (value.startsWith('sb_publishable_')) return true
  try { return JSON.parse(atob(value.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).role === 'anon' } catch { return false }
}
export const supabase = (() => {
  if (!url || !key || !isPublicKey(key)) return null
  try { return createClient(url, key, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true } }) } catch { return null }
})()

let refreshInFlight: ReturnType<NonNullable<typeof supabase>['auth']['refreshSession']> | null = null

export async function authenticatedFetch(input: RequestInfo | URL, init: RequestInit = {}) {
  const { data } = await supabase?.auth.getSession() ?? { data: { session: null } }
  const request = new Request(input, init)
  const send = (token?: string) => {
    const copy = request.clone()
    if (token) copy.headers.set('Authorization', `Bearer ${token}`)
    return fetch(copy)
  }
  let response = await send(data.session?.access_token)
  // Retry an expired access token once, sharing refresh across concurrent calls.
  // Supabase owns rotation/storage of the refresh token; no extra cookie/token copy.
  if (response.status === 401 && data.session && supabase) {
    try {
      const latest = await supabase.auth.getSession()
      if (latest.data.session && latest.data.session.access_token !== data.session.access_token) {
        response = await send(latest.data.session.access_token)
      } else {
        if (!refreshInFlight) {
          const pending = supabase.auth.refreshSession()
          refreshInFlight = pending
          void pending.finally(() => { if (refreshInFlight === pending) refreshInFlight = null }).catch(() => {})
        }
        const refreshed = await refreshInFlight
        if (!refreshed.error && refreshed.data.session) response = await send(refreshed.data.session.access_token)
      }
    } catch { /* The original 401 remains authoritative. */ }
    if (response.status === 401) window.dispatchEvent(new Event('auth:session-rejected'))
  }
  if (response.status === 403) window.dispatchEvent(new Event('auth:permission-denied'))
  return response
}
