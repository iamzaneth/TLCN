import { MapFrame } from '../../components/ui/Workspace'
import { point } from 'leaflet'
import { ProvinceInformation } from '../dashboard/components/ProvinceInformation'
import { aggregationLabel } from '../../utils/labels'
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { formatDateTime } from '../../utils/dates'
import { AttributionControl, MapContainer, Pane, useMap, ZoomControl } from 'react-leaflet'
import { useWorkspaceActive } from '../../services/workspaceActivity'
import { DataState } from '../../components/ui/DataState'
import { DashboardIcon } from '../../components/ui/DashboardIcon'
import { Button } from '../../components/ui/Button'
import type { DashboardMetadata, ProvinceCode, ProvinceSnapshot } from '../dashboard/types'
import { loadVietnamProvinceMapData, type ProvinceFeatureCollection } from './provinceMapData'
import { ProvinceBoundaryLayer } from './ProvinceBoundaryLayer'
import { MapHoverCard } from './MapHoverCard'
import { MapBackgroundReset } from './MapBackgroundReset'
import { WorldBasemap } from './WorldBasemap'
import { VIETNAM_MAP_BOUNDS, VIETNAM_MAP_CENTER, VIETNAM_MIN_ZOOM } from './vietnamMapViewport'

import { METRIC_META } from '../dashboard/model/dashboardSelectors'
import { getMapColorScale, MAP_METRIC_LABELS, type MapMetric } from './mapColorScale'
export type { MapMetric } from './mapColorScale'

interface VietnamProvinceMapProps {
  variant?: 'user' | 'admin'
  periodLabel?: string
  snapshotDate?: string | null
  provinceSnapshots: ProvinceSnapshot[]
  metadata?: DashboardMetadata | null
  metricMetadata?: DashboardMetadata['metrics']
  selectedProvinceCode?: ProvinceCode | 'all'
  metric?: MapMetric
  layerVisible?: boolean
  onProvinceSelect?: (province: ProvinceSnapshot) => void
  onClearProvince?: () => void
  onLayerVisibilityChange?: (visible: boolean) => void
}


// Leaflet creates these controls outside React; Tailwind descendant variants theme them.
const mapClasses = [
  'w-full border-t border-border bg-map-background font-sans',
  'motion-reduce:[&_*]:transition-none motion-reduce:[&_*]:animate-none',
  '[&_.leaflet-control-zoom]:overflow-hidden [&_.leaflet-control-zoom]:rounded-lg [&_.leaflet-control-zoom]:border [&_.leaflet-control-zoom]:border-border-strong [&_.leaflet-control-zoom]:shadow-control',
  '[&_.leaflet-control-zoom_a]:bg-surface [&_.leaflet-control-zoom_a]:text-[19px] [&_.leaflet-control-zoom_a]:font-normal [&_.leaflet-control-zoom_a]:text-secondary',
  '[&_.leaflet-control-zoom_a:hover]:bg-surface-subtle [&_.leaflet-control-zoom_a:hover]:text-accent',
  '[&_.leaflet-control-zoom_a:focus-visible]:outline-3 [&_.leaflet-control-zoom_a:focus-visible]:outline-offset-[-3px] [&_.leaflet-control-zoom_a:focus-visible]:outline-accent',
  '[&_.leaflet-control-zoom_a.leaflet-disabled]:bg-surface-subtle [&_.leaflet-control-zoom_a.leaflet-disabled]:text-muted [&_.leaflet-control-zoom_a.leaflet-disabled]:opacity-45',
  '[&_.leaflet-control-zoom-in]:border-b-border',
].join(' ')

// Dashboard placeholders and responsive columns can change the map's size
// without a window resize. Keep Leaflet's viewport aligned with its container.
export function MapSizeSync() {
  const map = useMap()
  const active = useWorkspaceActive()
  const overview = useRef(true)

  useEffect(() => {
    if (!active) return
    let frame = 0
    let syncing = false
    const fitOverview = () => {
      syncing = true
      map.stop()
      map.fitBounds(VIETNAM_MAP_BOUNDS, { padding: [16, 16], animate: false, maxZoom: map.getMinZoom() })
      syncing = false
    }
    const preserveUserView = () => { if (!syncing) overview.current = false }
    const constrainOverview = () => {
      if (syncing) return
      if (map.getZoom() <= map.getMinZoom() + .001) {
        overview.current = true
        fitOverview()
      }
    }
    const syncSize = () => {
      const container = map.getContainer()
      if (!container.clientWidth || !container.clientHeight) return
      const wasOverview = overview.current
      const zoom = map.getZoom()
      syncing = true
      map.invalidateSize({ animate: false, pan: true })
      // Match the national overview to this panel's actual dimensions. A fixed
      // global zoom floor either clips Vietnam on phones or exposes the world.
      // getBoundsZoom clamps to the current floor; release it while measuring
      // so a narrower panel can adopt its own smaller national-overview zoom.
      map.setMinZoom(0)
      const floor = map.getBoundsZoom(VIETNAM_MAP_BOUNDS, false, point(32, 32))
      map.setMinZoom(floor)
      if (wasOverview || zoom < floor) {
        map.fitBounds(VIETNAM_MAP_BOUNDS, { padding: [16, 16], animate: false, maxZoom: floor })
        overview.current = true
      }
      syncing = false
    }
    syncSize()
    map.on('dragstart zoomstart', preserveUserView)
    map.on('zoomend moveend', constrainOverview)
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(syncSize)
    })
    observer.observe(map.getContainer())
    return () => {
      observer.disconnect()
      cancelAnimationFrame(frame)
      map.off('dragstart zoomstart', preserveUserView)
      map.off('zoomend moveend', constrainOverview)
    }
  }, [map, active])

  return null
}

export const VietnamProvinceMap = memo(function VietnamProvinceMap({
  variant = 'user',
  periodLabel,
  snapshotDate,
  provinceSnapshots,
  metricMetadata,
  metadata,
  selectedProvinceCode = 'all',
  metric = 'aqi',
  layerVisible = true,
  onProvinceSelect,
  onClearProvince,
  onLayerVisibilityChange,
}: VietnamProvinceMapProps) {
  const active = useWorkspaceActive()
  const [geoJson, setGeoJson] = useState<ProvinceFeatureCollection | null>(null)
  const [error, setError] = useState<string | null>(null)
  const metricsByProvince = useMemo(() => new Map<string, ProvinceSnapshot>(provinceSnapshots.map((item) => [item.provinceCode, item])), [provinceSnapshots])

  const [hover, setHover] = useState<{ code: string; x: number; y: number } | null>(null)
  const popoverRef = useRef<HTMLDivElement>(null)
  const closing = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const keepHover = useCallback(() => clearTimeout(closing.current), [])
  const closeHover = useCallback(() => { clearTimeout(closing.current); setHover(null) }, [])
  const clearProvince = useCallback(() => { closeHover(); onClearProvince?.() }, [closeHover, onClearProvince])
  const leaveProvince = useCallback((nextTarget?: EventTarget | null) => {
    const popover = popoverRef.current
    if (nextTarget instanceof Node && popover?.contains(nextTarget)) return
    if (popover?.contains(document.activeElement)) return
    clearTimeout(closing.current)
    closing.current = setTimeout(closeHover, 160)
  }, [closeHover])
  const provinceHover = useCallback((province: ProvinceSnapshot, x: number, y: number) => {
    clearTimeout(closing.current)
    setHover(current => current?.code === province.provinceCode && current.x === x && current.y === y ? current : { code: province.provinceCode, x, y })
  }, [])
  const hovered = hover ? metricsByProvince.get(hover.code) : undefined
  const pointerAnchor = useMemo(() => hover ? { x: hover.x, y: hover.y } : null, [hover])
  useEffect(() => {
    if (!active) return
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') closeHover() }
    window.addEventListener('keydown', escape)
    return () => { clearTimeout(closing.current); window.removeEventListener('keydown', escape) }
  }, [active, closeHover])
  const concentrationScale = metric === 'aqi' ? undefined : metricMetadata?.[metric]?.mapScale
  const colorScale = useMemo(() => getMapColorScale(metric, concentrationScale), [metric, concentrationScale])
  const unit = metric === 'aqi' ? '' : metricMetadata?.[metric]?.unit ?? METRIC_META[metric].unit

  useEffect(() => {
    let isMounted = true
    loadVietnamProvinceMapData()
      .then((data) => { if (isMounted) setGeoJson(data) })
      .catch(() => { if (isMounted) setError('Không thể tải dữ liệu ranh giới tỉnh/thành.') })
    return () => { isMounted = false }
  }, [])

  return (
    <MapFrame className="flex flex-col" data-map-variant={variant} aria-label="Bản đồ chất lượng không khí Việt Nam">
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 bg-accent-soft/40 px-4 py-3">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-semibold text-heading"><span className="inline-flex rounded-lg bg-accent-soft p-1.5 text-accent"><DashboardIcon name="location" size="small" /></span>Việt Nam · {MAP_METRIC_LABELS[metric]}</h2>
          <p className="mt-1 text-xs text-muted">{periodLabel ?? 'Chọn một tỉnh để xem chi tiết'}</p>
          {snapshotDate && <p className="mt-1 text-xs text-muted">Mốc dữ liệu: {formatDateTime(snapshotDate, false, true)}</p>}
        </div>
        <Button aria-pressed={layerVisible} onClick={() => onLayerVisibilityChange?.(!layerVisible)}>
          <DashboardIcon name="layers" size="small" />{layerVisible ? 'Ẩn lớp dữ liệu' : 'Hiện lớp dữ liệu'}
        </Button>
      </div>

      <DataState className="flex-1" loading={!geoJson && !error} error={error}>
        {geoJson && (
          <MapContainer center={VIETNAM_MAP_CENTER} maxBounds={VIETNAM_MAP_BOUNDS} maxBoundsViscosity={1} zoom={5.35} minZoom={VIETNAM_MIN_ZOOM} zoomSnap={0.25} zoomDelta={0.5} bounceAtZoomLimits={false} maxZoom={19} scrollWheelZoom="center" attributionControl={false} zoomControl={false} className={`historical-province-map ${mapClasses} ${variant === 'user' ? 'h-[550px] min-[1440px]:h-[600px] max-[767px]:h-[450px]' : 'min-h-[420px] flex-1 lg:h-auto max-[1023px]:h-[400px] max-[767px]:min-h-[340px] max-[767px]:h-[340px]'}`}>
            <ZoomControl zoomInTitle="Phóng to" zoomOutTitle="Thu nhỏ" />
            <MapSizeSync />
            <MapBackgroundReset onReset={clearProvince} />
            <WorldBasemap tone="original" />
            <AttributionControl position="bottomright" prefix={false} />
            <Pane name="province-selection" className="pointer-events-none z-[450]" />
            <ProvinceBoundaryLayer stopClickPropagation onProvinceHover={provinceHover}
              onProvinceLeave={leaveProvince}
              data={geoJson}
              selectedProvinceCode={selectedProvinceCode}
              metric={metric}
              metricUnit={unit}
              colorScale={colorScale}
              layerVisible={layerVisible}
              metricsByProvince={metricsByProvince}
              onProvinceSelect={onProvinceSelect}
            />
            {active && hover && hovered && <MapHoverCard elementRef={popoverRef} role="region" label="Thông tin tỉnh trên bản đồ"
              width={296} className="province-map-popover" pointerAnchor={pointerAnchor} followPointer
              onEnter={keepHover} onLeave={leaveProvince} onEscape={closeHover}>
              <button className="absolute right-3 top-2 z-10 min-h-8 px-2 text-muted" aria-label="Đóng thông tin trên bản đồ" onClick={closeHover}>×</button>
              <ProvinceInformation province={hovered} metadata={metadata} detailHref={`/${variant}/province/${hovered.provinceCode}?${new URLSearchParams({ source: metadata?.source ?? '', timeline_id: metadata?.publishedTimelineId ?? '', compatibility_id: metadata?.compatibilityId ?? '' })}`} />
            </MapHoverCard>}
          </MapContainer>
        )}
      </DataState>

      <div className="flex shrink-0 flex-wrap gap-x-3 gap-y-1.5 border-t border-border px-4 py-2.5 text-[.7rem]" aria-label="Chú giải màu">
        <p className="basis-full font-medium text-secondary">{MAP_METRIC_LABELS[metric]} {unit && `(${unit})`}</p>
        {colorScale?.labels.map((label, index) => <span key={label} className="inline-flex items-center gap-1.5 text-secondary"><i className="size-3.5 shrink-0 rounded-sm" style={{ backgroundColor: colorScale.colors[index] }} />{colorScale.ranges[index]}</span>)}
        {!colorScale && <span className="inline-flex items-center gap-1.5 text-muted"><i className="size-2.5 rounded-sm bg-map-unclassified" />Có giá trị · chưa có thang nồng độ</span>}
        <span className="inline-flex items-center gap-1.5 text-muted"><i className="size-2.5 shrink-0 rounded-sm border border-map-province-border bg-map-province-fill" />Chưa có dữ liệu</span>
        <details className="basis-full text-muted"><summary className="cursor-pointer text-[.65rem]">{metric === 'aqi' ? 'Thang AQI ⓘ' : 'Thang nồng độ ⓘ'}</summary><p className="mt-1">{metric === 'aqi' ? 'Sáu mức chất lượng không khí theo thang AQI Việt Nam.' : `Màu thể hiện nồng độ, không phải phân loại mức nguy cơ sức khỏe. ${aggregationLabel(concentrationScale?.statistic)}`}</p></details>
      </div>
    </MapFrame>
  )
})
