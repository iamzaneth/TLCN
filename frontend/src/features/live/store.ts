import { liveErrorMessage } from './errors'
import { acceptEvent, ageLocations } from './model'
import type { Connection, LiveState, LocationResponse } from './types'

export interface LiveTransport {
  load: (signal: AbortSignal, refresh: boolean) => Promise<LocationResponse>
  connect: (event: (row: unknown) => void, status: (state: Connection) => void, reconcile: () => void) => () => void
  visible: () => boolean
  visibility: (callback: () => void) => () => void
  network?: (callback: (online: boolean) => void) => () => void
}

/** One lifecycle for the whole dashboard. Realtime is a hint; only API results become data. */
export class LiveStore {
  private state: LiveState = { locations: [], generated: null, loading: true, error: null, connection: 'connecting' }
  private listeners = new Set<() => void>()
  private versions = new Map<string, bigint>()
  private controller?: AbortController
  private disconnect?: () => void
  private unwatch?: () => void
  private unnetwork?: () => void
  private poll?: ReturnType<typeof setInterval>
  private debounce?: ReturnType<typeof setTimeout>
  private stopTimer?: ReturnType<typeof setTimeout>
  private retry?: ReturnType<typeof setTimeout>
  private reconcileAttempts = 0
  private trailing = false
  private trailingForce = false
  private running = false
  private transport: LiveTransport
  private pollMs: number
  constructor(transport: LiveTransport, pollMs = 60_000) { this.transport = transport; this.pollMs = pollMs }
  getSnapshot = () => this.state
  private update(change: Partial<LiveState>) { this.state = { ...this.state, ...change }; this.listeners.forEach(l => l()) }
  subscribe = (listener: () => void) => {
    clearTimeout(this.stopTimer)
    this.listeners.add(listener)
    if (!this.running) this.start()
    return () => {
      this.listeners.delete(listener)
      if (!this.listeners.size) this.stopTimer = setTimeout(() => this.stop(), 50)
    }
  }
  refresh = (force = true) => {
    if (!this.running || !this.transport.visible()) return
    if (this.controller) { this.trailing = true; this.trailingForce ||= force; return }
    if (this.state.locations.length) this.update({ locations: ageLocations(this.state.locations) })
    const controller = new AbortController()
    this.controller = controller
    this.transport.load(controller.signal, force).then(result => {
      if (!controller.signal.aborted && this.running) {
        const loading = !result.locations.length && Object.values(result.cache ?? {}).some(c => c.state === 'loading' || c.state === 'cold')
        this.update({ locations: ageLocations(result.locations), cache: result.cache, summary: result.summary, providers: result.providers ?? [], generated: result.generated_at_utc, loading, error: null })
        clearTimeout(this.retry)
        // A direct browser subscription may beat the worker refresh. Follow a
        // pending generation briefly; the relay also sends a post-publish hint.
        if (Object.values(result.cache ?? {}).some(c => c.state === 'refreshing' || c.state === 'loading' || c.revalidation_pending) && this.reconcileAttempts++ < 30) {
          this.retry = setTimeout(() => this.refresh(false), Math.min(1000 * 2 ** Math.floor((this.reconcileAttempts - 1) / 5), 5000))
        } else this.reconcileAttempts = 0
      }
    }).catch(error => {
      if (!controller.signal.aborted && this.running) this.update({ loading: false, error: liveErrorMessage(error, this.state.locations.length > 0) })
    }).finally(() => {
      if (this.controller === controller) {
        this.controller = undefined
        if (this.trailing && this.running) { const force = this.trailingForce; this.trailing = this.trailingForce = false; this.refresh(force) }
      }
    })
  }
  private open() {
    this.disconnect?.()
    this.disconnect = this.transport.connect(row => {
      if (!acceptEvent(row, this.versions)) return
      this.update({ lastEvent: new Date().toISOString() })
      // Coalesce bursts from a finalized run without extending the delay indefinitely.
      if (!this.debounce) this.debounce = setTimeout(() => { this.debounce = undefined; this.refresh() }, 500)
    }, connection => {
      this.update({ connection })
      if (connection === 'connected') this.refresh() // closes the initial fetch/subscription gap and reconnect gap
    }, () => this.refresh(false))
  }
  private start() {
    this.running = true
    this.unnetwork = this.transport.network?.(online => {
      if (online && this.transport.visible()) { this.open(); this.refresh() }
      else if (!online) { this.disconnect?.(); this.disconnect = undefined; this.update({ connection: 'reconnecting' }) }
    })
    this.unwatch = this.transport.visibility(() => {
      if (this.transport.visible()) { this.open(); this.refresh() }
      else { this.disconnect?.(); this.disconnect = undefined; this.update({ connection: 'paused' }) }
    })
    if (this.transport.visible()) { this.refresh(false); this.open() }
    else this.update({ connection: 'paused' })
    // Anti-entropy reconciliation also covers missed/duplicated events and ages cached data.
    this.poll = setInterval(() => this.refresh(false), this.pollMs)
  }
  private stop() {
    this.running = false
    this.controller?.abort(); this.controller = undefined; this.trailing = this.trailingForce = false; this.reconcileAttempts = 0
    this.disconnect?.(); this.disconnect = undefined; this.unwatch?.(); this.unnetwork?.()
    clearInterval(this.poll); clearTimeout(this.retry); clearTimeout(this.debounce); this.debounce = undefined
  }
}
