import { createClient, type RealtimeChannel } from '@supabase/supabase-js'
import { LiveRequestError } from './errors'
import { LiveStore } from './store'
import type { Connection, LocationResponse } from './types'

export async function liveRead<T>(path: string, signal: AbortSignal): Promise<T> {
  try {
    const response = await fetch(`/api/${path}`, { signal: AbortSignal.any([signal, AbortSignal.timeout(45_000)]), cache: 'no-store' })
    if (!response.ok) {
      const body = await response.json().catch(() => null)
      const known = ['database_not_configured','database_connection_failed','database_query_failed','boundary_unavailable']
      throw new LiveRequestError(known.includes(body?.code) ? body.code : 'unavailable', response.status)
    }
    try { return await response.json() as T } catch { throw new LiveRequestError('invalid_response', response.status) }
  } catch (error) {
    if (error instanceof LiveRequestError) throw error
    if (error instanceof DOMException && error.name === 'TimeoutError') throw new LiveRequestError('timeout')
    throw error
  }
}
function publicKey(key: string) {
  if (key.startsWith('sb_publishable_')) return true
  try { return JSON.parse(atob(key.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).role === 'anon' } catch { return false }
}

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string | undefined
function createPublicClient() {
  // An invalid or unused Realtime configuration must never break API loading.
  if (import.meta.env.VITE_LIVE_REALTIME_TRANSPORT === 'relay' || !url || !key || !publicKey(key)) return null
  try {
    return createClient(url, key, {
      auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
      realtime: { reconnectAfterMs: attempt => Math.min(1000 * 2 ** Math.min(attempt, 6), 60_000) },
    })
  } catch { return null }
}
const client = createPublicClient()

function connectRelay(onEvent: (row: unknown) => void, onState: (state: Connection) => void, reconcile: () => void) {
  const stream = new EventSource('/api/live/events')
  onState('connecting')
  stream.addEventListener('connection', event => {
    try {
      const message = JSON.parse((event as MessageEvent).data)
      if (['connecting','connected','reconnecting','polling'].includes(message.state)) onState(message.state)
    } catch { onState('reconnecting') }
  })
  stream.addEventListener('change', event => { try { onEvent(JSON.parse((event as MessageEvent).data)) } catch { /* malformed hints never become measurements */ } })
  stream.addEventListener('ready', reconcile)
  stream.onerror = () => onState('reconnecting')
  return () => stream.close()
}

function connect(onEvent: (row: unknown) => void, onState: (state: Connection) => void, reconcile: () => void) {
  if (import.meta.env.VITE_LIVE_REALTIME_TRANSPORT === 'relay') return connectRelay(onEvent, onState, reconcile)
  if (!client) { onState('polling'); return () => {} }
  let closed = false
  let attempts = 0
  let timer: ReturnType<typeof setTimeout> | undefined
  let channel: RealtimeChannel | undefined
  let generation = 0
  const open = () => {
    if (closed) return
    const current = ++generation
    onState(attempts ? 'reconnecting' : 'connecting')
    channel = client.channel('tlcn-live-notifications')
      .on('postgres_changes', { event: '*', schema: 'public', table: 'live_location_events' }, payload => onEvent(payload.new))
      .subscribe(status => {
        if (closed || current !== generation) return
        if (status === 'SUBSCRIBED') { clearTimeout(timer); timer = undefined; attempts = 0; onState('connected') }
        else if (['CHANNEL_ERROR', 'TIMED_OUT', 'CLOSED'].includes(status)) {
          onState('reconnecting')
          if (timer) return
          timer = setTimeout(() => {
            timer = undefined
            ++generation
            const old = channel; channel = undefined
            // Remove the old lifecycle before creating its replacement.
            if (old) void client.removeChannel(old).then(() => open())
            else open()
          }, Math.min(1000 * 2 ** Math.min(attempts++, 6), 60_000))
        }
      })
  }
  open()
  return () => { closed = true; clearTimeout(timer); if (channel) void client.removeChannel(channel) }
}

let snapshot: LocationResponse | undefined
let snapshotEtag: string | null = null
async function loadSnapshot(signal: AbortSignal, refresh: boolean): Promise<LocationResponse> {
  const response = await fetch(`/api/live/locations?limit=1000&refresh=${refresh}`, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(45_000)]), cache: 'no-cache',
    headers: snapshot && snapshotEtag ? { 'If-None-Match': snapshotEtag } : {},
  })
  let diagnostics: LocationResponse['cache']
  try {
    const value = JSON.parse(response.headers.get('X-Live-Cache') ?? 'null')
    if (value && typeof value === 'object' && Object.values(value).every(c => c && typeof c === 'object' && 'state' in c && typeof c.state === 'string')) diagnostics = value
  } catch { /* Missing diagnostics never replace verified measurements. */ }
  if (response.status === 304 && snapshot) {
    snapshot = { ...snapshot, cache: diagnostics ?? snapshot.cache, generated_at_utc: new Date().toISOString(),
      summary: snapshot.summary ? { ...snapshot.summary, cache: diagnostics ?? snapshot.summary.cache } : undefined }
    return { ...snapshot, locations: [...snapshot.locations] }
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new LiveRequestError(body?.code ?? 'unavailable', response.status)
  }
  snapshot = await response.json() as LocationResponse
  snapshotEtag = response.headers.get('ETag')
  return { ...snapshot, locations: [...snapshot.locations] }
}

export const liveStore = new LiveStore({
  async load(signal, refresh) {
    const result = await loadSnapshot(signal, refresh)
    if (!Array.isArray(result.locations) || !Number.isFinite(result.total) || result.total > 2000) throw new LiveRequestError('invalid_response')
    if (result.total > 1000) {
      const page = await liveRead<LocationResponse>('live/locations?limit=1000&offset=1000', signal)
      result.locations.push(...page.locations)
    }
    return result
  },
  connect,
  visible: () => document.visibilityState !== 'hidden',
  network(callback) {
    const online = () => callback(true), offline = () => callback(false)
    window.addEventListener('online', online); window.addEventListener('offline', offline)
    return () => { window.removeEventListener('online', online); window.removeEventListener('offline', offline) }
  },
  visibility(callback) { document.addEventListener('visibilitychange', callback); return () => document.removeEventListener('visibilitychange', callback) },
})
