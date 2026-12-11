import { chartMarkup } from './chartExport'
import { DashboardIcon } from './DashboardIcon'
import { Button } from './Button'

type CsvValue = string | number | null

type CsvRows = Array<Record<string, CsvValue>>

type ExportActionsProps = {
  fileName: string
  chartId?: string
} & ({ csvRows: CsvRows; makeCsvRows?: never; csvDisabled?: never }
  | { csvRows?: never; makeCsvRows: () => CsvRows; csvDisabled: boolean })

const escapeCsvCell = (value: CsvValue) => `"${String(value ?? '').replaceAll('"', '""')}"`

function downloadBlob(blob: Blob, fileName: string) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = fileName
  anchor.click()
  URL.revokeObjectURL(url)
}

export function ExportActions({ fileName, chartId, csvRows, makeCsvRows, csvDisabled }: ExportActionsProps) {
  const disabled = csvDisabled ?? !csvRows?.length
  const exportCsv = () => {
    const rows = csvRows ?? makeCsvRows?.() ?? []
    if (rows.length === 0) return
    const headers = Object.keys(rows[0])
    const csv = [headers.map(escapeCsvCell).join(','), ...rows.map((row) => headers.map((header) => escapeCsvCell(row[header])).join(','))].join('\n')
    downloadBlob(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }), `${fileName}.csv`)
  }

  const exportChart = () => {
    if (!chartId) return
    const chart = document.getElementById(chartId)
    if (!(chart instanceof SVGElement)) return
    downloadBlob(new Blob([chartMarkup(chart)], { type: 'image/svg+xml;charset=utf-8' }), `${fileName}.svg`)
  }

  return (
    <div className="inline-flex flex-wrap gap-[7px]" aria-label="Tùy chọn xuất dữ liệu">
      {chartId && <Button variant="export" onClick={exportChart} disabled={disabled} aria-label="Xuất biểu đồ SVG"><DashboardIcon name="download" size="tiny" />Xuất SVG</Button>}
      <Button variant="export" onClick={exportCsv} disabled={disabled}><DashboardIcon name="download" size="tiny" />Xuất CSV</Button>
    </div>
  )
}
