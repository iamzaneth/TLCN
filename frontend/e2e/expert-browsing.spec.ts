import { expect, test, type Page } from '@playwright/test'
import { liveFixture } from './fixtures/live'
import analysisFixture from './fixtures/expert.json' with {type: 'json'}

async function expert(page: Page) {
  const fixture = await liveFixture(page)
  await page.route('**/api/live/locations/*/insights', route => route.fulfill({ json: { category: null, summary: null, health_guidance: null, dominant_pollutant: null, caveat: null, scale: 'provider', observed_at_utc: null, collected_at_utc: null } }))
  await page.route('http://127.0.0.1:54321/rest/v1/profiles**', route => route.fulfill({ json: [{ id: '11111111-1111-4111-8111-111111111111', role: 'expert', full_name: 'Expert Test', is_active: true }] }))
  const adminRequests: string[] = []
  page.on('request', req => { if (new URL(req.url()).pathname.startsWith('/api/admin/')) adminRequests.push(req.url()) })
  const historyRequests: URL[] = []
  await page.route('**/api/dashboard?**', route => {
    const url = new URL(route.request().url()); historyRequests.push(url)
    const resolution = url.searchParams.get('resolution') ?? 'hourly'
    const start = resolution === 'hourly' ? '2025-01-01T00:00:00Z' : '2025-01-01', end = resolution === 'hourly' ? '2025-01-03T23:00:00Z' : '2025-03-31'
    return route.fulfill({ json: { provinceSnapshots: [{ provinceCode: '01', provinceName: 'Hà Nội', aqi: 42, status: null, pm25: 10, pm10: 20 }, { provinceCode: '48', provinceName: 'Đà Nẵng', aqi: 68, status: null, pm25: 12, pm10: 25 }], dashboardTrendRecords: [1, 2, 3].flatMap(m => ['01', '48'].map(code => ({ provinceCode: code, date: resolution === 'hourly' ? `2025-01-0${m}T00:00:00Z` : `2025-0${m}-01`, pm25: 10 * m, pm10: 20 * m, o3: null, no2: null, so2: null, co: null, aqi: 42, metricSampleCounts: { pm25: 24 } }))), emissionRecords: [], emissionSectors: [], metadata: { source: 'cams', publishedTimelineId: 't1', compatibilityId: 'cams-v1', generation: 'g1', timezone: resolution === 'hourly' ? 'UTC' : 'Asia/Ho_Chi_Minh', start, end, queryStart: url.searchParams.get('start') ?? start, queryEnd: url.searchParams.get('end') ?? end, observationStart: '2024-01-01T00:00:00Z', observationEnd: '2025-12-31T23:00:00Z', availableYears: [2025, 2024], metrics: { pm25: { unit: 'µg/m³', quantity: 'concentration' }, pm10: { unit: 'µg/m³', quantity: 'concentration' } }, temporalAggregation: resolution === 'monthly' ? 'monthly_sample_weighted_mean' : resolution, cadenceHours: 1, note: 'Test-only published fixture' } } })
  })
  await page.route('**/api/expert/catalog', route => route.fulfill({ json: { ...analysisFixture.catalog, locations: [{ code: '01', name: 'Hà Nội' }, { code: '48', name: 'Đà Nẵng' }] } }))
  await page.route('**/api/gold/provider/history/catalog', route => route.fulfill({ json: { published_timeline_id: 'provider-t1', segments: [{ compatibility_id: 'waqi-v1', method_version: 'provider-v1', start: '2025-01-01', end: '2025-02-01', series: [{ source_system: 'waqi', series_id: 'waqi:test', applicability_profile: 'station_reference' }] }] } }))
  return { ...fixture, adminRequests, historyRequests }
}

test('Expert streaming updates and leads to history in the same province, then monthly analysis', async ({ page }) => {
  const f = await expert(page)
  await page.goto('/expert/live?live_province=01&live_source=waqi')
  await expect(page.getByRole('heading', { name: 'Theo dõi không khí trực tiếp' })).toBeVisible()
  await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
  const station = page.locator('.live-location-row[data-source="waqi"]')
  await expect(station).toHaveCount(1)
  f.station.overall_aqi = 123; f.station.version = '20'; f.emit('20')
  await expect(station.locator('.live-location-score b')).toHaveText('123')
  await page.getByLabel('Tỉnh / Thành phố', { exact: true }).selectOption('48')
  await expect(page.getByRole('link', { name: 'Tra cứu lịch sử →', exact: true })).toHaveAttribute('href', /provinceCode=48/)
  await page.getByLabel('Tỉnh / Thành phố', { exact: true }).selectOption('01')
  const menu = page.getByRole('navigation', { name: 'Chuyên gia' })
  await expect(menu.getByRole('link', { name: /Lịch sử/ })).toHaveAttribute('href', /provinceCode=01/)
  await menu.getByRole('link', { name: /Lịch sử/ }).click()
  await expect(page.getByRole('heading', { name: 'Tra cứu dữ liệu lịch sử' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Lịch sử mô hình CAMS' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Phân tích sâu theo tháng', exact: true })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Phân tích sâu theo tháng →' })).toBeVisible()
  expect(f.historyRequests.some(url => url.searchParams.get('source') === 'cams' && url.searchParams.get('resolution') === 'hourly')).toBe(true)
  expect(new URL(page.url()).searchParams.get('provinceCode')).toBe('01')
  await page.locator('.filter-resolution').getByRole('button', { name: 'Ngày', exact: true }).click()
  await expect.poll(() => f.historyRequests.some(url => url.searchParams.get('resolution') === 'daily')).toBe(true)
  await page.locator('.filter-resolution').getByRole('button', { name: 'Tháng', exact: true }).click()
  await expect.poll(() => f.historyRequests.some(url => url.searchParams.get('resolution') === 'monthly')).toBe(true)
  await expect(menu.getByRole('link', { name: /Live \/ Streaming/ })).toHaveAttribute('href', /live_province=01/)
  await page.reload()
  await expect(page.locator('.filter-resolution').getByRole('button', { name: 'Tháng', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('link', { name: 'Phân tích sâu theo tháng →' }).click()
  await expect(page.getByRole('heading', { name: 'So sánh diễn biến' })).toBeVisible()
  await expect(page.getByText('Đã chuyển bộ lọc lịch sử CAMS sang phân tích tháng.', { exact: false })).toBeVisible()
  await expect(page.getByLabel('Từ tháng')).toHaveValue('2025-01')
  await expect(page.getByLabel('Đến tháng')).toHaveValue('2025-03')
  await expect(page.getByLabel('Hà Nội', { exact: true })).toBeChecked()
  await expect(page.getByLabel('Đà Nẵng', { exact: true })).not.toBeChecked()
  expect(f.adminRequests).toEqual([])
})

test('Expert station links keep source identity and remain inside Expert', async ({ page }) => {
  await expert(page)
  await page.route('**/api/gold/native/waqi/stations', route => route.fulfill({ json: { release_id: 'native-test', stations: [] } }))
  await page.route('**/api/gold/provider/history/stations', route => route.fulfill({ json: { published_timeline_id: 'provider-t1', stations: [] } }))
  await page.goto('/expert/live?live_source=waqi&live_province=01')
  await page.locator('.live-location-row[data-source="waqi"]').click()
  const link = page.getByRole('link', { name: 'Xem lịch sử đầy đủ của trạm →' })
  await expect(link).toHaveAttribute('href', /\/expert\/station\?source_key=1583/)
  await link.click()
  await expect(page.getByRole('heading', { name: 'Lịch sử trạm quan trắc', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: '← Về tổng quan' })).toHaveAttribute('href', '/expert/history')
})

test('Provider history filters, UTC offsets, cursor paging and CSV stay separate from CAMS', async ({ page }) => {
  await expert(page)
  const requests: URL[] = []
  await page.route('**/api/gold/provider/history?**', route => {
    const url = new URL(route.request().url()); requests.push(url)
    return route.fulfill({ json: { published_timeline_id: 'provider-t1', published_release_ids: ['provider-r1'], missing_scopes: [], next_cursor: url.searchParams.get('cursor') ? '' : 'next-test', rows: [{ series_id: 'waqi:test', location_id: 'waqi:1583', source: 'waqi', provider_aqi: url.searchParams.get('cursor') ? 75 : null, sub_index: 0, provider_aqi_scheme: 'provider-v1', observation_time: null, hour_start_utc: '2025-01-01T00:00:00Z', pollutant: 'pm25' }] } })
  })
  await page.goto('/expert/history?provinceCode=01&source=cams&resolution=daily')
  await page.getByLabel('Nguồn và trạm').selectOption({ label: 'waqi · waqi:test · provider-v1' })
  await expect(page.locator('.live-admin-table')).toContainText('waqi:1583')
  await page.getByLabel('Provider từ giờ Việt Nam').fill('2025-01-01T07:00')
  await page.getByLabel('Provider đến giờ Việt Nam').fill('2025-01-02T07:00')
  await expect.poll(() => requests.some(u => u.searchParams.get('start') === '2025-01-01T00:00:00.000Z' && u.searchParams.get('end') === '2025-01-02T00:00:00.000Z')).toBe(true)
  expect(requests.at(-1)?.searchParams.get('source')).toBe('waqi')
  expect(requests.at(-1)?.searchParams.get('admin_code')).toBe('01')
  await page.getByRole('button', { name: 'Trang tiếp theo', exact: true }).click()
  await expect.poll(() => requests.at(-1)?.searchParams.get('cursor')).toBe('next-test')
  await page.getByRole('button', { name: 'Trang trước', exact: true }).click()
  await expect.poll(() => requests.at(-1)?.searchParams.has('cursor')).toBe(false)
  const downloaded = page.waitForEvent('download')
  await page.getByRole('button', { name: 'CSV trang hiện tại (1 dòng)' }).click()
  expect((await downloaded).suggestedFilename()).toMatch(/provider-history-page-/)
  await expect(page.getByRole('link', { name: 'Phân tích sâu theo tháng →' })).toHaveAttribute('href', /cams/)
})

test('Expert Live and History reject users without permission', async ({ page }) => {
  await liveFixture(page)
  await page.route('http://127.0.0.1:54321/rest/v1/profiles**', route => route.fulfill({ json: [{ id: '11111111-1111-4111-8111-111111111111', role: 'user', is_active: true }] }))
  for (const path of ['/expert/live', '/expert/history', '/expert/station', '/expert/province/01']) {
    await page.goto(path)
    await expect(page.getByRole('heading', { name: '403 — Không có quyền truy cập' })).toBeVisible()
  }
})

test('Expert Live and History fit a mobile viewport', async ({ page }) => {
  await expert(page)
  await page.setViewportSize({ width: 390, height: 844 })
  for (const route of ['/expert/live?live_province=01', '/expert/history?provinceCode=01&resolution=daily']) {
    await page.goto(route)
    await expect(page.getByRole('heading', { name: route.includes('/live') ? 'Theo dõi không khí trực tiếp' : 'Tra cứu dữ liệu lịch sử' })).toBeVisible()
    await expect(page.locator('.ex-browse')).toBeVisible()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  }
  await expect.poll(() => page.locator('.expert-history-dashboard > .grid > aside').evaluate(node => getComputedStyle(node).gridTemplateColumns.split(' ').length)).toBe(1)
  await page.screenshot({ path: '/tmp/clkk-expert-history-mobile.png', fullPage: true })
})

test('Public Live retains its existing station-history link', async ({ page }) => {
  await expert(page)
  await page.goto('/?live_source=waqi&live_province=01')
  await page.locator('.live-location-row[data-source="waqi"]').click()
  await expect(page.getByRole('link', { name: 'Xem lịch sử đầy đủ của trạm →' })).toHaveAttribute('href', /^\/station\?source_key=1583/)
  await expect(page.getByRole('navigation', { name: 'Chuyên gia' })).toHaveCount(0)
})
