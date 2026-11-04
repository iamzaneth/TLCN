import { useMapEvents } from 'react-leaflet'

/** Province paths stop propagation; controls and cards must never clear scope. */
export function MapBackgroundReset({ onReset }: { onReset?: () => void }) {
  useMapEvents({ click: event => {
    const target = event.originalEvent?.target
    if (target instanceof Element && target.closest('.leaflet-control, .leaflet-marker-icon, .leaflet-popup, .map-hover-card, path[role="button"]')) return
    onReset?.()
  } })
  return null
}
