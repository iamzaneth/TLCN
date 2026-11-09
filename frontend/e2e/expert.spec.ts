import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import { liveFixture } from './fixtures/live'
import fixture from './fixtures/expert.json' with { type: 'json' }

test('Expert analysis navigation, filters, gaps and exports', async ({ page }) => {
  await liveFixture(page)
  await page.route('http://127.0.0.1:54321/rest/v1/profiles**', route => route.fulfill({ json: [{ id: '11111111-1111-4111-8111-111111111111', role: 'expert', full_name: 'Expert Test', is_active: true }] }))
  await page.route('**/api/expert/**', async route => {
    expect(route.request().headers().authorization).toBe('Bearer e2e-access-token')
    return route.fulfill({ json: route.request().method() === 'POST' ? { ...fixture.analysis, query: route.request().postDataJSON() } : fixture.catalog })
  })
  await page.goto('/expert')
  await expect(page.getByRole('heading', { name: 'Khám phá dữ liệu. Hiểu rõ biến động.' })).toBeVisible()
  await expect(page.getByText('Sẵn sàng cho câu hỏi của bạn')).toBeVisible()
  await page.getByRole('button', { name: 'Phân tích dữ liệu →' }).click()
  await expect(page.getByRole('heading', { name: 'Diễn biến theo thời gian' })).toBeVisible()
  await expect(page.locator('.ex-kpis')).toContainText('46')
  await page.screenshot({ path: '/tmp/clkk-expert-desktop.png', fullPage: true })
  const svgDownload = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Xuất SVG chính' }).click()
  const svgFile = await (await svgDownload).path()
  expect(await readFile(svgFile!, 'utf8')).toContain('expert-monthly-v1')
  await page.getByLabel('Độ phủ tháng tối thiểu (%)').fill('90')
  await expect(page.getByText('Bạn đang chỉnh cấu hình.', { exact: false })).toBeVisible()
  await page.getByRole('link', { name: 'Phân bố', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Phân bố giá trị tổng hợp tháng' })).toBeVisible()
  await expect(page.getByRole('img', { name: /Box Plot/ })).toBeVisible()
  await page.getByRole('link', { name: 'Mùa vụ', exact: true }).click()
  await expect(page.locator('.ex-heatmap').first()).toContainText('—')
  await page.getByRole('link', { name: 'Tương quan', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Mối liên hệ trong các cặp tháng' })).toBeVisible()
  await expect(page.getByRole('img', { name: /Scatter/ })).toBeVisible()
  await page.getByRole('link', { name: 'Không gian', exact: true }).click()
  await expect(page.getByRole('img', { name: /Bản đồ chênh lệch/ })).toBeVisible()
  await page.getByRole('link', { name: 'Độ phủ dữ liệu', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Khả dụng theo tỉnh và tháng' })).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: /CSV toàn bộ/ }).click()
  const csvFile = await download
  expect(csvFile.suggestedFilename()).toMatch(/expert-.*csv/)
  const csvText = await readFile((await csvFile.path())!, 'utf8')
  expect(csvText).toContain('expert-monthly-v1')
  expect(csvText).toContain('"2024-02","",""')
  await page.getByRole('link', { name: 'Điều kiện QCVN', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Chưa đủ điều kiện kết luận vượt QCVN' })).toBeVisible()
})

test('Expert empty/error state and responsive layout', async ({ page }) => {
  await liveFixture(page)
  let fail = true
  await page.route('**/api/expert/**', route => route.fulfill(fail ? { status: 503, json: { detail: 'Published source unavailable' } } : { json: fixture.catalog }))
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/expert/seasonality')
  await expect(page.getByRole('alert')).toContainText('Published source unavailable')
  fail = false
  await page.getByRole('button', { name: 'Thử tải catalog lại' }).click()
  await expect(page.getByRole('heading', { name: 'Dữ liệu & điều kiện phân tích' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.screenshot({ path: '/tmp/clkk-expert-mobile.png', fullPage: true })
})

test('Public user cannot enter Expert or request its API through the page', async ({ page }) => {
  await liveFixture(page)
  await page.route('http://127.0.0.1:54321/rest/v1/profiles**', route => route.fulfill({ json: [{ id: '11111111-1111-4111-8111-111111111111', role: 'user', is_active: true }] }))
  let count = 0
  await page.route('**/api/expert/**', route => { count++; return route.fulfill({ status: 403, json: {} }) })
  await page.goto('/expert/correlation')
  await expect(page.getByRole('heading', { name: '403 — Không có quyền truy cập' })).toBeVisible()
  expect(count).toBe(0)
})
