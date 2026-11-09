import { createContext } from 'react'
import type { LiveLocation } from './types'

export const HistoryNavigation = createContext({
 preferStation: false,
 province: (code:string) => `/province/${encodeURIComponent(code)}?source=cams`,
 station: (location:LiveLocation) => `/station?${new URLSearchParams({source_key:location.source_key,name:location.display_name})}`,
})
