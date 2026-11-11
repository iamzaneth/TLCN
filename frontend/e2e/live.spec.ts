import { expect, test } from '@playwright/test'
import { liveFixture as fixture } from './fixtures/live'
import { captureScreenshot } from '../testing/artifacts'

test('explorer source tabs keep station groups, flat proxies, keyboard, filters and revisions independent', async ({page}) => {
 const f=await fixture(page)
 f.records.push({...f.station,id:'waqi:second',source_key:'second',display_name:'Second Hanoi station'})
 for (const role of ['user','admin']) {
  await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=live`)
  await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
  const explorer=page.getByRole('complementary',{name:'Danh sách địa điểm',exact:true})
  const stations=explorer.getByRole('tab',{name:/^Trạm quan trắc/}), proxies=explorer.getByRole('tab',{name:/^Đại diện địa phương/})
  const panel=explorer.getByRole('tabpanel')
  await expect(stations).toHaveAttribute('aria-selected','true')
  const hanoi=panel.locator('.live-province-group')
  const toggle=hanoi.getByRole('button',{name:'Hà Nội 2 trạm quan trắc',exact:true})
  await expect(toggle).toBeVisible();await expect(hanoi.locator('.live-location-row')).toHaveCount(2)
  const map=await page.locator('.live-map').elementHandle(), calls=f.metrics.detail
  await toggle.focus();await page.keyboard.press('Enter')
  await expect(toggle).toHaveAttribute('aria-expanded','false')
  f.station.overall_aqi=123;f.station.version=role==='user'?'20':'21';f.emit(f.station.version)
  await expect(hanoi.locator('.live-location-row').filter({hasText:'Hanoi test station'}).locator('.live-location-score b')).toHaveText('123')
  await expect(toggle).toHaveAttribute('aria-expanded','false')
  await stations.focus();await page.keyboard.press('ArrowRight')
  await expect(proxies).toBeFocused();await expect(proxies).toHaveAttribute('aria-selected','true')
  await expect(panel.locator('.live-province-group')).toHaveCount(0)
  await expect(panel.locator('.live-location-row')).toHaveCount(2)
  await expect(panel.locator('.live-location-warning')).toContainText('Tọa độ không khớp tỉnh khai báo')
  await expect(panel.locator('.live-location-row[data-source="waqi"]')).toHaveCount(0)
  await page.keyboard.press('Home');await expect(stations).toBeFocused()
  await expect(toggle).toHaveAttribute('aria-expanded','false')
  await explorer.getByRole('button',{name:'Mở tất cả',exact:true}).click()
  await expect(hanoi.locator('.live-location-row').first()).toBeVisible()
  await explorer.getByRole('button',{name:'Thu gọn',exact:true}).click()
  await expect(toggle).toHaveAttribute('aria-expanded','false')
  expect(f.metrics.detail).toBe(calls)
  expect(await page.locator('.live-map').evaluate((node,old)=>node===old,map)).toBe(true)
  await proxies.click();await panel.getByRole('button',{name:/^Đà Nẵng Điểm đại diện:/}).click()
  await expect(page.getByRole('heading',{name:'Đà Nẵng',exact:true}).first()).toHaveText('Đà Nẵng')
  await page.getByRole('button',{name:'← Danh sách địa điểm'}).click()
  await expect(proxies).toHaveAttribute('aria-selected','true')
  await page.getByLabel('Nguồn',{exact:true}).selectOption('waqi')
  await expect(stations).toHaveAttribute('aria-selected','true');await expect(proxies).toBeDisabled()
  await expect(panel.locator('.live-province-group')).toHaveCount(1)
  await panel.locator('.live-location-row').filter({hasText:'Hanoi test station'}).click()
  await expect(page.locator('.live-detail .live-station-address')).toHaveText('Hanoi test station')
  await page.getByRole('button',{name:'← Danh sách địa điểm'}).click()
  await expect(stations).toHaveAttribute('aria-selected','true')
  await page.getByLabel('Tìm địa điểm').fill('no-match')
  await expect(panel).toContainText('Không có địa điểm phù hợp')
 }
})

test('compact dashboard retains AQI, source clocks, pollutant units and on-demand diagnostics', async ({page}) => {
 await page.clock.install({time:new Date('2026-11-04T03:00:00Z')})
 const f=await fixture(page)
 for(const record of f.records) record.collected_at_utc='2026-11-04T02:55:00Z'
 f.station.observed_at_utc='2026-11-04T00:00:00Z'
 await page.route('**/api/live/locations?**', route => route.fulfill({json:{locations:f.records,total:f.records.length,limit:1000,offset:0,generated_at_utc:new Date().toISOString(),providers:[{source:'waqi',status:'partial',issues:[],latest_run_status:'partial'}]}}))
 for(const role of ['user','admin']) {
  await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=live`)
  const row=page.locator('.live-location-row[data-source="waqi"]')
  await expect(row).toContainText('Quan trắc: 3 giờ trước')
  await expect(row).toContainText('Đã cũ')
  await expect(row).not.toContainText('UID')
  await expect(page.getByText(/CẬP NHẬT ĐỊNH KỲ|Supabase · Snapshot|Dữ liệu có một phần|gom nhóm theo tỉnh/)).toHaveCount(0)
  const beforeHover=f.metrics.detail
  await page.locator('.live-marker-wrapper:has(.live-station)').focus()
  const preview=page.locator('.live-station-preview')
  await expect(preview.locator('time')).toHaveCount(1)
  await expect(preview.locator('time')).toHaveAttribute('datetime',f.station.observed_at_utc)
  await expect(preview).not.toContainText('UTC+7')
  expect(f.metrics.detail).toBe(beforeHover)
  await page.locator('.live-marker-wrapper:has(.live-station)').press('Enter')
  const detail=page.getByRole('complementary',{name:'Chi tiết địa điểm'})
  await expect(detail.locator('.live-aqi strong')).toHaveText(String(f.station.overall_aqi))
  await expect(detail.locator('time')).toHaveCount(1)
  await expect(detail.locator('.live-pollutants')).toContainText('Chỉ số IAQI')
  await expect(detail.locator('.live-pollutants')).not.toContainText('µg/m³')
  await expect(detail).not.toContainText(/UID|Lịch thu thập|Cơ sở độ mới|Vĩ độ|UTC\+7|chưa xác nhận|Hợp đồng/)
  await page.getByRole('button',{name:'← Danh sách địa điểm'}).click()
  await page.getByRole('tab',{name:/^Đại diện địa phương/}).click()
  await page.getByRole('tabpanel').getByRole('button',{name:/^Đà Nẵng Điểm đại diện:/}).click()
  await expect(detail.locator('.live-aqi strong')).toHaveText(String(f.proxy.overall_aqi))
  await expect(detail.locator('time')).toHaveAttribute('datetime',f.proxy.collected_at_utc!)
  await expect(detail).toContainText('Thu thập: 5 phút trước')
  await expect(detail.locator('.live-pollutants')).toContainText('µg/m³')
  await expect(detail.locator('.live-pollutants')).toContainText('23,4')
  await expect(detail).not.toContainText('Quan trắc:')
  if(role==='admin') {
   const diagnostics=page.locator('details.live-diagnostics')
   await expect(diagnostics).not.toHaveAttribute('open')
   await expect(page.locator('.live-admin-table')).toBeHidden()
   await diagnostics.getByText('Chẩn đoán vận hành',{exact:true}).click()
   await expect(page.locator('.live-admin-table')).toBeVisible()
   await expect(page.locator('.live-admin-table')).toContainText('Mismatched proxy')
  }
 }
})

test('station details lead with province and preserve the full source address at desktop and mobile widths', async ({browser}) => {
 test.setTimeout(60_000)
 const address='Long An: UBND Tp Tân An - 76 Hùng Vương - P.2 (KK)'
 for(const width of [1440,360])for(const role of ['user','admin']) {
  const page=await browser.newPage({viewport:{width,height:1000}})
  try {
   const f=await fixture(page)
   f.station.display_name=width===360?`${address} - Cổng quan trắc cuối khuôn viên, lối vào phía sau đường ${'Hùng Vương '.repeat(12)}(giữ nguyên địa chỉ nguồn)`:address
   f.station.province_code='80';f.station.province_name='Tây Ninh'
   f.station.declared_province_code='80';f.station.declared_province_name='Tây Ninh'
   await page.goto('http://127.0.0.1:5178/'+(role==='admin'?'admin':'')+'?mode=live')
   const row=page.locator('.live-location-row[data-source="waqi"]')
   await expect(row.locator('strong')).toHaveText(f.station.display_name)
   expect(await row.locator('strong').textContent()).toBe(f.station.display_name)
   await page.locator('.live-station').hover()
   const preview=page.locator('.live-station-preview')
   await expect(preview.locator('.live-preview-heading strong')).toHaveText('Tây Ninh')
   await expect(preview.locator('.live-station-address')).toHaveText(f.station.display_name)
   expect(await preview.locator('.live-station-address').textContent()).toBe(f.station.display_name)
   expect(f.metrics.detail).toBe(0)
   await page.locator('.live-marker-wrapper:has(.live-station)').press('Enter')
   await page.keyboard.press('Escape')
   await page.mouse.move(0,0)
   const detail=page.getByRole('complementary',{name:'Chi tiết địa điểm'})
   await expect(detail.locator('h2')).toHaveText('Tây Ninh')
   const fullAddress=detail.locator('.live-station-address')
   expect(await fullAddress.textContent()).toBe(f.station.display_name)
   const headingBox=(await detail.locator('h2').boundingBox())!,addressBox=(await fullAddress.boundingBox())!
   expect(addressBox.y).toBeGreaterThanOrEqual(headingBox.y+headingBox.height)
   expect(await fullAddress.evaluate(node=>node.scrollWidth<=node.clientWidth+1 && node.scrollHeight<=node.clientHeight+1 && getComputedStyle(node).textOverflow!=='ellipsis')).toBe(true)
   await page.getByRole('button',{name:'Mở bản đồ toàn màn hình',exact:true}).click()
   await page.getByRole('button',{name:'Địa điểm',exact:true}).click()
   await expect(detail).toBeVisible()
   await expect(detail.locator('h2')).toHaveText('Tây Ninh')
   expect(await fullAddress.textContent()).toBe(f.station.display_name)
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  } finally {await page.close()}
 }
})

test('province clicks synchronize Live User and both Admin modes without resetting filters', async ({page}) => {
 test.setTimeout(60_000)
 await fixture(page)
 for(const role of ['user','admin'])for(const mode of role === 'admin' ? ['live','historical'] : ['live']) {
  await page.mouse.move(0,0)
  await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=${mode}${mode==='live'?'&live_source=api_ninjas&live_freshness=fresh':'&source=cams&timeline_id=gold-pinned'}`)
  const map=page.locator(mode==='live'?'.live-map':'.historical-province-map')
  const province=map.locator('path[aria-label="Thành phố Đà Nẵng"]').first()
  await expect(province).toBeVisible()
  const instance=await map.elementHandle()
  const initialMetric=mode==='historical'?await page.getByRole('button',{name:'Chỉ số',exact:true}).getAttribute('title'):null
  if(mode==='live')await page.getByLabel('Tìm địa điểm').fill('test')
  await province.scrollIntoViewIfNeeded()
  const hit=await province.evaluate(element=>{
   const path=element as SVGPathElement,box=path.getBBox(),matrix=path.getScreenCTM()!
   for(let y=1;y<32;y++)for(let x=1;x<32;x++) {
    const point=new DOMPoint(box.x+box.width*x/32,box.y+box.height*y/32),screen=point.matrixTransform(matrix)
    if(path.isPointInFill(point)&&document.elementFromPoint(screen.x,screen.y)===path)return {x:screen.x,y:screen.y}
   }
   return null
  })
  expect(hit).not.toBeNull();await page.mouse.click(hit!.x,hit!.y)
  const scope=mode==='live'?page.getByLabel('Tỉnh / Thành phố'):page.getByRole('button',{name:'Khu vực',exact:true})
  if(mode==='live')await expect(scope).toHaveValue('48');else await expect(scope).toHaveAttribute('title','Đà Nẵng')
  await page.keyboard.press('Escape');await page.mouse.move(0,0)
  await map.getByTitle('Phóng to',{exact:true}).click()
  if(mode==='live')await expect(scope).toHaveValue('48');else await expect(scope).toHaveAttribute('title','Đà Nẵng')
  await map.click({position:{x:(await map.boundingBox())!.width-20,y:100}})
  if(mode==='live') {
   await expect(scope).toHaveValue('')
   await expect(page.getByLabel('Nguồn',{exact:true})).toHaveValue('api_ninjas')
   await expect(page.getByLabel('Độ mới',{exact:true})).toHaveValue('fresh')
   await expect(page.getByLabel('Tìm địa điểm')).toHaveValue('test')
   expect(new URL(page.url()).searchParams.has('live_province')).toBe(false)
   await scope.selectOption('01')
   await map.click({position:{x:(await map.boundingBox())!.width-20,y:100}})
   await expect(scope).toHaveValue('')
  } else {
   await expect(scope).toHaveAttribute('title','Toàn quốc')
   await expect(page.getByRole('button',{name:'Chỉ số',exact:true})).toHaveAttribute('title',initialMetric!)
   expect(new URL(page.url()).searchParams.get('timeline_id')).toBe('gold-pinned')
  }
  expect(await map.evaluate((node,old)=>node===old,instance)).toBe(true)
 }
})

test('Historical Admin exposes column and weather groups with the same pinned source and period',async({page})=>{
 await fixture(page)
 let calls=0
 await page.route(/\/api\/(?:admin\/)?dashboard(?:\?|$)/,route=>{
  calls++
  return route.fulfill({json:{provinceSnapshots:[{provinceCode:'01',provinceName:'Hà Nội',aqi:42,pm25:10,pm10:20,coColumn:120,t2m:-3,u10:-2}],
   dashboardTrendRecords:[{provinceCode:'01',date:'2025-01-01T17:00:00Z',pm25:10,pm10:20,coColumn:120,t2m:-3,u10:-2,metricSampleCounts:{coColumn:1,t2m:1,u10:1}}],
   emissionRecords:[],emissionSectors:[],priorityAreas:[],annualProvinceSummaries:[],metadata:{source:'cams',publishedTimelineId:'gold-pinned',compatibilityId:'cams-test',generation:'pinned',timezone:'Asia/Ho_Chi_Minh',start:'2025-01-01T17:00:00Z',end:'2025-01-01T17:00:00Z',observationStart:'2025-01-01T17:00:00Z',observationEnd:'2025-01-01T17:00:00Z',cadenceHours:1,metrics:{pm25:{unit:'µg/m³'},coColumn:{unit:'mg/m²'},t2m:{unit:'°C'},u10:{unit:'m/s'}}}}})
 })
 for(const role of ['admin']) {
  await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=historical&source=cams&timeline_id=gold-pinned`)
  const groups=page.getByLabel('Nhóm dữ liệu'),metric=page.getByRole('button',{name:'Chỉ số',exact:true})
  await expect(groups).toBeVisible()
  await expect(groups.locator('option[value="columns"]')).toBeEnabled()
  await expect(groups.locator('option[value="weather"]')).toBeEnabled()
  const before=calls,period=await page.getByLabel('Mốc giờ Việt Nam').inputValue()
  await groups.selectOption('columns');await expect(metric).toHaveAttribute('title','CO tổng cột')
  await metric.click();await expect(page.getByRole('option',{name:/CO tổng cột/})).toBeVisible()
  await expect(page.getByRole('option',{name:/Nhiệt độ/})).toHaveCount(0)
  await page.getByRole('option',{name:/CO tổng cột/}).click()
  await groups.selectOption('weather');await expect(metric).toHaveAttribute('title','Nhiệt độ 2 m')
  await metric.click();await page.getByRole('option',{name:/Gió 10 m hướng đông/}).click()
  await expect(metric).toHaveAttribute('title','Gió 10 m hướng đông')
  await expect(page.getByLabel('Mốc giờ Việt Nam')).toHaveValue(period)
  expect(new URL(page.url()).searchParams.get('timeline_id')).toBe('gold-pinned')
  expect(calls).toBe(before)
 }
})

test('Historical distinguishes a query gap from a source failure and retries environmental data',async({page})=>{
 await fixture(page)
 let unavailable=false,calls=0
 await page.route(/\/api\/(?:admin\/)?dashboard(?:\?|$)/,route=>{
  calls++
  return route.fulfill({json:{provinceSnapshots:[{provinceCode:'01',provinceName:'Hà Nội',aqi:42,pm25:10,pm10:20}],
   dashboardTrendRecords:[{provinceCode:'01',date:'2025-01-01T17:00:00Z',aqi:42,pm25:10,pm10:20}],
   emissionRecords:[],emissionSectors:[],priorityAreas:[],annualProvinceSummaries:[],metadata:{source:'cams',publishedTimelineId:'gold-pinned',compatibilityId:'cams-test',generation:'pinned',timezone:'Asia/Ho_Chi_Minh',queryStart:'2025-01-01T17:00:00Z',queryEnd:'2025-01-01T17:00:00Z',observationStart:'2025-01-01T17:00:00Z',observationEnd:'2025-01-01T17:00:00Z',
    environmentalStatus:unavailable?'unavailable':'empty',environmentalNote:unavailable?'Không tải được dữ liệu tổng cột/khí tượng. Vui lòng thử lại.':'Không có mẫu tổng cột/khí tượng hợp lệ trong khoảng thời gian đang chọn.',
    metrics:{pm25:{unit:'µg/m³'},...unavailable?{}:{coColumn:{unit:'mg/m²'},t2m:{unit:'°C'}}}}}})
 })
 unavailable=true
 await page.goto('/admin?mode=historical&source=cams&timeline_id=gold-pinned')
 const groups=page.getByLabel('Nhóm dữ liệu')
 await expect(page.getByText('Không tải được dữ liệu tổng cột/khí tượng. Vui lòng thử lại.',{exact:true})).toBeVisible()
 await expect(groups.locator('option[value="weather"]')).toHaveText('Khí tượng (lỗi tải dữ liệu)')
 const before=calls
 unavailable=false
 await page.getByRole('button',{name:'Tải lại dữ liệu',exact:true}).click()
 await expect(groups.locator('option[value="weather"]')).toBeEnabled()
 expect(calls).toBeGreaterThan(before)
})

test('shared AQI colors preserve independent API Ninjas and WAQI values and revisions',async({page})=>{
 const f=await fixture(page)
 f.proxy.overall_aqi=75;f.station.overall_aqi=121
 for(const role of ['user','admin']) {
  await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=live`)
  const province=page.locator('path[aria-label="Thành phố Đà Nẵng"]').first(),marker=page.locator('.live-station')
  const instance=await page.locator('.live-map').elementHandle()
  await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
  await expect(province).toHaveAttribute('fill','#ffde33')
  await expect(marker).toHaveText('121');await expect(marker).toHaveCSS('background-color','rgb(255, 153, 51)')
  await expect(page.locator('.live-station-pole')).toHaveCSS('background-color','rgb(255, 255, 255)')
  await expect(page.getByLabel('Thang màu AQI chung')).toBeVisible()
  await expect(page.locator('path[aria-label="Thành phố Huế"]').first()).toHaveAttribute('fill','#e7ecea')
  await province.focus()
  const preview=page.locator('.live-station-preview .live-preview-aqi b')
  await expect(preview).toHaveText('75');await expect(preview).toHaveCSS('background-color','rgb(255, 222, 51)')
  const reads=f.metrics.detail
  f.proxy.overall_aqi=121;f.proxy.version=role==='user'?'20':'30';f.emit(f.proxy.version,'api_ninjas')
  await expect(province).toHaveAttribute('fill','#ff9933')
  await expect(preview).toHaveText('121');await expect(preview).toHaveCSS('background-color','rgb(255, 153, 51)')
  await expect(marker).toHaveText('121')
  f.station.overall_aqi=200;f.station.version=role==='user'?'21':'31';f.emit(f.station.version)
  await expect(marker).toHaveText('200');await expect(marker).toHaveCSS('background-color','rgb(204, 0, 51)')
  await expect(page.locator('.live-station-pole')).toBeVisible()
  await expect(province).toHaveAttribute('fill','#ff9933');await expect(preview).toHaveText('121')
  expect(f.metrics.detail).toBe(reads)
  expect(await page.locator('.live-map').evaluate((node,old)=>node===old,instance)).toBe(true)
  f.proxy.overall_aqi=75;f.station.overall_aqi=121
 }
})

test('independent revisions, conditional reconciliation and Gold mode preservation',async({page})=>{
 const f=await fixture(page)
 await page.goto('/?mode=live&source=cams&timeline_id=gold-pinned')
 await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
 await expect(page.locator('.live-station')).toHaveText('87')
 await expect(page.locator('.live-proxy')).toHaveCount(0)
 expect(f.metrics.gold).toBe(0)
 const province=page.locator('path[aria-label="Thành phố Đà Nẵng"]').first()
 const oldFill=await province.getAttribute('fill'), instance=await page.locator('.live-map').elementHandle()
 f.proxy.overall_aqi=200;f.proxy.version='2';f.emit('2','api_ninjas')
 await expect(province).not.toHaveAttribute('fill',oldFill!)
 await expect(page.locator('.live-station')).toHaveText('87')
 const newFill=await province.getAttribute('fill')
 f.station.overall_aqi=151;f.station.version='3';f.emit('3')
 await expect(page.locator('.live-station')).toHaveText('151')
 await expect(province).toHaveAttribute('fill',newFill!)
 await expect(page.locator('.live-station')).toHaveCSS('background-color','rgb(204, 0, 51)')
 const unchanged=f.metrics.notModified;await page.getByRole('button',{name:'Cập nhật',exact:true}).click();await expect.poll(()=>f.metrics.notModified).toBeGreaterThan(unchanged)
 const calls=f.metrics.live;f.emit('3');f.emit('2');await page.waitForTimeout(650);expect(f.metrics.live).toBe(calls)
 await page.locator('.live-station').click()
 await expect(page.locator('.live-detail .live-station-address')).toHaveText(f.station.display_name)
 await expect(page.locator('.live-mode-selector')).toHaveCount(0)
 await expect(page.locator('.live-map')).toBeVisible()
 await page.keyboard.press('Escape')
 await page.mouse.move(0,0)
 await expect(page.locator('.live-station-preview')).toHaveCount(0)
 expect(await page.locator('.live-map').evaluate((node,old)=>node===old,instance)).toBe(true)
 f.station.overall_aqi=96;f.station.version='4';f.disconnect()
 await expect.poll(()=>f.metrics.connections).toBeGreaterThan(1)
 await expect(page.locator('.live-station')).toHaveText('96')
})

test('province preview, missing fill and station priority are source aware with no detail reads',async({page})=>{
 const f=await fixture(page);await page.goto('/')
 const province=page.locator('path[aria-label="Thành phố Đà Nẵng"]').first(), card=page.locator('.live-station-preview')
 const provincePoint = await province.evaluate(element => {
  const path=element as SVGPathElement, box=path.getBBox(), matrix=path.getScreenCTM()!
  for(let y=1;y<24;y++) for(let x=1;x<24;x++) {
    const point=new DOMPoint(box.x+box.width*x/24,box.y+box.height*y/24)
    const screen=point.matrixTransform(matrix)
    if(path.isPointInFill(point) && document.elementFromPoint(screen.x,screen.y)===path) return {x:screen.x,y:screen.y}
  }
  return null
 })
 expect(provincePoint).not.toBeNull()
 await page.mouse.move(provincePoint!.x,provincePoint!.y)
 await expect(card).toContainText('Điểm đại diện:')
 await expect(card).toContainText('Da Nang test proxy')
 await expect(card).toContainText('Thu thập: Dưới 1 phút trước')
 await expect(card).not.toContainText('Quan trắc')
 await page.locator('.live-station').hover()
 await expect(card).toContainText('Hanoi test station')
 await expect(card).toContainText('IAQI')
 await expect(card).not.toContainText('µg/m³')
 await card.hover();await page.waitForTimeout(250);await expect(card).toBeVisible()
 expect(f.metrics.detail).toBe(0)
 await page.keyboard.press('Escape');await expect(card).toHaveCount(0)
 const missing=page.locator('path[aria-label="Thành phố Huế"]').first()
 await expect(missing).toHaveAttribute('fill','#e7ecea')
 await missing.focus();await expect(card).toContainText('Chưa có dữ liệu đại diện địa phương trong bộ lọc hiện tại.')
 await page.keyboard.press('Escape')
 await province.focus();await page.keyboard.press('Enter')
 await expect(page.getByRole('heading',{name:'Đà Nẵng',exact:true}).first()).toHaveText('Đà Nẵng')
 await expect(page.locator('[aria-labelledby=province-current-heading]')).toContainText('23,4')
})

test('relative labels tick without network reads and reconcile when visible',async({page})=>{
 await page.clock.install({time:new Date('2026-11-04T03:00:00Z')})
 const f=await fixture(page)
 f.station.observed_at_utc='2026-11-04T02:50:00Z'
 f.station.collected_at_utc='2026-11-04T02:55:00Z'
 await page.goto('/');await expect(page.locator('.live-location-row').filter({hasText:'Hanoi test station'})).toContainText('Quan trắc: 10 phút trước')
 await page.waitForTimeout(1000)
 const calls=f.metrics.live, mapInstance=await page.locator('.live-map').elementHandle()
 // Keep transport paused while advancing the local minute timer. No new
 // snapshot, HTTP response or cache timestamp is available to reset source age.
 await page.evaluate(()=>Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'hidden'}))
 await page.clock.runFor(5*60_000)
 await expect(page.locator('.live-location-row').filter({hasText:'Hanoi test station'})).toContainText('Quan trắc: 15 phút trước')
 expect(f.metrics.live).toBe(calls);expect(f.metrics.detail).toBe(0)
 expect(await page.locator('.live-map').evaluate((node,old)=>node===old,mapInstance)).toBe(true)
 await page.clock.setSystemTime(new Date('2026-11-04T04:00:00Z'))
 await page.evaluate(()=>{Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'visible'});document.dispatchEvent(new Event('visibilitychange'))})
 await expect(page.locator('.live-location-row').filter({hasText:'Hanoi test station'})).toContainText('Quan trắc: 1 giờ 10 phút trước')
})

test('admin coverage, mismatches, filtering and stale proxies remain explicit',async({page})=>{
 const f=await fixture(page)
 f.proxy.collected_at_utc=new Date(Date.now()-3*3600000).toISOString()
 await page.goto('/admin?mode=live')
 await page.getByText('Chẩn đoán vận hành',{exact:true}).click()
 await expect(page.locator('.live-coverage')).toContainText('API Ninjas 1/34')
 await expect(page.locator('.live-admin-table')).toContainText('Mismatched proxy')
 await expect(page.locator('path[aria-label="Thành phố Đà Nẵng"]').first()).toHaveAttribute('stroke-dasharray','4 3')
 await page.locator('path[aria-label="Thành phố Đà Nẵng"]').first().focus()
 await expect(page.locator('.live-station-preview')).toContainText('Thu thập: 3 giờ trước')
 await page.keyboard.press('Escape')
 await page.getByLabel('Nguồn',{exact:true}).selectOption('api_ninjas')
 await expect(page.locator('.live-station')).toHaveCount(0)
 await page.getByLabel('Tỉnh / Thành phố').selectOption('48')
 await expect(page.locator('.live-admin-table')).not.toContainText('Mismatched proxy')
 await page.getByRole('button',{name:'Đặt lại',exact:true}).click()
 await expect(page.locator('.live-station')).toHaveCount(1)
})

test('touch province and station previews are clamped, map navigation keeps its instance',async({page})=>{
 await page.setViewportSize({width:360,height:844});await fixture(page);await page.goto('/')
 const map=page.locator('.live-map'), instance=await map.elementHandle()
 await page.locator('.live-station').click()
 const card=page.locator('.live-station-preview')
 await expect(card).toBeVisible()
 const bounds=(await map.boundingBox())!, box=(await card.boundingBox())!
 expect(box.x).toBeGreaterThanOrEqual(bounds.x);expect(box.x+box.width).toBeLessThanOrEqual(bounds.x+bounds.width+1)
 expect(box.y+box.height).toBeLessThanOrEqual(bounds.y+bounds.height+1)
 expect(await card.evaluate(e=>e.scrollHeight<=e.clientHeight)).toBe(true)
 await card.getByRole('button',{name:'Đóng thông tin trên bản đồ'}).click()
 await page.getByTitle('Phóng to',{exact:true}).click()
 await page.getByTitle('Thu nhỏ',{exact:true}).click()
 await map.focus();await page.keyboard.press('ArrowLeft')
 expect(await map.evaluate((node,old)=>node===old,instance)).toBe(true)
})

test('WAQI-only clusters retain each station identity and never aggregate AQI',async({page})=>{
 const f=await fixture(page)
 // Add a second real-shaped fixture station at identical coordinates.
 const duplicate={...f.station,id:'waqi:other',source_key:'other',display_name:'Second station'}
 await page.route('**/api/live/locations?**',route=>route.fulfill({json:{locations:[f.station,duplicate,f.proxy],total:3,limit:1000,offset:0,generated_at_utc:new Date().toISOString()}}))
 await page.goto('/');await expect(page.locator('.live-cluster')).toHaveText('2')
 await page.locator('.live-cluster').click()
 await expect(page.locator('.live-cluster-list')).toContainText('Second station')
 await expect(page.locator('.live-cluster-list')).not.toContainText('Da Nang test proxy')
})

test('responsive visual matrix preserves public Live and both Admin modes', async ({page}) => {
 test.setTimeout(180_000)
 await fixture(page)
 for (const width of [1920,1440,1280,1024,768,390,360]) {
  await page.setViewportSize({width,height:width < 600 ? 844 : 1000})
  for (const role of ['user','admin']) for (const mode of (role==='admin'?['live','historical']:['live'])) {
   await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=${mode}`)
   if (mode === 'live') {await expect(page.locator('.live-station')).toHaveCount(1);await expect(page.locator('.leaflet-natural-earth-terrain-pane')).toHaveCount(0)}
   else {
    await expect(page.getByRole('heading',{name:role === 'admin' ? 'Tổng quan điều hành' : 'Chất lượng không khí',exact:true})).toBeVisible()
    await expect(page.locator('.historical-province-map')).toBeVisible()
    await expect(page.locator('.leaflet-natural-earth-terrain-pane')).toHaveCount(0)
    await expect(page.locator('.historical-province-map .world-basemap-layer path').first()).toHaveCSS('fill','rgb(242, 244, 236)')
   }
   await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBe(true)
   await captureScreenshot(page, `choropleth-${role}-${mode}-${width}.png`, true)
  }
 }
})


test('mobile province tap pins the proxy card instead of bubbling to map dismissal',async({browser})=>{
 const context=await browser.newContext({hasTouch:true,isMobile:true,viewport:{width:390,height:844}})
 try {
  const page=await context.newPage();await fixture(page)
  await page.goto('http://127.0.0.1:5178/?mode=live&live_source=api_ninjas')
  const shape=page.locator('path.live-province-shape[aria-label="Thành phố Đà Nẵng"]')
  await expect(shape).not.toHaveAttribute('fill','#e7ecea')
  await shape.scrollIntoViewIfNeeded()
  const point=await shape.evaluate(element=>{
    const path=element as SVGPathElement, box=path.getBBox(), matrix=path.getScreenCTM()!
    for(let y=1;y<32;y++)for(let x=1;x<32;x++) {
      const p=new DOMPoint(box.x+box.width*x/32,box.y+box.height*y/32),s=p.matrixTransform(matrix)
      if(path.isPointInFill(p)&&document.elementFromPoint(s.x,s.y)===path)return{x:s.x,y:s.y}
    }
    return null
  })
  expect(point).not.toBeNull();await page.touchscreen.tap(point!.x,point!.y)
  await expect(page.locator('.live-station-preview')).toContainText('Da Nang test proxy')
  await expect(page.getByRole('heading',{name:'Đà Nẵng',exact:true}).first()).toHaveText('Đà Nẵng')
  await page.waitForTimeout(300);await expect(page.locator('.live-station-preview')).toBeVisible()
 } finally {await context.close()}
})


test('Vietnam overview limits wheel, buttons and keyboard on both modes and resizes',async({page})=>{
 test.setTimeout(120_000)
 await fixture(page)
 for(const role of ['user','admin'])for(const mode of (role==='admin'?['live','historical']:['live'])) {
  await page.setViewportSize({width:1440,height:1000})
  await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=${mode}`)
  const map=page.locator(mode==='live'?'.live-map':'.historical-province-map')
  await expect(map).toBeVisible()
  const out=map.getByTitle('Thu nhỏ',{exact:true}), into=map.getByTitle('Phóng to',{exact:true})
  await expect(out).toHaveClass(/leaflet-disabled/)
  const shape=map.locator('path[aria-label="Thành phố Hà Nội"]').first()
  const initial=await shape.boundingBox()
  const instance=await map.elementHandle()
  await map.hover();await page.mouse.wheel(0,6000);await page.waitForTimeout(400)
  await map.focus();for(let i=0;i<5;i++)await page.keyboard.press('-')
  await expect(out).toHaveClass(/leaflet-disabled/)
  const after=await shape.boundingBox()
  expect(after!.width).toBeCloseTo(initial!.width,0)
  await into.click();await expect(out).not.toHaveClass(/leaflet-disabled/)
  await out.click();await expect(out).toHaveClass(/leaflet-disabled/)
  await page.setViewportSize({width:360,height:844})
  await expect(out).toHaveClass(/leaflet-disabled/)
  // Every province and both archipelago display geometries remain visible.
  const bounds=(await map.boundingBox())!
  const paths=await map.locator('path[aria-label]').all()
  expect(paths).toHaveLength(36)
  await expect.poll(async()=>{
   const current=(await map.boundingBox())!
   for(const path of paths) {
    const box=(await path.boundingBox())!
    if(box.x<current.x-2 || box.y<current.y-2 || box.x+box.width>current.x+current.width+2 || box.y+box.height>current.y+current.height+2)return false
   }
   return true
  }).toBe(true)
  expect(bounds.width).toBeGreaterThan(250)
  expect(await map.evaluate((node,old)=>node===old,instance)).toBe(true)
  await page.setViewportSize({width:1440,height:1000})
  await expect(out).toHaveClass(/leaflet-disabled/)
 }
})

test('cursor previews stay reachable, fit viewport edges and pin without moving the map',async({page})=>{
 test.setTimeout(60_000)
 const f=await fixture(page)
 for(const role of ['user','admin']) {
  await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=live`)
  await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
  const map=page.locator('.live-map'),instance=await map.elementHandle()
  const station=page.locator('.live-station'),card=page.locator('.live-station-preview')
  const marker=(await station.boundingBox())!,pointer={x:marker.x+marker.width/2,y:marker.y+marker.height/2}
  const reads={...f.metrics}
  await page.mouse.move(pointer.x,pointer.y)
  await expect(card).toContainText('Hanoi test station')
  await expect(card.getByRole('button',{name:/Xem chi tiết/})).toHaveCount(0)
  const start=(await card.boundingBox())!
  expect(pointer.x < start.x || pointer.x > start.x+start.width || pointer.y < start.y || pointer.y > start.y+start.height).toBe(true)
  expect([start.x-pointer.x,start.x+start.width-pointer.x,start.y-pointer.y,start.y+start.height-pointer.y].some(value=>Math.abs(value)<=1)).toBe(true)
  expect(start.y).toBeGreaterThanOrEqual(8);expect(start.y+start.height).toBeLessThanOrEqual(1000-7)
  await card.hover()
  await page.waitForTimeout(300)
  expect(await card.boundingBox()).toEqual(start)
  expect(f.metrics.detail).toBe(reads.detail);expect(f.metrics.live).toBe(reads.live)
  expect(await card.evaluate(e=>e.scrollHeight<=e.clientHeight)).toBe(true)
  await station.click()
  await expect(page.locator('.live-detail .live-station-address')).toHaveText('Hanoi test station')
  expect(await card.boundingBox()).toEqual(start)
  expect(await map.evaluate((node,old)=>node===old,instance)).toBe(true)
  await page.keyboard.press('Escape');await expect(card).toHaveCount(0)
  // Clamp near the right/bottom viewport edge, using genuine Leaflet hover events.
  const province=map.locator('path[aria-label="Thành phố Đà Nẵng"]').first()
  const bounds=(await map.boundingBox())!,right=Math.min(bounds.x+bounds.width,1440)-12,bottom=Math.min(bounds.y+bounds.height,1000)-12
  await province.dispatchEvent('mouseover',{clientX:right,clientY:bottom})
  await expect(card).toContainText('Da Nang test proxy')
  const edge=(await card.boundingBox())!
  expect(edge.x+edge.width).toBeLessThanOrEqual(Math.min(bounds.x+bounds.width-7,1440-7))
  expect(edge.y+edge.height).toBeLessThanOrEqual(1000-7)
  await card.hover();await page.waitForTimeout(250)
  expect(await card.boundingBox()).toEqual(edge)
  await page.keyboard.press('Escape');await expect(card).toHaveCount(0)
 }
})


test('hover updates reuse cards without restyling unrelated provinces in either data mode',async({page})=>{
 test.setTimeout(60_000)
 const f=await fixture(page)
 for(const role of ['user','admin'])for(const mode of (role==='admin'?['live','historical']:['live'])) {
  // Previous route's detail action must not leave the real pointer over a
  // different province while the next map initializes beneath it.
  await page.mouse.move(8,8)
  await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=${mode}`)
  const map=page.locator(mode==='live'?'.live-map':'.historical-province-map')
  const first=mode==='live'?map.locator('.live-marker-wrapper').first():map.locator('path[aria-label="Thành phố Hà Nội"]').first()
  const next=map.locator('path[aria-label="Thành phố Đà Nẵng"]').first()
  await expect(first).toBeVisible()
  if(mode==='live') {
   await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
   await expect(next).not.toHaveAttribute('fill','#e7ecea')
  } else await expect(first).toHaveAttribute('fill','#00e400')
  // Finish font/ResizeObserver layout before measuring hover-only mutations.
  await page.evaluate(async()=>{await document.fonts.ready;await new Promise<void>(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())))})
  const untouched=map.locator('path[aria-label="Thành phố Huế"]').first()
  await untouched.evaluate(node=>{
   node.setAttribute('data-style-writes','0')
   new MutationObserver(records=>node.setAttribute('data-style-writes',String(Number(node.getAttribute('data-style-writes'))+records.length)))
    // Geometry ('d') can change during Leaflet's initial bounds correction;
    // zoom/pan geometry is covered separately. Measure hover style work here.
    .observe(node,{attributes:true,attributeFilter:['fill','stroke','stroke-width','fill-opacity','class']})
  })
  const marker=mode==='live'?await map.locator('.live-marker-wrapper').first().elementHandle():null
  const reads={...f.metrics}
  const card=page.locator(mode==='live'?'.live-station-preview':'.province-map-popover')
  await first.dispatchEvent('mouseover',{clientX:460,clientY:650})
  await expect(card).toContainText('Hà Nội')
  const instance=await card.elementHandle()
  for(let i=0;i<8;i++)await first.dispatchEvent('mouseover',{clientX:460+i,clientY:650})
  await first.dispatchEvent('mouseout',{relatedTarget:await next.elementHandle()})
  await next.dispatchEvent('mouseover',{clientX:490,clientY:660})
  await expect(card).toContainText('Đà Nẵng')
  expect(await card.evaluate((node,old)=>node===old,instance)).toBe(true)
  await expect(untouched).toHaveAttribute('data-style-writes','0')
  expect(f.metrics.detail).toBe(reads.detail);expect(f.metrics.live).toBe(reads.live)
  if(marker)expect(await map.locator('.live-marker-wrapper').first().evaluate((node,old)=>node===old,marker)).toBe(true)
  const details=mode==='live'?card.locator('.live-preview-heading'):card.getByRole('link',{name:'Xem chi tiết ↗'})
  await details.hover();await page.waitForTimeout(100)
  const bounds=await card.boundingBox()
  await page.mouse.move(bounds!.x+40,bounds!.y+40);await details.hover();await page.waitForTimeout(200)
  expect(await card.boundingBox()).toEqual(bounds)
  await page.keyboard.press('Escape');await expect(card).toHaveCount(0)
 }
})

test('legacy User Historical bookmark opens Live and does not request historical dashboard data',async({page})=>{
 const f=await fixture(page)
 await page.goto('/?mode=historical&source=cams&timeline_id=gold-pinned')
 await expect(page.locator('.live-map')).toBeVisible()
 await expect(page.locator('.live-mode-selector')).toHaveCount(0)
 await expect(page.getByLabel('Tỉnh / Thành phố')).toHaveValue('')
 await expect.poll(()=>new URL(page.url()).searchParams.has('mode')).toBe(false)
 await expect.poll(()=>new URL(page.url()).searchParams.has('timeline_id')).toBe(false)
 expect(f.metrics.gold).toBe(0)
})

test('selecting a Live province loads independent CAMS history on demand and keeps the Live map active',async({page})=>{
 const f=await fixture(page)
 const requests: URL[]=[]
 await page.route('**/api/gold/model-aqi?**',route=>{
  const url=new URL(route.request().url());requests.push(url)
  return route.fulfill({json:{rows:[
   {aqi_date_local:'2026-11-05',aqi:31},
   {aqi_date_local:'2026-11-07',aqi:44},
  ],missing_scopes:[],method_version:'cams-model-aqi-trapezoidal-v2'}})
 })
 await page.goto('/')
 await page.getByLabel('Tỉnh / Thành phố').selectOption('48')
 const panel=page.locator('.province-live-history')
 await expect(panel.getByRole('heading',{name:'Đà Nẵng'}).first()).toBeVisible()
 await expect(panel).toContainText('BẢN TIN LỊCH SỬ · CAMS')
 await expect(panel).toContainText('AQI mô hình · 2 ngày có dữ liệu')
 await expect(panel).toContainText('Trung bình: 37,5')
 await expect(panel.getByRole('link',{name:'Xem lịch sử đầy đủ của tỉnh →'})).toHaveAttribute('href','/province/48?source=cams')
 expect(requests).toHaveLength(1)
 expect(requests[0].searchParams.get('admin_code')).toBe('48')
 expect(requests[0].searchParams.get('resolution')).toBe('daily')
 expect(requests[0].searchParams.get('start')).toContain('+07:00')
 await expect(page.locator('.live-connection')).toBeVisible()
 await expect(page.locator('.live-map')).toBeVisible()
 expect(f.metrics.gold).toBe(0)
 await panel.getByLabel('Khoảng').selectOption('30')
 await expect.poll(()=>requests.length).toBe(2)
 expect(requests[1].searchParams.get('admin_code')).toBe('48')
})

test('Stream fullscreen keeps the map and opens live details in a dismissible right drawer',async({page})=>{
 test.setTimeout(60_000)
 const f=await fixture(page)
 for(const role of ['user','admin']) {
  const initialReconciliations=f.metrics.notModified
  await page.goto(`/${role === 'admin' ? 'admin' : ''}?mode=live`)
  await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
  await expect.poll(()=>f.metrics.notModified).toBeGreaterThan(initialReconciliations)
  const map=page.locator('.live-map'),instance=await map.elementHandle()
  const reads={...f.metrics}
  await page.getByRole('button',{name:'Mở bản đồ toàn màn hình',exact:true}).click()
  const dialog=page.getByRole('dialog',{name:'Bản đồ Stream toàn màn hình',exact:true})
  await expect(dialog).toBeVisible()
  await expect.poll(async()=>Math.round((await dialog.boundingBox())!.width)).toBe(1440)
  expect(await map.evaluate((node,old)=>node===old,instance)).toBe(true)
  expect(await page.getByLabel('Nguồn',{exact:true}).evaluate(node=>!!node.closest('[inert]'))).toBe(true)
  // Wait for Leaflet's fullscreen resize before placing a real pointer.
  await page.waitForTimeout(400)
  await page.locator('.live-station').hover()
  const card=dialog.locator('.live-station-preview')
  await expect(card).toContainText('Hanoi test station')
  expect(f.metrics.detail).toBe(reads.detail);expect(f.metrics.live).toBe(reads.live)
  await page.locator('.live-station').click()
  const drawer=dialog.getByRole('region',{name:'Cửa sổ thông tin địa điểm'})
  await expect(drawer).toHaveAttribute('data-open','true')
  await expect(drawer.locator('.live-detail .live-station-address')).toHaveText('Hanoi test station')
  await expect(card).toHaveCount(0)
  await expect.poll(async()=>Math.round((await drawer.boundingBox())!.x+(await drawer.boundingBox())!.width)).toBe(1440)
  const detailCount=f.metrics.detail
  f.station.overall_aqi=role==='user'?121:151;f.station.version=role==='user'?'10':'11';f.emit(f.station.version)
  await expect(drawer.locator('.live-aqi strong')).toHaveText(String(f.station.overall_aqi))
  await expect(page.locator('.live-station')).toHaveText(String(f.station.overall_aqi))
  await expect.poll(()=>f.metrics.detail).toBeGreaterThan(detailCount)
  await page.getByRole('button',{name:'Đóng cửa sổ chi tiết',exact:true}).click()
  await expect(drawer).not.toBeVisible()
  const cachedReads=f.metrics.detail
  await dialog.getByRole('button',{name:'Địa điểm',exact:true}).click()
  await expect(drawer).toBeVisible()
  expect(f.metrics.detail).toBe(cachedReads)
  await page.keyboard.press('Escape');await expect(drawer).not.toBeVisible()
  await page.keyboard.press('Escape');await expect(dialog).toHaveCount(0)
  await expect(page.locator('.live-detail .live-station-address')).toHaveText('Hanoi test station')
  expect(await map.evaluate((node,old)=>node===old,instance)).toBe(true)
  expect(await page.evaluate(()=>document.body.style.overflow)).not.toBe('hidden')
  expect(await page.getByLabel('Nguồn',{exact:true}).evaluate(node=>!!node.closest('[inert]'))).toBe(false)
 }
})

test('mobile fullscreen drawer supports touch, source details, close and viewport bounds',async({browser})=>{
 test.setTimeout(60_000)
 for(const width of [360,390])for(const role of ['user','admin']) {
  const context=await browser.newContext({hasTouch:true,isMobile:true,viewport:{width,height:844},reducedMotion:'reduce'})
  try {
   const page=await context.newPage();await fixture(page)
   await page.goto(`http://127.0.0.1:5178/${role === 'admin' ? 'admin' : ''}?mode=live`)
   await expect(page.locator('.live-station')).toBeVisible()
   const instance=await page.locator('.live-map').elementHandle()
   await page.getByRole('button',{name:'Mở bản đồ toàn màn hình',exact:true}).tap()
   const dialog=page.getByRole('dialog',{name:'Bản đồ Stream toàn màn hình',exact:true})
   await expect(dialog).toBeVisible()
   await page.locator('.live-station').tap()
   const drawer=page.locator('.live-detail-container')
   await expect(drawer).toHaveAttribute('data-open','true')
   await expect(drawer.locator('.live-detail .live-station-address')).toHaveText('Hanoi test station')
   const box=(await drawer.boundingBox())!
   expect(box.x).toBeGreaterThanOrEqual(0);expect(box.x+box.width).toBeLessThanOrEqual(width)
   expect(box.y+box.height).toBeLessThanOrEqual(844)
   await page.getByRole('button',{name:'Đóng cửa sổ chi tiết',exact:true}).tap()
   await expect(drawer).not.toBeVisible()
   await dialog.getByRole('button',{name:'Địa điểm',exact:true}).tap()
   await drawer.getByRole('button',{name:'← Danh sách địa điểm',exact:true}).tap()
   await drawer.getByRole('tab',{name:/^Đại diện địa phương/}).tap()
   await drawer.getByRole('button',{name:/^Đà Nẵng Điểm đại diện:/}).tap()
   await expect(drawer.locator('.live-detail h2')).toHaveText('Đà Nẵng')
   await expect(drawer).toContainText('không phải trung bình toàn tỉnh')
   await expect(drawer.locator('.live-pollutants')).toContainText('µg/m³')
   await page.touchscreen.tap(4,200);await expect(drawer).not.toBeVisible()
   await page.getByRole('button',{name:'Thoát bản đồ toàn màn hình',exact:true}).tap()
   await expect(dialog).toHaveCount(0)
   expect(await page.locator('.live-map').evaluate((node,old)=>node===old,instance)).toBe(true)
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  } finally {await context.close()}
 }
})

test('fullscreen contains keyboard focus and ignores retired User Historical mode',async({page})=>{
 await fixture(page);await page.goto('/?mode=live')
 await expect(page.locator('.live-station')).toBeVisible()
 const instance=await page.locator('.live-map').elementHandle()
 await page.getByRole('button',{name:'Mở bản đồ toàn màn hình',exact:true}).focus()
 await page.keyboard.press('Enter')
 const dialog=page.getByRole('dialog',{name:'Bản đồ Stream toàn màn hình',exact:true})
 await expect(dialog).toBeVisible()
 await dialog.getByRole('button',{name:'Địa điểm',exact:true}).focus();await page.keyboard.press('Shift+Tab')
 expect(await dialog.evaluate(node=>node.contains(document.activeElement))).toBe(true)
 await page.evaluate(()=>{history.pushState(null,'','/?mode=historical');window.dispatchEvent(new PopStateEvent('popstate'))})
 await expect(dialog).toHaveCount(0)
 await expect(page.locator('.live-map')).toBeVisible()
 await expect(page.locator('.live-mode-selector')).toHaveCount(0)
 expect(await page.evaluate(()=>document.querySelectorAll('[inert]').length)).toBe(0)
 expect(await page.evaluate(()=>document.documentElement.style.overflow)).not.toBe('hidden')
 await page.goBack()
 await expect(page.locator('.live-map')).toBeVisible()
 await expect(dialog).toHaveCount(0)
 expect(await page.locator('.live-map').evaluate((node,old)=>node===old,instance)).toBe(true)
})
