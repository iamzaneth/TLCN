import type { Correlation, Series } from './types'

/** Keep every monthly value and break paths at missing months. */
export function monthlyPath(points: Series['points'], field: 'value' | 'rolling', first: number, last: number, x: (i: number) => number, y: (v: number) => number) {
  let path = '', connected = false
  const isolated: { x: number; y: number }[] = []
  for (let i = first; i <= last; i++) {
    const value = points[i]?.[field]
    if (value == null) { connected = false; continue }
    const px = x(i), py = y(value)
    path += `${connected ? 'L' : 'M'}${px},${py}`
    if (!connected && (i === last || points[i + 1]?.[field] == null)) isolated.push({ x: px, y: py })
    connected = true
  }
  return { path, isolated }
}

/** Scatter uses the same exact province/month join as the server. */
export function scatterPoints(a: Series['points'], b: Series['points']): Correlation['pairs'] {
  const byMonth = new Map(b.map(p => [p.date, p.value]))
  return a.flatMap(p => {
    const y = byMonth.get(p.date)
    return p.value == null || y == null ? [] : [{ date: p.date, x: p.value, y }]
  })
}
