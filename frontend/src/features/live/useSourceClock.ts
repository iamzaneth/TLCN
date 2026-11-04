import { useSyncExternalStore } from 'react'

let now = Date.now()
const listeners = new Set<() => void>()
let timer: ReturnType<typeof setInterval> | undefined
function tick() { now = Date.now(); listeners.forEach(listener => listener()) }
function reconcile() { if (document.visibilityState !== 'hidden') tick() }
function subscribe(listener: () => void) {
  listeners.add(listener)
  if (!timer) { now = Date.now(); timer = setInterval(tick, 60_000); document.addEventListener('visibilitychange', reconcile) }
  return () => { listeners.delete(listener); if (!listeners.size) { clearInterval(timer); timer = undefined; document.removeEventListener('visibilitychange', reconcile) } }
}
export function useSourceClock() { return useSyncExternalStore(subscribe, () => now, () => now) }
