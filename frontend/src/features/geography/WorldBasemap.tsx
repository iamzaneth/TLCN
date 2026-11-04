import { memo, useEffect, useState } from 'react'
import { GeoJSON, Pane, type GeoJSONProps } from 'react-leaflet'
import type { PolylineOptions } from 'leaflet'

const worldStyle: PolylineOptions = {
  className: 'world-basemap-surface',
  color: '#b9cbbf', fillColor: '#f5f3e8', weight: .8, opacity: 1, fillOpacity: 1,
  // Retain the project's aligned country/province vertices.
  smoothFactor: 0,
}

let worldDataRequest: Promise<GeoJSONProps['data']> | undefined
function loadWorldCountries() {
  worldDataRequest ??= fetch(`${import.meta.env.BASE_URL}data/world-countries.geojson`, { signal: AbortSignal.timeout(15_000) })
    .then(async response => {
      if (!response.ok) throw new Error('Không thể tải bản đồ nền.')
      return await response.json() as GeoJSONProps['data']
    })
    .catch((error: unknown) => { worldDataRequest = undefined; throw error })
  return worldDataRequest
}

type BackgroundState = 'loading' | 'ready' | 'unavailable'

/** One shared local vector request; no labels, fonts, sprites or raster tiles. */
export const WorldBasemap = memo(function WorldBasemap({ attempt = 0, onState, tone }: { tone?: 'neutral' | 'original'; attempt?: number; onState?: (state: BackgroundState) => void }) {
  const [countries, setCountries] = useState<GeoJSONProps['data'] | null>(null)
  useEffect(() => {
    let active = true
    onState?.('loading')
    loadWorldCountries().then(data => {
      if (active) { setCountries(data); onState?.('ready') }
    }, () => { if (active) onState?.('unavailable') })
    return () => { active = false }
  }, [attempt, onState])
  if (!countries) return null
  return <Pane name="world-countries" className="world-basemap-layer pointer-events-none z-[200]">
    <GeoJSON data={countries} pane="world-countries" style={tone === 'original' ? { ...worldStyle, className: 'fill-map-land stroke-map-country-border', color: 'var(--color-map-country-border)', fillColor: 'var(--color-map-land)', weight: 1 } : tone === 'neutral' ? { ...worldStyle, color: '#d2dcda', fillColor: '#e8eeeb' } : worldStyle} interactive={false} bubblingMouseEvents={false}
      attribution='<a href="https://www.naturalearthdata.com/" target="_blank" rel="noopener noreferrer">Natural Earth</a>' />
  </Pane>
})
