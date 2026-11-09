import { expect, test } from '@playwright/test'
import { liveFixture } from './fixtures/live'

// Non-production API fixture: an ineligible concentration, never a fabricated exceedance.
const fixture = {
 candidate_count: 1, eligible_count: 0, eligible_percentage: 0, exceeding_locations: null, exceeding_windows: null, exceeding_days: null,
 candidates: [{location_id:'api_ninjas:test-only',location_name:'Synthetic Hà Nội',province_code:'01',source:'api_ninjas',pollutant:'pm25',value:60,native_unit:'µg/m³',observed_at:null,collected_at:'2026-11-04T00:00:00Z',measurement_type:'unknown',averaging_basis:'snapshot',reasons:['unverified_reference_volume','unverified_hourly_mean'],publication_id:null}],total:1,
 scope:'Synthetic diagnostic fixture',reasons:{unverified_reference_volume:1,unverified_hourly_mean:1},publication_id:null,
 message:'Chưa đủ dữ liệu nồng độ phù hợp để đánh giá vượt ngưỡng QCVN.'
}
for (const width of [1920,1440,1280,1024,768,390,360]) {
 test(`exceedance diagnostics, calendar and detail at ${width}px`, async ({page}) => {
  await liveFixture(page)
  await page.setViewportSize({width,height:1000})
  const queries: URL[]=[]
  await page.route('**/api/exceedances/summary?*', async route => {queries.push(new URL(route.request().url()));await route.fulfill({json:fixture})})
  for (const role of ['admin']) {
   await page.goto(`${role === 'admin' ? '/admin' : ''}/exceedances`)
   await expect(page.getByText(fixture.message,{exact:true})).toBeVisible()
   await expect(page.getByRole('button',{name:'Synthetic Hà Nội'})).toBeVisible()
   await page.getByRole('button',{name:'Synthetic Hà Nội'}).click()
   const details=page.getByRole('region',{name:'Chi tiết địa điểm'})
   await expect(details).toContainText('Chưa xác minh thể tích khí chuẩn')
   await expect(details.getByRole('link',{name:'Mở chi tiết tỉnh / bản đồ'})).toHaveAttribute('href',`${role === 'admin' ? '/admin' : ''}/province/01`)
   await page.getByLabel('Lịch đánh giá').getByRole('button').first().click()
   await expect(page.getByText(/Không có trung bình 24 giờ tương thích/)).toBeVisible()
   await page.getByLabel('Sắp xếp').selectOption('source')
   await expect.poll(()=>queries.at(-1)?.searchParams.get('sort')).toBe('source')
   await expect(page.getByRole('region',{name:'Dòng thời gian'})).toContainText('Chưa có cửa sổ hợp lệ')
   if(role==='admin') await expect(page.getByText('Chẩn đoán độ phù hợp',{exact:true})).toBeVisible()
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true)
  }
 })
}
test('source filters, loading and source failures do not become compliance', async ({page})=>{
 await liveFixture(page)
 await page.route('**/api/exceedances/summary?*',route=>route.fulfill({status:503,json:{detail:'Selected analytical source unavailable'}}))
 await page.goto('/admin/exceedances')
 await expect(page.getByRole('alert')).toContainText('Selected analytical source unavailable')
 await page.getByLabel('Dữ liệu',{exact:true}).selectOption('historical')
 await expect(page.getByLabel('Nguồn',{exact:true}).getByRole('option',{name:'Mô hình CAMS'})).toHaveCount(1)
})
