import { expect, test } from '@playwright/test'
import { liveFixture } from './fixtures/live'

test('public dashboard uses root and removes user and signup routes', async ({ page }) => {
  await liveFixture(page)
  await page.goto('/')
  await expect(page.locator('.live-dashboard')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Vượt ngưỡng quy chuẩn', exact: true })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Trang người dùng', exact: true })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Đăng ký', exact: true })).toHaveCount(0)
  for (const path of ['/user', '/user/province/01', '/signup', '/exceedances']) {
    await page.goto(path)
    await expect(page.getByRole('heading', { name: 'Không tìm thấy trang' })).toBeVisible()
  }
})

test('login offers only sign in and returns to root', async ({ page }) => {
  await page.route('http://127.0.0.1:54321/**', route => route.fulfill({ json: {} }))
  await page.goto('/login')
  await expect(page.getByRole('heading', { name: 'Đăng nhập', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: '← Về trang chủ' })).toHaveAttribute('href', '/')
  await expect(page.getByText('Đăng ký', { exact: true })).toHaveCount(0)
  await expect(page.locator('input')).toHaveCount(2)
})

test('user cannot access admin exceedances', async ({ page }) => {
  await liveFixture(page)
  await page.route('http://127.0.0.1:54321/rest/v1/profiles**', route => route.fulfill({ json: [{ id: '11111111-1111-4111-8111-111111111111', role: 'user', is_active: true }] }))
  await page.goto('/admin/exceedances')
  await expect(page.getByText('403 — Không có quyền truy cập')).toBeVisible()
})
