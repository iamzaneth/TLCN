import { expect, test } from '@playwright/test'

// Opt-in actual backend + browser, no API interception and no production writes.
const base = process.env.TLCN_EXCEEDANCE_URL
for (const width of [1920,1440,1280,1024,768,390,360]) {
 test(`real exceedance eligibility at ${width}px`, async ({page}) => {
  test.skip(!base, 'Set TLCN_EXCEEDANCE_URL to the real running frontend')
  await page.setViewportSize({width,height:1000})
  for(const role of ['admin']) {
   await page.goto(`${base}${role === 'admin' ? '/admin' : ''}/exceedances`)
   await expect(page.getByText('Chưa đủ dữ liệu nồng độ phù hợp để đánh giá vượt ngưỡng QCVN.',{exact:true})).toBeVisible()
   await expect(page.getByRole('table')).toBeVisible()
   expect(await page.getByRole('table').locator('tbody tr').count()).toBeGreaterThan(0)
   await page.getByRole('table').locator('tbody tr button').first().click()
   await expect(page.getByRole('region',{name:'Chi tiết địa điểm'})).toBeVisible()
   expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBe(true)
   if(width===390 && role==='admin') await page.screenshot({path:'/tmp/tlcn-exceedance-real-mobile.png',fullPage:true})
  }
 })
}
test('real published Gold diagnostics retain timeline and modeled attribution',async({page})=>{
 test.skip(!base, 'Set TLCN_EXCEEDANCE_URL to the real running frontend')
 await page.goto(`${base}/admin/exceedances`)
 await page.getByLabel('Từ ngày').fill('2024-01-01')
 await page.getByLabel('Đến ngày').fill('2024-01-02')
 await page.getByLabel('Dữ liệu',{exact:true}).selectOption('historical')
 await expect(page.getByText(/Published Gold timeline:/)).toBeVisible()
 await expect(page.getByRole('table').locator('tbody tr').first()).toContainText('Mô hình CAMS')
 await expect(page.getByText('Chưa đủ dữ liệu nồng độ phù hợp để đánh giá vượt ngưỡng QCVN.',{exact:true})).toBeVisible()
})
