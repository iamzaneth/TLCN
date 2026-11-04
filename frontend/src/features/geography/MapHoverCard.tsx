import { useContext, useImperativeHandle, useLayoutEffect, useRef, type ReactNode, type Ref } from 'react'
import { createPortal } from 'react-dom'
import { DomEvent, type LatLngTuple } from 'leaflet'
import { useMap } from 'react-leaflet'
import { MapOverlayContext } from './mapOverlayContext'
import { placePointerCard } from './hoverCardPlacement'

export interface PreviewPointer { x: number; y: number }

/** Shared Live/Gold presentation only. No data fetching or React pointer state. */
export function MapHoverCard({ children, anchor, pointerAnchor, followPointer = false, width = 310, label, locationId, className, onEnter, onLeave, onEscape, elementRef, role = 'dialog' }: {
  children: ReactNode; anchor?: LatLngTuple; pointerAnchor?: PreviewPointer | null; followPointer?: boolean; width?: number
  label: string; locationId?: string; className: string; onEnter: () => void; onLeave: () => void; onEscape?: () => void
  elementRef?: Ref<HTMLDivElement>; role?: 'dialog' | 'region'
}) {
  const overlayRoot = useContext(MapOverlayContext)
  const map = useMap(), card = useRef<HTMLDivElement>(null)
  const latitude = anchor?.[0], longitude = anchor?.[1]
  const settings = useRef({ anchor, pointerAnchor, followPointer })
  const reposition = useRef<(() => void) | null>(null)
  const settled = useRef(false)
  // Keep listeners/observer mounted when the inspected source or content changes.
  useLayoutEffect(() => {
    settings.current = { anchor: latitude !== undefined && longitude !== undefined ? [latitude, longitude] : undefined, pointerAnchor, followPointer }
    settled.current = false
    reposition.current?.()
  }, [latitude, longitude, pointerAnchor, followPointer])

  useLayoutEffect(() => {
    const element = card.current
    if (!element) return
    let frame = 0, dirty = true
    let pointer = settings.current.pointerAnchor
    let origin: Element | null = null
    let bounds = { left: 8, right: innerWidth - 8, bottom: innerHeight - 8 }
    let controls: DOMRect | undefined, naturalHeight = 0
    let topEdge = 8
    let marker = { x: 0, y: 0 }
    const write = (property: 'width' | 'maxHeight' | 'transform', value: string) => {
      if (element.style[property] !== value) element.style[property] = value
    }
    const measure = () => {
      const rect = map.getContainer().getBoundingClientRect()
      element.hidden = !rect.width || !rect.height
      if (element.hidden) return false
      bounds = { left: Math.max(8, rect.left + 8), right: Math.min(rect.right - 8, innerWidth - 8), bottom: innerHeight - 8 }
      topEdge = overlayRoot ? Math.max(8, rect.top + 8) : 8
      if (!pointer || !element.style.width) write('width', `${Math.min(width, Math.max(0, bounds.right - bounds.left))}px`)
      // Natural content height is cached, including when max-height clips it.
      naturalHeight = element.scrollHeight + element.offsetHeight - element.clientHeight
      controls = map.getContainer().querySelector('.leaflet-control-zoom')?.getBoundingClientRect()
      const point = map.latLngToContainerPoint(settings.current.anchor ?? map.getCenter())
      marker = { x: rect.left + point.x, y: rect.top + point.y }
      dirty = false
      return true
    }
    const place = () => {
      frame = 0
      if (dirty && !measure()) return
      if (pointer) {
        const obstacle = controls ? { left: controls.left - 8, right: controls.right + 8, top: controls.top - 8, bottom: controls.bottom + 8 } : undefined
        const result = placePointerCard(pointer, { ...bounds, top: topEdge }, width, naturalHeight, 12, obstacle)
        write('width', `${result.width}px`)
        write('maxHeight', `${result.maxHeight}px`)
        write('transform', `translate3d(${Math.round(result.left)}px, ${Math.round(result.top)}px, 0)`)
        return
      }
      const cardWidth = Math.min(width, bounds.right - bounds.left)
      let maxHeight = Math.max(80, bounds.bottom - topEdge)
      const height = Math.min(naturalHeight, maxHeight)
      let left = marker.x + 28 + cardWidth <= bounds.right ? marker.x + 28 : marker.x - cardWidth - 28
      let top = marker.y - 100
      left = Math.max(bounds.left, Math.min(bounds.right - cardWidth, left))
      top = Math.max(topEdge, Math.min(bounds.bottom - height, top))
      if (controls && left < controls.right + 4 && left + cardWidth > controls.left && top < controls.bottom + 4 && top + height > controls.top) {
        if (controls.right + 8 + cardWidth <= bounds.right) left = controls.right + 8
        else if (controls.top - 8 - height >= topEdge) top = controls.top - 8 - height
        else if (controls.bottom + 8 + height <= bounds.bottom) top = controls.bottom + 8
        else {
          const above = controls.top - 8 - topEdge, below = bounds.bottom - controls.bottom - 8
          top = above > below ? topEdge : controls.bottom + 8
          maxHeight = Math.max(80, Math.max(above, below))
        }
      }
      write('maxHeight', `${maxHeight}px`)
      // Composited translation: pointer frames do not read layout or write left/top.
      write('transform', `translate3d(${Math.round(left)}px, ${Math.round(top)}px, 0)`)
    }
    const schedule = () => { if (!frame) frame = requestAnimationFrame(place) }
    const invalidate = () => { dirty = true; schedule() }
    const scroll = (event: Event) => {
      if (event.target instanceof Node && element.contains(event.target)) return
      invalidate()
    }
    const reset = () => {
      cancelAnimationFrame(frame)
      pointer = settings.current.pointerAnchor
      origin = pointer ? document.elementFromPoint(pointer.x, pointer.y)?.closest('.live-marker-wrapper, path[aria-label]') ?? null : null
      dirty = true
      place()
    }
    reposition.current = reset
    const move = (event: PointerEvent) => {
      if (!settings.current.followPointer || settled.current || !pointer || !['mouse', 'pen'].includes(event.pointerType)) return
      if (event.target instanceof Node && element.contains(event.target)) { settled.current = true; return }
      if (!(event.target instanceof Element) || !origin || event.target.closest('.live-marker-wrapper, path[aria-label]') !== origin) return
      pointer = { x: event.clientX, y: event.clientY }
      schedule()
    }
    const observer = new ResizeObserver(invalidate)
    observer.observe(element)
    observer.observe(map.getContainer())
    DomEvent.disableClickPropagation(element); DomEvent.disableScrollPropagation(element)
    map.getContainer().addEventListener('pointermove', move, { passive: true })
    map.on('move zoom resize', invalidate)
    window.addEventListener('resize', invalidate)
    window.addEventListener('scroll', scroll, true)
    reset()
    return () => {
      cancelAnimationFrame(frame); observer.disconnect(); reposition.current = null
      map.getContainer().removeEventListener('pointermove', move)
      map.off('move zoom resize', invalidate)
      window.removeEventListener('resize', invalidate)
      window.removeEventListener('scroll', scroll, true)
    }
  }, [map, width, overlayRoot])
  const hold = () => { settled.current = true; onEnter() }
  useImperativeHandle(elementRef, () => card.current!, [])
  return createPortal(<div ref={card} role={role} aria-label={label} data-location-id={locationId} className={`map-hover-card ${className}`}
    onMouseEnter={hold} onMouseLeave={event => { if (!event.currentTarget.contains(document.activeElement)) onLeave() }} onFocus={hold}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget) && !event.currentTarget.matches(':hover')) onLeave() }}
    onKeyDown={event => { if (event.key === 'Escape') onEscape?.() }}
    onPointerDown={event => event.stopPropagation()} onDoubleClick={event => event.stopPropagation()}>{children}</div>, overlayRoot ?? document.body)
}
