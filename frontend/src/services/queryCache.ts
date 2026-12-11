export interface CachedValue<T> { data: T; etag?: string; bytes?: number }
interface Entry { value: CachedValue<unknown>; expires: number; bytes: number }
interface Flight { promise: Promise<CachedValue<unknown>>; controller: AbortController; subscribers: Set<symbol>; cancel?: ReturnType<typeof setTimeout> }
const utf8 = new TextEncoder()
export interface ReadOptions { signal?: AbortSignal; force?: boolean; ttl?: number; revalidate?: boolean }

/** Shared read lifecycle; aborting one view must not cancel another subscriber. */
export class QueryCache {
  private entries = new Map<string, Entry>()
  private pending = new Map<string, Flight>()
  private bytes = 0
  private epoch = 0
  private maxEntries: number
  private maxBytes: number
  constructor(maxEntries = 32, maxBytes = 32_000_000) { this.maxEntries = maxEntries; this.maxBytes = maxBytes }

  clear() {
    this.epoch++
    this.entries.clear(); this.bytes = 0
    for (const flight of this.pending.values()) { clearTimeout(flight.cancel); flight.controller.abort() }
    this.pending.clear()
  }

  read<T>(key: string, load: (signal: AbortSignal, previous?: CachedValue<T>) => Promise<CachedValue<T>>, options: ReadOptions = {}): Promise<T> {
    if (options.signal?.aborted) return Promise.reject(new DOMException('Yêu cầu đã bị hủy.', 'AbortError'))
    const cached = this.entries.get(key)
    if (!options.force && !options.revalidate && cached && cached.expires > Date.now()) {
      this.entries.delete(key); this.entries.set(key, cached)
      return Promise.resolve(cached.value.data as T)
    }
    let flight = this.pending.get(key)
    if (!flight || flight.controller.signal.aborted) {
      const controller = new AbortController(), epoch = this.epoch
      const previous = !options.force ? cached?.value as CachedValue<T> | undefined : undefined
      const promise = Promise.resolve().then(() => load(controller.signal, previous)).then(value => {
        if (controller.signal.aborted || epoch !== this.epoch) throw new DOMException('Yêu cầu đã bị hủy.', 'AbortError')
        const bytes = value === cached?.value ? cached.bytes : value.bytes ?? utf8.encode(JSON.stringify(value.data)).byteLength * 2
        const old = this.entries.get(key)
        if (old) { this.bytes -= old.bytes; this.entries.delete(key) }
        if (bytes <= this.maxBytes) {
          this.entries.set(key, { value, expires: Date.now() + (options.ttl ?? 15_000), bytes }); this.bytes += bytes
          while (this.entries.size > this.maxEntries || this.bytes > this.maxBytes) {
            const oldest = this.entries.keys().next().value!
            this.bytes -= this.entries.get(oldest)!.bytes; this.entries.delete(oldest)
          }
        }
        return value
      }).catch((error: unknown) => {
        if (epoch === this.epoch && this.pending.get(key)?.controller === controller && !controller.signal.aborted) {
          const old = this.entries.get(key)
          if (old) { this.bytes -= old.bytes; this.entries.delete(key) }
        }
        throw error
      }).finally(() => { if (this.pending.get(key)?.controller === controller) this.pending.delete(key) })
      flight = { promise, controller, subscribers: new Set() }; this.pending.set(key, flight)
    }
    clearTimeout(flight.cancel)
    const current = flight, token = Symbol()
    current.subscribers.add(token)
    return new Promise<T>((resolve, reject) => {
      let settled = false
      const release = () => {
        options.signal?.removeEventListener('abort', abort)
        current.subscribers.delete(token)
        if (!current.subscribers.size && this.pending.get(key) === current) current.cancel = setTimeout(() => current.controller.abort(), 25)
      }
      const abort = () => { if (!settled) { settled = true; release(); reject(new DOMException('Yêu cầu đã bị hủy.', 'AbortError')) } }
      options.signal?.addEventListener('abort', abort, { once: true })
      current.promise.then(value => { if (!settled) { settled = true; release(); resolve(value.data as T) } }, (error: unknown) => { if (!settled) { settled = true; release(); reject(error) } })
    })
  }
}
