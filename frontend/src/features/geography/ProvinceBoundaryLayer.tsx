import { memo, useLayoutEffect, useRef } from 'react'
import { GeoJSON } from 'react-leaflet'
import type { Path, PolylineOptions } from 'leaflet'
import type { ProvinceSnapshot } from '../dashboard/types'
import type { ProvinceFeatureCollection } from './provinceMapData'
import { aqiLevel, concentrationColor, type MapColorScale, type MapMetric } from './mapColorScale'

interface ProvinceBoundaryLayerProps {
  stopClickPropagation?: boolean
  styleForProvince?: (code: string) => PolylineOptions
  basemap?: 'plain' | 'surface'
  data: ProvinceFeatureCollection
  selectedProvinceCode: string
  metricUnit: string
  metric: MapMetric
  colorScale: MapColorScale | null
  layerVisible: boolean
  metricsByProvince: Map<string, ProvinceSnapshot>
  onProvinceHover?: (province: ProvinceSnapshot, x: number, y: number, input?: 'pointer' | 'keyboard') => void
  onProvinceLeave?: (nextTarget: EventTarget | null) => void
  onProvinceSelect?: (province: ProvinceSnapshot) => void
}

const selectedProvinceStyle: PolylineOptions = {
  color: 'var(--color-map-selection)', weight: 3, opacity: 1, fill: false,
  lineCap: 'round', lineJoin: 'round', smoothFactor: 0,
}

function getProvinceStyle(metrics: ProvinceSnapshot | undefined, metric: MapMetric, layerVisible: boolean, colorScale: MapColorScale | null, basemap: 'plain' | 'surface'): PolylineOptions {
  const fillColor = (metric === 'aqi' ? aqiLevel(metrics?.aqi)?.color : concentrationColor(metrics?.[metric], colorScale)) ?? (metric !== 'aqi' && typeof metrics?.[metric] === 'number' && Number.isFinite(metrics[metric]) ? 'var(--color-map-unclassified)' : null)
  if ((!fillColor || !layerVisible) && basemap === 'surface') {
    // Keep transparent interiors interactive for province selection. Gray
    // no-data fills must not obscure the basemap.
    return { color: '#63837b', weight: .7, opacity: .55, fillColor: 'transparent', fillOpacity: 0, smoothFactor: 0, className: 'focus:outline-none focus-visible:stroke-map-selection focus-visible:stroke-3' }
  }
  if (!fillColor || !layerVisible) {
    return { color: 'var(--color-map-province-border)', fillColor: 'var(--color-map-province-fill)', fillOpacity: layerVisible ? .65 : .18, weight: 1, smoothFactor: 0, className: 'focus:outline-none focus-visible:stroke-map-selection focus-visible:stroke-3' }
  }
  return { color: 'var(--color-surface-subtle)', fillColor, fillOpacity: 1, weight: 1.2, smoothFactor: 0, className: 'focus:outline-none focus-visible:stroke-map-selection focus-visible:stroke-3' }
}

// Selection is controlled by the dashboard; province paths stay mounted during selection changes.
export const ProvinceBoundaryLayer = memo(function ProvinceBoundaryLayer({ stopClickPropagation = false, basemap = 'plain', data, selectedProvinceCode, metric, colorScale, layerVisible, metricsByProvince, styleForProvince, onProvinceSelect, onProvinceHover, onProvinceLeave }: ProvinceBoundaryLayerProps) {
  // Leaflet installs these native focus listeners once, before async snapshots
  // may arrive. Resolve their metrics/callbacks at focus time, not mount time.
  const interaction = useRef({ metricsByProvince, onProvinceHover, onProvinceLeave })
  useLayoutEffect(() => { interaction.current = { metricsByProvince, onProvinceHover, onProvinceLeave } }, [metricsByProvince, onProvinceHover, onProvinceLeave])
  const highlightedFeatures = data.features.filter((feature) =>
    (feature.properties.parentProvinceCode ?? feature.id) === selectedProvinceCode)

  return (
    <>
      {data.features.map((feature) => {
        const metrics = metricsByProvince.get(feature.properties.parentProvinceCode ?? feature.id)
        const selectProvince = () => {
          onProvinceSelect?.(metrics ?? {
            provinceCode: feature.properties.parentProvinceCode ?? feature.id,
            provinceName: feature.properties.parentProvinceName ?? feature.properties.name,
            aqi: null, status: null, pm25: null, pm10: null,
          })
        }

        return (
          <GeoJSON
            key={feature.id}
            data={feature}
            bubblingMouseEvents={!stopClickPropagation}
            style={styleForProvince?.(feature.properties.parentProvinceCode ?? feature.id) ?? getProvinceStyle(metrics, metric, layerVisible, colorScale, basemap)}
            onEachFeature={(_, layer) => {
              layer.on('add', () => {
                const element = (layer as Path).getElement()
                element?.setAttribute('tabindex', '0')
                element?.setAttribute('role', 'button')
                element?.setAttribute('aria-label', feature.properties.fullName)
                element?.addEventListener('focus', () => {
                  const current = interaction.current, rect = element.getBoundingClientRect()
                  const currentMetrics = current.metricsByProvince.get(feature.properties.parentProvinceCode ?? feature.id)
                  if (currentMetrics) current.onProvinceHover?.(currentMetrics, rect.right, rect.top, 'keyboard')
                })
                element?.addEventListener('blur', (event) => interaction.current.onProvinceLeave?.((event as FocusEvent).relatedTarget))
              })
            }}
            eventHandlers={{
              click: selectProvince,
              mouseover: (event) => { event.target.setStyle({ weight: 2.5, color: 'var(--color-map-selection)' }); if (metrics) onProvinceHover?.(metrics, event.originalEvent.clientX, event.originalEvent.clientY, 'pointer') },
              mouseout: (event) => { event.target.setStyle(styleForProvince?.(feature.properties.parentProvinceCode ?? feature.id) ?? getProvinceStyle(metrics, metric, layerVisible, colorScale, basemap)); onProvinceLeave?.(event.originalEvent.relatedTarget) },
              keydown: (event) => {
                if (event.originalEvent.key === 'Enter' || event.originalEvent.key === ' ') {
                  event.originalEvent.preventDefault()
                  event.originalEvent.stopPropagation()
                  selectProvince()
                }
              },
            }}
          >

          </GeoJSON>
        )
      })}
      {highlightedFeatures.map((highlightedFeature) => (
        <GeoJSON
          key={highlightedFeature.id}
          data={highlightedFeature}
          pane="province-selection"
          interactive={false}
          style={selectedProvinceStyle}
        />
      ))}
    </>
  )
})
