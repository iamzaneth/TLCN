/** API month keys are calendar months in metadata.timezone, never UTC instants. */
export function monthLabel(month: string | undefined) {
  return month && /^\d{4}-(0[1-9]|1[0-2])$/.test(month) ? `${month.slice(5, 7)}/${month.slice(0, 4)}` : '—'
}
export function monthIndex(months: string[], month: string, first = 0, last = months.length - 1) {
  const found = months.indexOf(month)
  return Math.max(first, Math.min(last, found < 0 ? last : found))
}
export function monthRange(months: string[], first: number, last: number) {
  const start = Math.max(0, Math.min(first, months.length - 1))
  return [start, Math.max(start, Math.min(last, months.length - 1))] as const
}
