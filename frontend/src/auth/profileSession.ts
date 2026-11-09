/** A short-lived UI snapshot, never an authorization decision for an API. */
export type Role = 'user' | 'expert' | 'admin'
export type Profile = { id: string; full_name: string | null; role: Role; is_active: boolean }
export type SessionIdentity = { user: { id: string }; access_token: string; expires_at?: number }
export const PROFILE_CACHE_TTL = 5 * 60_000
interface CachedProfile { version: 1; userId: string; tokenFingerprint: string; verifiedAt: number; expiresAt: number; profile: Profile }
interface StorageLike { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void }
export interface VerifiedProfile { profile: Profile; expiresAt: number }

export function isProfile(value: unknown, userId: string): value is Profile {
  if (!value || typeof value !== 'object') return false
  const p = value as Partial<Profile>
  return p.id === userId && p.is_active === true && ['user', 'expert', 'admin'].includes(p.role ?? '')
    && (p.full_name === null || typeof p.full_name === 'string')
}

export class ProfileSessionCache {
  private pending = new Map<string, Promise<VerifiedProfile>>()
  private activeToken: string | null = null
  private epoch = 0
  private storage: () => StorageLike | null
  readonly key: string
  private now: () => number
  private fingerprint: (token: string) => Promise<string | null>
  constructor(
    storage: () => StorageLike | null,
    key: string,
    now: () => number = Date.now,
    fingerprint: (token: string) => Promise<string | null> = async token => {
      if (!globalThis.crypto?.subtle) return null
      const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(token))
      return Array.from(new Uint8Array(digest), x => x.toString(16).padStart(2, '0')).join('')
    },
  ) {
    this.storage = storage
    this.key = key
    this.now = now
    this.fingerprint = fingerprint
  }

  clear() {
    this.epoch++
    this.activeToken = null
    this.pending.clear()
    try { this.storage()?.removeItem(this.key) } catch { /* Browser storage may be disabled. */ }
  }

  async get(session: SessionIdentity, load: () => Promise<unknown>, force = false): Promise<VerifiedProfile> {
    const now = this.now(), expiry = (session.expires_at ?? 0) * 1000
    if (!session.access_token || !session.user.id || !Number.isFinite(expiry) || expiry <= now) {
      this.clear()
      throw new Error('Phiên đã hết hạn. Vui lòng đăng nhập lại.')
    }
    const epoch = this.epoch
    this.activeToken = session.access_token
    const hash = await this.fingerprint(session.access_token).catch(() => null)
    if (this.epoch !== epoch || this.activeToken !== session.access_token) throw new Error('Phiên đã thay đổi. Vui lòng thử lại.')
    const identity = `${session.user.id}:${hash ?? session.access_token}` // In memory only when Web Crypto is unavailable.
    const pending = this.pending.get(identity)
    if (pending) return pending
    if (!force && hash) {
      try {
        const entry = JSON.parse(this.storage()?.getItem(this.key) ?? 'null') as CachedProfile | null
        if (entry?.version === 1 && entry.userId === session.user.id && entry.tokenFingerprint === hash
          && Number.isFinite(entry.verifiedAt) && entry.verifiedAt <= now
          && Number.isFinite(entry.expiresAt) && entry.expiresAt > now
          && entry.expiresAt <= Math.min(expiry, entry.verifiedAt + PROFILE_CACHE_TTL)
          && isProfile(entry.profile, session.user.id)) return { profile: entry.profile, expiresAt: entry.expiresAt }
      } catch { /* Ignore malformed/blocked UI storage and query the authoritative profile. */ }
    }
    const request = Promise.resolve().then(load).then(value => {
      if (!isProfile(value, session.user.id)) throw new Error('Hồ sơ không khả dụng hoặc tài khoản đã bị vô hiệu hóa.')
      const verifiedAt = this.now(), expiresAt = Math.min(expiry, verifiedAt + PROFILE_CACHE_TTL)
      if (expiresAt <= verifiedAt) throw new Error('Phiên đã hết hạn. Vui lòng đăng nhập lại.')
      // A late response must not resurrect a signed-out or replaced session.
      if (this.epoch === epoch && this.activeToken === session.access_token && hash) {
        const entry: CachedProfile = { version: 1, userId: session.user.id, tokenFingerprint: hash, verifiedAt, expiresAt, profile: value }
        try { this.storage()?.setItem(this.key, JSON.stringify(entry)) } catch { /* Keep login working without storage. */ }
      }
      return { profile: value, expiresAt }
    }).catch(error => {
      if (this.epoch === epoch && this.activeToken === session.access_token) {
        try { this.storage()?.removeItem(this.key) } catch { /* Storage may be disabled. */ }
      }
      throw error
    }).finally(() => { if (this.pending.get(identity) === request) this.pending.delete(identity) })
    this.pending.set(identity, request)
    return request
  }
}
