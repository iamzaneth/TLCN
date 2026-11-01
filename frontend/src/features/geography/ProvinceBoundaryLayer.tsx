import { GeoJSON } from 'react-leaflet'
import type { Path, PolylineOptions } from 'leaflet'
import type { ProvinceSnapshot } from '../dashboard/types'
import type { ProvinceFeatureCollection } from './provinceMapData'
import { aqiLevel, concentrationColor, type MapColorScale, type MapMetric } from './mapColorScale'

interface ProvinceBoundaryLayerProps {
  data: ProvinceFeatureCollection
  selectedProvinceCode: string
  metricUnit: string
  metric: MapMetric
  colorScale: MapColorScale | null
  layerVisible: boolean
  metricsByProvince: Map<string, ProvinceSnapshot>
  onProvinceHover?: (province: ProvinceSnapshot, x: number, y: number) => void
  onProvinceLeave?: (nextTarget: EventTarget | null) => void
  onProvinceSelect?: (province: ProvinceSnapshot) => void
}

const selectedProvinceStyle: PolylineOptions = {
  color: 'var(--color-map-selection)', weight: 3, opacity: 1, fill: false,
  lineCap: 'round', lineJoin: 'round', smoothFactor: 0,
}

function getProvinceStyle(metrics: ProvinceSnapshot | undefined, metric: MapMetric, layerVisible: boolean, colorScale: MapColorScale | null): PolylineOptions {
  const fillColor = (metric === 'aqi' ? aqiLevel(metrics?.aqi)?.color : concentrationColor(metrics?.[metric], colorScale)) ?? (metric !== 'aqi' && typeof metrics?.[metric] === 'number' && Number.isFinite(metrics[metric]) ? 'var(--color-map-unclassified)' : null)
  if (!fillColor || !layerVisible) {
    return { color: 'var(--color-map-province-border)', fillColor: 'var(--color-map-province-fill)', fillOpacity: layerVisible ? .65 : .18, weight: 1, smoothFactor: 0, className: 'focus:outline-none focus-visible:stroke-map-selection focus-visible:stroke-3' }
  }
  return { color: 'var(--color-surface-subtle)', fillColor, fillOpacity: 1, weight: 1.2, smoothFactor: 0, className: 'focus:outline-none focus-visible:stroke-map-selection focus-visible:stroke-3' }
}

// Selection is controlled by the dashboard; province paths stay mounted during selection changes.
export function ProvinceBoundaryLayer({ data, selectedProvinceCode, metric, colorScale, layerVisible, metricsByProvince, onProvinceSelect, onProvinceHover, onProvinceLeave }: ProvinceBoundaryLayerProps) {
  const highlightedFeatures = data.features.filter((feature) =>
    (feature.properties.parentProvinceCode ?? feature.id) === selectedProvinceCode)

  return (
    <>
      {data.features.map((feature) => {
        const metrics = metricsByProvince.get(feature.properties.parentProvinceCode ?? feature.id)
        const selectProvince = () => {
          if (metrics) onProvinceSelect?.(metrics)
        }

        return (
          <GeoJSON
            key={feature.id}
            data={feature}
            style={getProvinceStyle(metrics, metric, layerVisible, colorScale)}
            onEachFeature={(_, layer) => {
              layer.on('add', () => {
                const element = (layer as Path).getElement()
                element?.setAttribute('tabindex', '0')
                element?.setAttribute('role', 'button')
                element?.setAttribute('aria-label', feature.properties.fullName)
                element?.addEventListener('focus', () => { const rect = element.getBoundingClientRect(); if (metrics) onProvinceHover?.(metrics, rect.right, rect.top) })
                element?.addEventListener('blur', (event) => onProvinceLeave?.((event as FocusEvent).relatedTarget))
              })
            }}
            eventHandlers={{
              click: selectProvince,
              mouseover: (event) => { event.target.setStyle({ weight: 2.5, color: 'var(--color-map-selection)' }); if (metrics) onProvinceHover?.(metrics, event.originalEvent.clientX, event.originalEvent.clientY) },
              mouseout: (event) => { event.target.setStyle(getProvinceStyle(metrics, metric, layerVisible, colorScale)); onProvinceLeave?.(event.originalEvent.relatedTarget) },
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
}
