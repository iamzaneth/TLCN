import type { LiveLocation } from './types'
import { markerPosition } from './model'
/** Clusters retain every identity and are anchored to a real member's coordinates. */
export function clusterLocations(locations: LiveLocation[], project: (position: [number, number]) => { x: number; y: number }, radius = 38) {
  const points = locations.flatMap(location => { const position = markerPosition(location); return position ? [{ location, position, point: project(position) }] : [] })
  // Do not use transitive connected components: a chain of nearby cities can
  // otherwise collapse most of Vietnam into one cluster at national zoom.
  points.sort((a, b) => a.location.id.localeCompare(b.location.id))
  const groups: (typeof points)[] = []
  for (const point of points) {
    const group = groups.find(items => Math.hypot(items[0].point.x - point.point.x, items[0].point.y - point.point.y) < radius)
    if (group) group.push(point)
    else groups.push([point])
  }
  return groups
}
