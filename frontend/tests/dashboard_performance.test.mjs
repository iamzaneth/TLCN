import test from 'node:test'
import assert from 'node:assert/strict'
import { setTimeout as delay } from 'node:timers/promises'
import { QueryCache } from '../src/services/queryCache.ts'
import { mountedRoutes, retainRoute, restoreRouteURL } from '../src/services/retainedRoutes.ts'
import { temporalQuery } from '../src/features/dashboard/model/temporal.ts'
import { onDataScopeChange, protectedDataScope, updateDataScope } from '../src/auth/dataScope.ts'

test('a shared flight survives cancellation by a single subscriber', async () => {
  const cache = new QueryCache()
  const first = new AbortController()
  let requests = 0
  const read = async () => { requests++; await delay(5); return { data: { value: 0 }, bytes: 32 } }
  const abandoned = cache.read('scope', read, { signal: first.signal })
  const remaining = cache.read('scope', read)
  first.abort()
  await assert.rejects(abandoned, { name: 'AbortError' })
  assert.deepEqual(await remaining, { value: 0 })
  assert.deepEqual(await cache.read('scope', read), { value: 0 })
  assert.equal(requests, 1)
})

test('a late canceled flight cannot evict its successful replacement', async () => {
  const cache = new QueryCache()
  const controller = new AbortController()
  let rejectOld
  const old = cache.read('filter', () => new Promise((_resolve, reject) => { rejectOld = reject }), { signal: controller.signal })
  await delay(1)
  controller.abort()
  await assert.rejects(old, { name: 'AbortError' })
  await delay(35)
  await cache.read('filter', async () => ({ data: 'current', bytes: 24 }))
  rejectOld(new Error('late failure'))
  await delay(0)
  assert.equal(await cache.read('filter', () => assert.fail('Current cached value was evicted')), 'current')
})

test('token, account, and role changes clear protected flights and cached data', async () => {
  const cache = new QueryCache()
  const stop = onDataScopeChange(() => cache.clear())
  try {
    updateDataScope('a', 'admin', 'token', Date.now() + 60_000)
    const admin = protectedDataScope()
    const pending = cache.read(admin, async () => { await delay(10); return { data: 'a' } })
    updateDataScope('b', 'expert', 'replacement', Date.now() + 60_000)
    assert.notEqual(protectedDataScope(), admin)
    await assert.rejects(pending, { name: 'AbortError' })
    const expert = protectedDataScope()
    updateDataScope('b', 'user', 'replacement', Date.now() + 60_000)
    assert.notEqual(protectedDataScope(), expert)
    updateDataScope()
    assert.throws(protectedDataScope)
  } finally {
    stop()
  }
})

test('navigation bounds the number of mounted trees independently of the remembered URLs', () => {
  let entries = []
  for (const path of ['/', '/admin', '/expert/live', '/expert/history?provinceCode=01', '/expert/timeseries']) entries = retainRoute(entries, path)
  for (let i = 0; i < 24; i++) entries = retainRoute(entries, `/province/${i}?timeline_id=x`)
  assert.equal(entries.length, 29)
  assert.equal(mountedRoutes(entries, '/province/23').length, 6)
  assert.equal(restoreRouteURL(new URL('https://local/province/20'), entries).search, '?timeline_id=x')
  for (let i = 0; i < 24; i++) entries = retainRoute(entries, `/admin/province/${i}`)
  assert.equal(entries.length, 32)
  assert.ok(mountedRoutes(entries, '/admin/province/23').length <= 6)
})

test('changing a province scopes details while retaining the same national map query', () => {
  const original = { provinceCode: '01', startDate: '2025-01-01', endDate: '2025-01-31', timelineId: 'a' }
  const next = { ...original, provinceCode: '79' }
  assert.equal(temporalQuery(original, 'snapshot'), temporalQuery(next, 'snapshot'))
  const detail = new URLSearchParams(temporalQuery(next, 'detail', 'pm25'))
  assert.equal(detail.get('province_code'), '79')
  assert.equal(detail.get('metric'), 'pm25')
  assert.equal(detail.get('timeline_id'), 'a')
})
