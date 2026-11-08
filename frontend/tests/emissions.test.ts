import assert from 'node:assert/strict'
import test from 'node:test'
import { emissionTrend, emissionSubsectorLabel, sourceName } from '../src/features/emissions/presentation.ts'
import type { EmissionOverview } from '../src/features/emissions/api.ts'

test('emission monthly series distinguishes unreported months from measured zero', () => {
  const data = { year: 2026, period_type: 'month', trend: [
    { period: '2026-01-01', quantity: 0, partial: false },
    { period: '2026-03-01', quantity: -10, partial: true },
  ] } as EmissionOverview
  const points = emissionTrend(data)
  assert.equal(points.length, 12)
  assert.equal(points[0].value, 0)
  assert.equal(points[1].value, null)
  assert.equal(points[2].value, -10)
  assert.equal(points[2].partial, true)
  assert.equal(points[11].value, null)
})

test('annual native values are preserved without creating monthly observations', () => {
  const data = { period_type: 'year', trend: [
    { period: '2015-01-01', quantity: 100, partial: false },
    { period: '2016-01-01', quantity: 250, partial: false },
  ] } as EmissionOverview
  assert.deepEqual(emissionTrend(data).map(row => [row.label, row.value]), [['2015', 100], ['2016', 250]])
  assert.equal(sourceName('climate_trace:123', false), 'Nguồn · #123')
  assert.equal(sourceName('climate_trace:123', true), 'Vùng tổng hợp · #123')
  assert.equal(sourceName('climate_trace:123', false, 'cement', 'Hà Nội'), 'Nguồn xi măng tại Hà Nội · #123')
  assert.equal(emissionSubsectorLabel('unknown_internal_code'), 'Phân ngành khác')
})
