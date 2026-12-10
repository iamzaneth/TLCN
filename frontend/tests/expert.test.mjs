import test from 'node:test'
import assert from 'node:assert/strict'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { monthIndex, monthLabel, monthRange } from '../src/features/expert/temporal.ts'
import { statisticalNumber, percentage } from '../src/features/expert/formatting.ts'
import { monthEnd } from '../src/features/expert/config.ts'
import { statisticsColumns, spatialColumns, annualColumns, monthlyColumns } from '../src/features/expert/tableColumns.tsx'
import { ExpertDataTable } from '../src/features/expert/ExpertDataTable.tsx'
import { monthlyPath } from '../src/features/expert/seriesGeometry.ts'

const query = { metrics: ['pm25'], locations: ['01'], start: '2024-01-01', end: '2025-12-31' }
const stats = { n: 18, expected: 24, coverage: .75, mean: 11, median: 22, std: 33, p25: 44, p75: 55, p90: 66, p95: 77, minimum: 88, maximum: 99 }
const series = { name: 'Hà Nội', location: '01', statistics: stats, eligible: false }

test('month lookup crosses years, clamps after range change, and uses calendar keys without timezone conversion', () => {
  const months = ['2024-12', '2025-01', '2025-02', '2025-03']
  assert.equal(monthLabel('2025-01'), '01/2025')
  assert.equal(monthIndex(months, '2025-01'), 1)
  assert.equal(monthIndex(months, '2024-12', 2, 3), 2)
  assert.equal(monthIndex(months, '2025-03', 0, 1), 1)
  assert.equal(monthIndex(months, '2026-01'), 3)
  assert.deepEqual(monthRange(months, 2, 0), [2, 2])
  assert.equal(monthEnd('2024-02'), '2024-02-29')
  assert.equal(monthEnd('2025-02'), '2025-02-28')
})

test('display rounding preserves zero, missing, invalid and long values with an explicit locale', () => {
  assert.equal(statisticalNumber(0), '0,000')
  assert.equal(statisticalNumber(1234567.89123), '1.234.567,891')
  assert.equal(statisticalNumber(null), '—')
  assert.equal(statisticalNumber(undefined), '—')
  assert.equal(statisticalNumber(NaN), '—')
  assert.equal(statisticalNumber(Infinity), '—')
  assert.equal(percentage(null), '—')
  assert.equal(percentage(0), '0,0%')
  assert.equal(percentage(.9583333), '95,8%')
})

test('statistics header-to-field contract maps every distinct statistic to its own named column', () => {
  const columns = statisticsColumns(query)
  const expected = { Mean: '11,000', Median: '22,000', 'Std mẫu': '33,000', P25: '44,000', P75: '55,000', P90: '66,000', P95: '77,000', Min: '88,000', Max: '99,000', 'Độ phủ': '75,0%', 'n / kỳ vọng': '18 / 24', 'Điều kiện': 'Chưa đủ độ phủ/mẫu' }
  for (const [label, value] of Object.entries(expected)) {
    const column = columns.find(c => c.label === label)
    assert.equal(column.value(series), value, label)
    if (!['Điều kiện'].includes(label)) assert.equal(column.align, 'right')
  }
  assert.equal(columns.length, 13)
  assert.equal(columns.find(c => c.key === 'mean').value({ ...series, statistics: { ...stats, mean: null } }), '—')
  assert.equal(stats.mean, 11)
})

test('one semantic table shares colgroup/header/body, row headers, visibility and missing status', () => {
  const columns = statisticsColumns(query)
  const html = renderToStaticMarkup(React.createElement(ExpertDataTable, { caption: 'PM2.5 · µg/m³', columns, rows: [series], rowKey: r => r.location }))
  assert.equal((html.match(/<table /g) ?? []).length, 1)
  assert.equal((html.match(/<col /g) ?? []).length, 13)
  assert.match(html, /scope="row"[^>]* data-column="name" data-align="left"/)
  assert.match(html, /scope="col" data-column="mean" data-align="right"/)
  assert.match(html, /<td data-column="mean" data-align="right">11,000<\/td>/)
  assert.match(html, /role="region" tabindex="0"/)
  const empty = renderToStaticMarkup(React.createElement(ExpertDataTable, { caption: 'Empty', columns: [{ ...columns[0], visible: false }, columns[1]], rows: [], rowKey: () => '' }))
  assert.match(empty, /colspan="1"/i)
  assert.doesNotMatch(empty, /data-column="name"/)
})

test('spatial percent remains undefined when reference period is missing; annual and monthly keep eligibility/null', () => {
  const spatial = spatialColumns(query)
  assert.equal(spatial.find(c => c.key === 'percent').value(series), 'Không xác định')
  assert.equal(spatial.find(c => c.key === 'coverageA').value(series), '—')
  const annual = annualColumns()
  assert.equal(annual.find(c => c.key === 'mean').value({ ...stats, mean: null, series }), '—')
  const monthly = monthlyColumns('PM2.5', 'µg/m³', 3)
  assert.equal(monthly.find(c => c.key === 'value').value({ value: 0 }), '0,000')
  assert.equal(monthly.find(c => c.key === 'status').value({ value: null }), 'Thiếu')
  assert.equal(monthly.find(c => c.key === 'rolling').value({ rolling: null }), '—')
})

test('chart geometry leaves missing months disconnected', () => {
  const points = [{ date: '2025-01', value: 1 }, { date: '2025-02', value: 2 }, { date: '2025-03', value: null }, { date: '2025-04', value: 4 }, { date: '2025-05', value: 5 }]
  const geometry = monthlyPath(points, 'value', 0, 4, i => i, v => v)
  assert.equal((geometry.path.match(/M/g) ?? []).length, 2)
})
