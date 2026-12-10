import { DataTable, TableRegion } from '../../components/ui/DataTable'
import { useId, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

export interface ExpertColumn<T> {
  key: string
  label: string
  width: number
  align?: 'left' | 'right' | 'center'
  tooltip?: string
  visible?: boolean
  rowHeader?: boolean
  value: (row: T) => ReactNode
}

function ColumnHelp({ label, explanation }: { label: string; explanation: string }) {
  const id = useId()
  const [position, setPosition] = useState<{ top: number; left: number } | null>(null)
  const show = (element: HTMLElement) => {
    const rect = element.getBoundingClientRect()
    setPosition({ top: rect.bottom + 110 > window.innerHeight ? Math.max(8, rect.top - 110) : rect.bottom + 6, left: Math.max(8, Math.min(rect.left, window.innerWidth - 252)) })
  }
  return <><button className="ex-column-help" type="button" aria-label={`${label}: ${explanation}`} aria-describedby={position ? id : undefined} onFocus={e => show(e.currentTarget)} onBlur={() => setPosition(null)} onPointerEnter={e => show(e.currentTarget)} onPointerLeave={e => { if (document.activeElement !== e.currentTarget) setPosition(null) }} onKeyDown={e => { if (e.key === 'Escape') setPosition(null) }}>{label}<span aria-hidden="true"> ⓘ</span></button>{position && createPortal(<span id={id} role="tooltip" className="ex-column-tooltip" style={position}>{explanation}</span>, document.body)}</>
}

/** One colgroup and one semantic table own both header and body sizing. */
export function ExpertDataTable<T>({ columns, rows, rowKey, caption, empty = 'Không có dữ liệu trong phạm vi này.' }: {
  columns: ExpertColumn<T>[]; rows: T[]; rowKey: (row: T) => string; caption: ReactNode; empty?: string
}) {
  const id = useId(), shown = columns.filter(c => c.visible !== false)
  return <div className="ex-table-region">
    <p className="ex-table-hint" id={`${id}-hint`}>Bảng rộng: cuộn ngang để xem các cột. Có thể dùng phím ← → khi đặt tiêu điểm vào bảng.</p>
    <TableRegion className="ex-table-scroll" aria-labelledby={`${id}-caption`} aria-describedby={`${id}-hint`}>
      <DataTable className="ex-data-table" style={{ minWidth: shown.reduce((width, c) => width + c.width, 0) }}>
        <caption id={`${id}-caption`}>{caption}</caption>
        <colgroup>{shown.map(c => <col key={c.key} style={{ width: c.width }} />)}</colgroup>
        <thead><tr>{shown.map(c => <th key={c.key} scope="col" data-pinned={c.key === 'name' || undefined} data-column={c.key} data-align={c.align ?? 'left'}>{c.tooltip ? <ColumnHelp label={c.label} explanation={c.tooltip} /> : c.label}</th>)}</tr></thead>
        <tbody>{rows.map(row => <tr key={rowKey(row)}>{shown.map(c => c.rowHeader
          ? <th key={c.key} scope="row" data-pinned={c.key === 'name' || undefined} data-column={c.key} data-align={c.align ?? 'left'}>{c.value(row)}</th>
          : <td key={c.key} data-pinned={c.key === 'name' || undefined} data-column={c.key} data-align={c.align ?? 'left'}>{c.value(row)}</td>)}</tr>)}{!rows.length && <tr><td colSpan={shown.length} data-empty>{empty}</td></tr>}</tbody>
      </DataTable>
    </TableRegion>
  </div>
}
