import { createContext } from 'react'

/** Fullscreen maps own their floating cards; ordinary maps use document.body. */
export const MapOverlayContext = createContext<HTMLElement | null>(null)
