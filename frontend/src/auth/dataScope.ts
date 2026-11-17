/** Memory-only namespace. API authorization is always decided by the server. */
let identity = '', token = '', expires = 0, epoch = 0
const listeners = new Set<() => void>()
export function updateDataScope(userId = '', role = '', accessToken = '', expiresAt = 0) {
  const next = userId && role ? `${userId}:${role}` : ''
  if (next !== identity || accessToken !== token) {
    identity = next; token = accessToken; epoch++
    listeners.forEach(listener => listener())
  }
  expires = expiresAt
}
export function protectedDataScope() {
  if (!identity || expires <= Date.now()) throw new Error('Phiên đã hết hạn. Vui lòng đăng nhập lại.')
  return `${identity}:${epoch}`
}
export function onDataScopeChange(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener) } }
