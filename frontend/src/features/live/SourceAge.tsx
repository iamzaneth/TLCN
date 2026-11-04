import { useSourceClock } from './useSourceClock'
import type { LiveLocation } from './types'
import { currentFreshness, formatRelativeObservationTime, observationClock } from './relativeTime'
import { freshnessLabels, localTime } from './model'

export function RelativeTime({ timestamp }: { timestamp: string | null | undefined }) {
  const clock = useSourceClock()
  return <time dateTime={timestamp ?? undefined} title={localTime(timestamp ?? null)}>{formatRelativeObservationTime(timestamp, clock)}</time>
}
export function SourceAge({ location, quality = false }: { location: LiveLocation; quality?: boolean }) {
  const clock = useSourceClock(), source = observationClock(location), status = currentFreshness(location, clock)
  return <span className="live-source-age" data-status={status}><span>{source.label}: <time dateTime={source.timestamp ?? undefined} title={localTime(source.timestamp)}>{formatRelativeObservationTime(source.timestamp, clock)}</time></span>{quality && status !== 'fresh' && <small className="live-quality">{freshnessLabels[status]}</small>}</span>
}
