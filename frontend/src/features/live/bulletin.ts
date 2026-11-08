export type BulletinPoint = { timestamp: string; value: number }

export function bulletinSummary(points: BulletinPoint[]) {
  const ordered = [...points].sort((a, b) => a.timestamp.localeCompare(b.timestamp))
  const values = ordered.map(point => point.value)
  const mean = values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null
  const firstDay = ordered[0]?.timestamp.slice(0, 10)
  const lastDay = ordered.at(-1)?.timestamp.slice(0, 10)
  const span = firstDay && lastDay ? (Date.parse(`${lastDay}T00:00:00Z`) - Date.parse(`${firstDay}T00:00:00Z`)) / 86400000 : 0
  let trend = 'Chưa đủ độ phủ để nhận xét xu hướng.'
  if (ordered.length >= 7 && span >= 5 && mean != null) {
    const xs = ordered.map(point => (Date.parse(`${point.timestamp.slice(0, 10)}T00:00:00Z`) - Date.parse(`${firstDay}T00:00:00Z`)) / 86400000)
    const xMean = xs.reduce((a, b) => a + b, 0) / xs.length
    const yMean = mean
    const denominator = xs.reduce((sum, x) => sum + (x - xMean) ** 2, 0)
    const slope = denominator ? xs.reduce((sum, x, i) => sum + (x - xMean) * (values[i] - yMean), 0) / denominator : 0
    const total = Math.max(...values) - Math.min(...values)
    const projected = Math.abs(slope * span)
    const r2den = values.reduce((sum, value) => sum + (value - yMean) ** 2, 0)
    const r2 = r2den ? 1 - values.reduce((sum, value, i) => sum + (value - (yMean + slope * (xs[i] - xMean))) ** 2, 0) / r2den : 0
    if (total > 0 && projected / total >= .35 && r2 >= .35) trend = slope > 0 ? 'Các quan sát cho thấy xu hướng tăng trong phạm vi này.' : 'Các quan sát cho thấy xu hướng giảm trong phạm vi này.'
    else trend = 'Chưa thấy xu hướng tăng hoặc giảm rõ trong các quan sát này.'
  }
  return { mean, minimum: values.length ? Math.min(...values) : null, maximum: values.length ? Math.max(...values) : null,
    firstDay, lastDay, span, count: values.length, trend }
}
