export interface HoverBounds { left: number; top: number; right: number; bottom: number }
interface Point { x: number; y: number }

/** Attach one corner to the pointer's axis with a gap on only the other axis.
 * Prefer readable width, then visible height. Narrow maps can use a smaller
 * card, with the full contents still reachable by scrolling.
 */
export function placePointerCard(pointer: Point, bounds: HoverBounds, requestedWidth: number, naturalHeight: number, gap = 12, obstacle?: HoverBounds): { left: number; top: number; width: number; maxHeight: number } {
  if (obstacle) {
    const regions = [bounds,
      { ...bounds, left: Math.max(bounds.left, obstacle.right) },
      { ...bounds, right: Math.min(bounds.right, obstacle.left) },
      { ...bounds, top: Math.max(bounds.top, obstacle.bottom) },
      { ...bounds, bottom: Math.min(bounds.bottom, obstacle.top) },
    ]
    const fits = regions.filter(region => pointer.x >= region.left && pointer.x <= region.right && pointer.y >= region.top && pointer.y <= region.bottom)
      .map(region => placePointerCard(pointer, region, requestedWidth, naturalHeight, gap))
      .filter(card => card.left >= obstacle.right || card.left + card.width <= obstacle.left || card.top >= obstacle.bottom || card.top + Math.min(naturalHeight, card.maxHeight) <= obstacle.top)
      .sort((a, b) => b.width - a.width || Math.min(naturalHeight, b.maxHeight) - Math.min(naturalHeight, a.maxHeight))
    if (fits[0]) return fits[0]
  }
  const { x, y } = pointer
  const fullWidth = Math.min(requestedWidth, bounds.right - bounds.left)
  const candidates = [
    { horizontal: true, right: true, down: true },
    { horizontal: true, right: false, down: true },
    { horizontal: true, right: true, down: false },
    { horizontal: true, right: false, down: false },
    { horizontal: false, right: true, down: true },
    { horizontal: false, right: false, down: true },
    { horizontal: false, right: true, down: false },
    { horizontal: false, right: false, down: false },
  ].map((candidate, order) => {
    const spaceX = (candidate.right ? bounds.right - x : x - bounds.left) - (candidate.horizontal ? gap : 0)
    const spaceY = (candidate.down ? bounds.bottom - y : y - bounds.top) - (candidate.horizontal ? 0 : gap)
    // Avoid reflowing text on every pixel of pointer movement in narrow maps.
    const width = spaceX >= fullWidth ? fullWidth : Math.floor(spaceX / 8) * 8
    const height = Math.min(naturalHeight, spaceY)
    const left = candidate.right ? x + (candidate.horizontal ? gap : 0) : x - width - (candidate.horizontal ? gap : 0)
    const top = candidate.down ? y + (candidate.horizontal ? 0 : gap) : y - height - (candidate.horizontal ? 0 : gap)
    return { ...candidate, order, width, height, left, top, maxHeight: spaceY }
  }).filter(candidate => candidate.width > 0 && candidate.height > 0 && candidate.left >= bounds.left && candidate.top >= bounds.top && candidate.left + candidate.width <= bounds.right && candidate.top + candidate.height <= bounds.bottom)
    .sort((a, b) => b.width - a.width || b.height - a.height || a.order - b.order)
  const chosen = candidates[0]
  if (!chosen) return { left: bounds.left, top: bounds.top, width: Math.max(0, fullWidth), maxHeight: Math.max(0, bounds.bottom - bounds.top) }
  return {
    left: chosen.left,
    top: chosen.top,
    width: chosen.width,
    maxHeight: chosen.maxHeight,
  }
}
