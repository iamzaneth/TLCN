import { createContext } from 'react'
import type { LiveLocation } from './types'

export const HistoryNavigation = createContext({
 preferStation: false,
 province: (code:string) => `/province/${encodeURIComponent(code)}?source=cams`,
 station: (location:LiveLocation) => `/station?${new URLSearchParams({source_key:location.source_key,location_id:location.id,name:location.display_name,live_source:location.source,...location.province_name ? {province_name:location.province_name} : {}})}`,
})
