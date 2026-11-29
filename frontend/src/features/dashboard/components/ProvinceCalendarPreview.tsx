import { useState } from 'react'
import { AQICalendarHeatmap } from './AQICalendarHeatmap'
import type { DashboardMetadata } from '../types'
export function ProvinceCalendarPreview({ code, metadata, onDaySelect }: { code: string; metadata: DashboardMetadata; onDaySelect: (date: string) => void }) {
  const [open, setOpen] = useState(false)
  return <details className="my-4 rounded-card border border-border bg-surface p-4" onToggle={e => setOpen(e.currentTarget.open)}>
    <summary className="cursor-pointer font-semibold text-heading">Lịch AQI theo năm · tỉnh đang chọn</summary>
    {open && <AQICalendarHeatmap code={code} metadata={metadata} onDaySelect={onDaySelect} />}
  </details>
}
