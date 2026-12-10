import { useEffect, useId, useState } from 'react'
import { liveRead } from './transport'
import type { LiveLocation } from './types'

type Insight = { category: string | null; summary: string | null; health_guidance: string | null; dominant_pollutant: string | null; caveat: string | null; scale: string; scale_reference?: string; observed_at_utc: string | null; collected_at_utc: string | null }

export function AirQualityInsight({ location }: { location: LiveLocation }) {
  const titleId = useId()
  const [state, setState] = useState<{ id: string; data?: Insight; error?: string } | null>(null)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    liveRead<Insight>(`live/locations/${encodeURIComponent(location.id)}/insights`, controller.signal)
      .then(data => { if (!controller.signal.aborted) setState({ id: location.id, data }) })
      .catch(() => { if (!controller.signal.aborted) setState({ id: location.id, error: 'Chưa tải được phần diễn giải.' }) })
    return () => controller.abort()
  }, [location.id, location.version, attempt])
  const current = state?.id === location.id ? state : null
  return <section className="mt-4 rounded-lg border border-border bg-surface-subtle p-3" aria-labelledby={titleId}>
    <h3 id={titleId} className="font-semibold text-heading">Đánh giá chất lượng không khí</h3>
    {!current && <p role="status" className="mt-2 text-xs text-muted">Đang tải đánh giá chất lượng không khí…</p>}
    {current?.error && <p role="status" className="mt-2 text-xs text-muted">{current.error} <button className="text-accent underline" onClick={() => setAttempt(value => value + 1)}>Thử lại</button></p>}
    {current?.data && <>
      {current.data.category && <p className="mt-2 text-sm font-semibold text-heading">{current.data.category}</p>}
      {current.data.summary && <p className="mt-1 text-xs leading-relaxed">{current.data.summary}</p>}
      {current.data.dominant_pollutant && <p className="mt-2 text-xs">Chất chi phối theo WAQI: <strong>{current.data.dominant_pollutant.toUpperCase()}</strong></p>}
      {current.data.health_guidance && <p className="mt-2 text-xs leading-relaxed">{current.data.health_guidance}</p>}
      {current.data.caveat && <p role="note" className="mt-2 text-xs text-highlight">{current.data.caveat}</p>}
      <p className="mt-2 text-[11px] text-muted">Thang: {current.data.scale}{current.data.scale_reference && <> · <a className="text-accent underline" href={current.data.scale_reference} target="_blank" rel="noreferrer">Tham khảo WAQI ↗</a></>}</p>
    </>}
  </section>
}
