/** Display-only binning of applied monthly values; no imputation or normalization. */
export function histogramBins(input: (number | null)[], count: number) {
  const values = input.filter((v): v is number => v !== null && Number.isFinite(v))
  if (!values.length) return []
  const lo = Math.min(...values), hi = Math.max(...values), length = hi === lo ? 1 : Math.max(1, Math.min(24, Math.trunc(count)))
  const width = hi === lo ? 1 : (hi - lo) / length
  const bins = Array.from({ length }, (_, i) => ({ min: lo + i * width, max: lo + (i + 1) * width, count: 0 }))
  for (const value of values) bins[Math.min(length - 1, Math.floor((value - lo) / width))].count++
  return bins
}

/** Fit the complete bundled mainland and island geometry inside 420 × 470. */
export function provinceMapPoint(lon: number, lat: number): [number, number] {
  return [(lon - 101) * 24, (24 - lat) * 26]
}
