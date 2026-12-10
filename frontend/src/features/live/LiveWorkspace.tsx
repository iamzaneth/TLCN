import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { Button } from '../../components/ui/Button'
import { DashboardIcon } from '../../components/ui/DashboardIcon'
import { MapOverlayContext } from '../geography/mapOverlayContext'
import { LiveDetailPanel } from './LiveDetailPanel'
import { LiveMap, type LiveMapControls } from './LiveMap'
import type { ExplorerProvince } from './locationGroups'
import type { LiveLocation } from './types'
import { ProvinceHistoryPanel } from './ProvinceHistoryPanel'
import { AirQualityInsight } from './AirQualityInsight'
import { EmissionContextPanel, type ClimateTraceSource } from './EmissionContextPanel'

/** One mounted map and detail reader in both layouts; fullscreen is viewport-sized. */
export function LiveWorkspace({ expert = false, variant, directoryId, loading = false, admin, active, locations, allLocations, provinces, province, selected, selectedProvince, onSelect, onProvince, onClearProvince, onClose }: {
  expert?: boolean; variant?: 'public'; directoryId?: string; loading?: boolean; admin: boolean; active: boolean; locations: LiveLocation[]; allLocations: LiveLocation[]; province: string; selected: LiveLocation | null; selectedProvince: ExplorerProvince | null
  provinces: ExplorerProvince[]
  onSelect: (id: string) => void; onProvince: (code: string) => void; onClearProvince: () => void; onClose: () => void
}) {
  const [root, setRoot] = useState<HTMLElement | null>(null)
  const [maximized, setMaximized] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [emissionLayer, setEmissionLayer] = useState<{ rows: ClimateTraceSource[]; enabled: boolean; center?: [number, number]; radius?: number }>({ rows: [], enabled: false })
  const controls = useRef<LiveMapControls>(null)
  const detailReturnFocus = useRef<HTMLElement | null>(null)
  const localDrawerId = useId()
  const drawerId = directoryId ?? localDrawerId
  const workspaceId = useId()
  const fullscreen = active && maximized
  const closeDrawer = useCallback(() => {
    controls.current?.closePreview()
    setDrawerOpen(false)
    const previous = detailReturnFocus.current
    if (previous?.isConnected && root?.contains(previous)) previous.focus({ preventScroll: true })
    else root?.querySelector<HTMLElement>('.live-map')?.focus({ preventScroll: true })
  }, [root])
  const openDrawer = useCallback(() => {
    detailReturnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    controls.current?.closePreview()
    setDrawerOpen(true)
  }, [])
  const revealMobile = useCallback(() => {
    if (variant === 'public' && matchMedia('(max-width: 799px)').matches) {
      requestAnimationFrame(() => document.getElementById(drawerId)?.scrollIntoView({ block: 'start' }))
    }
  }, [drawerId, variant])
  const select = useCallback((id: string) => {
    root?.querySelector('.live-detail-stack')?.scrollTo({ top: 0 })
    onSelect(id)
    if (fullscreen) openDrawer()
    else revealMobile()
  }, [onSelect, fullscreen, openDrawer, revealMobile, root])
  const selectProvince = useCallback((code: string) => {
    onProvince(code)
    if (fullscreen) openDrawer()
    else revealMobile()
  }, [onProvince, fullscreen, openDrawer, revealMobile])
  const updateEmissionLayer = useCallback((rows: ClimateTraceSource[], enabled: boolean, center?: [number, number], radius?: number) => {
    setEmissionLayer({ rows: rows.slice(0, 500), enabled, center, radius })
  }, [])
  const toggle = useCallback(() => {
    controls.current?.closePreview()
    setDrawerOpen(false)
    setMaximized(value => !value)
  }, [])
  useEffect(() => {
    const navigate = () => { setMaximized(false); setDrawerOpen(false) }
    window.addEventListener('popstate', navigate)
    return () => window.removeEventListener('popstate', navigate)
  }, [])
  useEffect(() => {
    const modal = document.getElementById(workspaceId)
    if (!fullscreen || !modal) return
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const scroll = { x: window.scrollX, y: window.scrollY }
    const html = document.documentElement
    const original = { overflow: document.body.style.overflow, padding: document.body.style.paddingRight, gutter: html.style.scrollbarGutter, rootOverflow: html.style.overflow }
    const scrollbar = window.innerWidth - document.documentElement.clientWidth
    const padding = getComputedStyle(document.body).paddingRight
    html.style.scrollbarGutter = 'auto'
    html.style.overflow = 'hidden'
    document.body.style.overflow = 'hidden'
    if (scrollbar > 0) document.body.style.paddingRight = `calc(${padding} + ${scrollbar}px)`
    // Inert only siblings along the ancestor path, never the map or its cards.
    const background: [HTMLElement, boolean][] = []
    let branch: HTMLElement = modal
    while (branch.parentElement) {
      for (const node of branch.parentElement.children) {
        if (node !== branch && node instanceof HTMLElement) { background.push([node, node.inert]); node.inert = true }
      }
      if (branch.parentElement === document.body) break
      branch = branch.parentElement
    }
    const containFocus = (event: FocusEvent) => {
      if (event.target instanceof Node && !modal.contains(event.target)) modal.querySelector<HTMLElement>('[data-fullscreen-toggle]')?.focus({ preventScroll: true })
    }
    document.addEventListener('focusin', containFocus)
    modal.querySelector<HTMLElement>('[data-fullscreen-toggle]')?.focus({ preventScroll: true })
    return () => {
      document.removeEventListener('focusin', containFocus)
      for (const [node, inert] of background) node.inert = inert
      html.style.scrollbarGutter = original.gutter
      html.style.overflow = original.rootOverflow
      document.body.style.overflow = original.overflow
      document.body.style.paddingRight = original.padding
      if (modal.isConnected && !modal.closest('[hidden]')) {
        window.scrollTo(scroll.x, scroll.y)
        if (before?.isConnected) before.focus({ preventScroll: true })
      }
    }
  }, [fullscreen, workspaceId])
  useEffect(() => {
    if (!fullscreen || !drawerOpen || !root) return
    const frame = requestAnimationFrame(() => root.querySelector<HTMLElement>('[data-drawer-close]')?.focus({ preventScroll: true }))
    return () => cancelAnimationFrame(frame)
  }, [fullscreen, drawerOpen, root])
  const keyboard = (event: KeyboardEvent<HTMLElement>) => {
    if (!fullscreen) return
    if (event.key === 'Escape') {
      event.preventDefault(); event.stopPropagation()
      if (drawerOpen) closeDrawer()
      else toggle()
    }
    if (event.key === 'Tab' && root) {
      const items = [...root.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])')]
        .filter(node => !node.closest('[inert], [hidden]') && node.getClientRects().length > 0)
      const first = items[0], last = items.at(-1)
      if (event.shiftKey && (document.activeElement === first || document.activeElement === root)) { event.preventDefault(); last?.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
    }
  }
  return <MapOverlayContext value={fullscreen ? root : null}>
    <section id={workspaceId} ref={setRoot} className={`live-workspace ${admin ? 'live-workspace-admin' : ''}`} data-fullscreen={fullscreen} data-variant={variant}
      role={fullscreen ? 'dialog' : undefined} aria-modal={fullscreen ? true : undefined}
      aria-label={fullscreen ? 'Bản đồ Stream toàn màn hình' : undefined} onKeyDownCapture={keyboard}>
      {fullscreen && <header className="live-fullscreen-header">
        <div className="live-fullscreen-title"><span className="live-fullscreen-icon"><DashboardIcon name="location" /></span><div><h2>Không khí Việt Nam</h2><p><i />Live Monitoring <span>· {locations.length} địa điểm</span></p></div></div>
        <Button onClick={drawerOpen ? closeDrawer : openDrawer} aria-controls={drawerId} aria-expanded={drawerOpen} className="live-fullscreen-browse"><DashboardIcon name="layers" /><span>Địa điểm</span></Button>
      </header>}
      <LiveMap publicLayout={variant === 'public'} showGuidance={!admin && !expert} active={active && !(fullscreen && drawerOpen)} locations={locations} province={province} selected={selected?.id ?? null}
        onSelect={select} onProvince={selectProvince} onClearProvince={onClearProvince} emissionSources={admin || !emissionLayer.enabled ? [] : emissionLayer.rows} emissionCenter={emissionLayer.center} emissionRadius={emissionLayer.radius} fullscreen={fullscreen} onToggleFullscreen={toggle} controlsRef={controls} />
      {fullscreen && <button type="button" className="live-drawer-scrim" hidden={!drawerOpen} tabIndex={-1} aria-hidden="true" onClick={closeDrawer} />}
      <div id={drawerId} tabIndex={directoryId ? -1 : undefined} className="live-detail-container" data-open={fullscreen && drawerOpen}
        inert={fullscreen && !drawerOpen} aria-hidden={fullscreen && !drawerOpen ? true : undefined}
        role={fullscreen ? 'region' : undefined} aria-label={fullscreen ? 'Cửa sổ thông tin địa điểm' : undefined}>
        {fullscreen && <header className="live-drawer-header"><h2>Thông tin địa điểm</h2><Button variant="icon" data-drawer-close aria-label="Đóng cửa sổ chi tiết" title="Đóng cửa sổ chi tiết" onClick={closeDrawer}><DashboardIcon name="close" /></Button></header>}
        <div className="live-detail-stack">
          <LiveDetailPanel loading={loading} expert={expert} selected={selected} locations={locations} provinces={provinces} onSelect={select} onClose={onClose} active={active} publicMode={!admin} />
          {!admin && selected && <AirQualityInsight location={selected} />}
          {selectedProvince && <ProvinceHistoryPanel province={selectedProvince} locations={allLocations} />}
          {!admin && <EmissionContextPanel location={selected} province={selectedProvince} onLayer={updateEmissionLayer} />}
        </div>
      </div>
    </section>
  </MapOverlayContext>
}
