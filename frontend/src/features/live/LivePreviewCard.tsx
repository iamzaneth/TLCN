import { MapHoverCard } from '../geography/MapHoverCard'
export type { PreviewPointer } from '../geography/MapHoverCard'
import type { ComponentProps } from 'react'

/** Live preview shell; shared map positioning never reads operational data. */
export function LivePreviewCard(props: Omit<ComponentProps<typeof MapHoverCard>, 'className'> & { className?: string }) {
  return <MapHoverCard {...props} className={`live-station-preview live-cursor-preview ${props.className ?? ''}`} />
}
