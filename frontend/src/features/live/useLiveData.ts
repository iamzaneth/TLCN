import { useSyncExternalStore } from 'react'
import { liveStore } from './transport'
const inactive = () => () => {}
export function useLiveData(active: boolean) {
  return useSyncExternalStore(active ? liveStore.subscribe : inactive, liveStore.getSnapshot, liveStore.getSnapshot)
}
