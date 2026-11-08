import { expect, test } from '@playwright/test'
import { liveFixture } from './fixtures/live'

test('returning to a tab keeps the dashboard mounted while the admin profile is rechecked', async ({ page }) => {
  await liveFixture(page)
  await page.goto('/admin?mode=live')
  const dashboard = page.locator('.live-dashboard')
  await expect(dashboard).toBeVisible()
  const original = await dashboard.elementHandle()
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  let requested!: () => void
  const profileRequested = new Promise<void>(resolve => { requested = resolve })
  await page.route('http://127.0.0.1:54321/rest/v1/profiles**', async route => {
    requested()
    await pending
    await route.fulfill({ json: [{ id: '11111111-1111-4111-8111-111111111111', full_name: 'E2E Admin', role: 'user', is_active: true }] })
  })
  await page.evaluate(() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' })
    document.dispatchEvent(new Event('visibilitychange'))
  })
  await profileRequested
  await expect(dashboard).toBeVisible()
  expect(await dashboard.evaluate((node, old) => node === old, original)).toBe(true)
  await expect(page.getByText('Đang kiểm tra quyền truy cập…')).toHaveCount(0)
  release()
  await expect(page.getByText('403 — Không có quyền truy cập')).toBeVisible()
})
