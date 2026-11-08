import assert from 'node:assert/strict'
import test from 'node:test'
import { sourceModule } from './source-module.mjs'

const { alignHourlyPeriod, selectPeriodDate, validatePeriod } = await import(sourceModule(new URL('../src/features/dashboard/model/filterPeriods.ts', import.meta.url)))
const range = { resolution: 'hourly', year: 'all', month: 'all', startDate: '2025-01-03T08:00', endDate: '2025-01-10T18:00' }

test('calendar edits preserve the other endpoint and both selected hours', () => {
  const start = selectPeriodDate(range, 'startDate', '2025-01-05')
  assert.equal(start.startDate, '2025-01-05T08:00')
  assert.equal(start.endDate, range.endDate)
  const end = selectPeriodDate(start, 'endDate', '2025-01-08')
  assert.equal(end.startDate, start.startDate)
  assert.equal(end.endDate, '2025-01-08T18:00')
})

test('an inverted range remains visible for validation instead of replacing either date', () => {
  const result = selectPeriodDate(range, 'endDate', '2025-01-01')
  assert.equal(result.startDate, range.startDate)
  assert.equal(result.endDate, '2025-01-01T18:00')
  assert.ok(validatePeriod(result, null))
})

test('daily and monthly edits leave the opposite date unchanged', () => {
  for (const resolution of ['daily', 'monthly']) {
    const input = { ...range, resolution, startDate: '2025-01-01', endDate: '2025-03-31' }
    assert.equal(selectPeriodDate(input, 'startDate', '2025-02-01').endDate, input.endDate)
    assert.equal(selectPeriodDate(input, 'endDate', '2025-02-28').startDate, input.startDate)
  }
})

test('hourly query bounds align to selectable observation hours', () => {
  const result = alignHourlyPeriod({ ...range, startDate: '2025-01-03T08:15', endDate: '2025-01-10T23:59' })
  assert.equal(result.startDate, '2025-01-03T09:00')
  assert.equal(result.endDate, '2025-01-10T23:00')
  assert.equal(validatePeriod(result, null), null)
  const point = alignHourlyPeriod({ ...range, startDate: '2025-01-03T23:59', endDate: '2025-01-03T23:59' })
  assert.equal(point.startDate, '2025-01-03T23:00')
  assert.equal(point.endDate, point.startDate)
})
