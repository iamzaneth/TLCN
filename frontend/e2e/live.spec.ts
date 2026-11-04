import { expect, test } from '@playwright/test'
import { liveFixture as fixture } from './fixtures/live'
import { captureScreenshot } from '../testing/artifacts'

test('independent revisions, conditional reconciliation and Gold mode preservation',async({page})=>{
 const f=await fixture(page)
 await page.goto('/user?mode=live&source=cams&timeline_id=gold-pinned')
 await expect(page.getByText('Realtime đã kết nối',{exact:true})).toBeVisible()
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
 await expect(page.locator('.live-detail h2')).toHaveText(f.station.display_name)
 await page.getByRole('button',{name:'Historical Analysis',exact:true}).click()
 await expect(page.getByRole('heading',{name:'Chất lượng không khí',exact:true})).toBeVisible()
 await expect(page.locator('.live-station-preview')).toHaveCount(0)
 await expect(page.getByRole('region',{name:'Bản đồ chất lượng không khí Việt Nam'}).locator('path[aria-label="Thành phố Hà Nội"]').first()).toHaveAttribute('fill','#00e400')
 await page.goBack()
 await expect(page.locator('.live-detail h2')).toHaveText(f.station.display_name)
 expect(await page.locator('.live-map').evaluate((node,old)=>node===old,instance)).toBe(true)
 f.station.overall_aqi=96;f.station.version='4';f.disconnect()
 await expect.poll(()=>f.metrics.connections).toBeGreaterThan(1)
 await expect(page.locator('.live-station')).toHaveText('96')
})

test('province preview, missing fill and station priority are source aware with no detail reads',async({page})=>{
 const f=await fixture(page);await page.goto('/user')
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
 await expect(card).toContainText('Điểm đại diện tỉnh')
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
 await missing.focus();await expect(card).toContainText('Chưa có dữ liệu API Ninjas hợp lệ')
 await page.keyboard.press('Escape')
 await province.focus();await page.keyboard.press('Enter')
 await expect(page.locator('.live-detail h2')).toHaveText('Đà Nẵng')
 await expect(page.locator('.live-pollutants')).toContainText('23,4')
})

test('relative labels tick without network reads and reconcile when visible',async({page})=>{
 await page.clock.install({time:new Date('2026-11-04T03:00:00Z')})
 const f=await fixture(page)
 f.station.observed_at_utc='2026-11-04T02:50:00Z'
 f.station.collected_at_utc='2026-11-04T02:55:00Z'
 await page.goto('/user');await expect(page.locator('.live-location-row').filter({hasText:'Hanoi test station'})).toContainText('Quan trắc: 10 phút trước')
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
 await page.goto('/admin')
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
 await page.setViewportSize({width:360,height:844});await fixture(page);await page.goto('/user')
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
 await page.goto('/user');await expect(page.locator('.live-cluster')).toHaveText('2')
 await page.locator('.live-cluster').click()
 await expect(page.locator('.live-cluster-list')).toContainText('Second station')
 await expect(page.locator('.live-cluster-list')).not.toContainText('Da Nang test proxy')
})

test('responsive visual matrix preserves all four dashboard routes', async ({page}) => {
 test.setTimeout(180_000)
 await fixture(page)
 for (const width of [1920,1440,1280,1024,768,390,360]) {
  await page.setViewportSize({width,height:width < 600 ? 844 : 1000})
  for (const role of ['user','admin']) for (const mode of ['live','historical']) {
   await page.goto(`/${role}?mode=${mode}`)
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
  await page.goto('http://127.0.0.1:5178/user?mode=live&live_source=api_ninjas&live_province=48')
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
  await expect(page.locator('.live-detail h2')).toHaveText('Đà Nẵng')
  await page.waitForTimeout(300);await expect(page.locator('.live-station-preview')).toBeVisible()
 } finally {await context.close()}
})


test('Vietnam overview limits wheel, buttons and keyboard on both modes and resizes',async({page})=>{
 test.setTimeout(120_000)
 await fixture(page)
 for(const role of ['user','admin'])for(const mode of ['live','historical']) {
  await page.setViewportSize({width:1440,height:1000})
  await page.goto(`/${role}?mode=${mode}`)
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
  await page.goto(`/${role}?mode=live`)
  await expect(page.getByText('Realtime đã kết nối',{exact:true})).toBeVisible()
  const map=page.locator('.live-map'),instance=await map.elementHandle()
  const station=page.locator('.live-station'),card=page.locator('.live-station-preview')
  const marker=(await station.boundingBox())!,pointer={x:marker.x+marker.width/2,y:marker.y+marker.height/2}
  const reads={...f.metrics}
  await page.mouse.move(pointer.x,pointer.y)
  await expect(card).toContainText('Hanoi test station')
  const start=(await card.boundingBox())!
  expect(start.x).toBeLessThanOrEqual(pointer.x);expect(start.x+start.width).toBeGreaterThan(pointer.x)
  expect(start.y).toBeLessThanOrEqual(pointer.y);expect(start.y+start.height).toBeGreaterThan(pointer.y)
  expect(start.y).toBeGreaterThanOrEqual(8);expect(start.y+start.height).toBeLessThanOrEqual(1000-7)
  await card.getByRole('button',{name:'Xem chi tiết →'}).hover()
  await page.waitForTimeout(300)
  expect(await card.boundingBox()).toEqual(start)
  expect(f.metrics.detail).toBe(reads.detail);expect(f.metrics.live).toBe(reads.live)
  expect(await card.evaluate(e=>e.scrollHeight<=e.clientHeight)).toBe(true)
  await card.getByRole('button',{name:'Xem chi tiết →'}).click()
  await expect(page.locator('.live-detail h2')).toHaveText('Hanoi test station')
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
  await card.getByRole('button',{name:'Xem chi tiết →'}).hover();await page.waitForTimeout(250)
  expect(await card.boundingBox()).toEqual(edge)
  await page.keyboard.press('Escape');await expect(card).toHaveCount(0)
 }
})


test('hover updates reuse cards without restyling unrelated provinces in either data mode',async({page})=>{
 test.setTimeout(60_000)
 const f=await fixture(page)
 for(const role of ['user','admin'])for(const mode of ['live','historical']) {
  // Previous route's detail action must not leave the real pointer over a
  // different province while the next map initializes beneath it.
  await page.mouse.move(8,8)
  await page.goto(`/${role}?mode=${mode}`)
  const map=page.locator(mode==='live'?'.live-map':'.historical-province-map')
  const first=mode==='live'?map.locator('.live-marker-wrapper').first():map.locator('path[aria-label="Thành phố Hà Nội"]').first()
  const next=map.locator('path[aria-label="Thành phố Đà Nẵng"]').first()
  await expect(first).toBeVisible()
  if(mode==='live') {
   await expect(page.getByText('Realtime đã kết nối',{exact:true})).toBeVisible()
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
  const details=mode==='live'?card.getByRole('button',{name:'Xem chi tiết →'}):card.getByRole('link',{name:'Xem chi tiết ↗'})
  await details.hover();await page.waitForTimeout(100)
  const bounds=await card.boundingBox()
  await page.mouse.move(bounds!.x+40,bounds!.y+40);await details.hover();await page.waitForTimeout(200)
  expect(await card.boundingBox()).toEqual(bounds)
  await page.keyboard.press('Escape');await expect(card).toHaveCount(0)
 }
})

test('Historical keyboard preview resolves data that arrives after boundary initialization',async({page})=>{
 await fixture(page)
 let release: () => void = () => {}
 const pending=new Promise<void>(resolve=>{release=resolve})
 await page.route('http://127.0.0.1:5178/api/dashboard**',async route=>{await pending;await route.fallback()})
 await page.goto('/user?mode=historical')
 const shape=page.locator('.historical-province-map path[aria-label="Thành phố Hà Nội"]').first()
 await expect(shape).toBeVisible()
 release()
 await expect(shape).toHaveAttribute('fill','#00e400')
 await shape.focus()
 const card=page.locator('.province-map-popover')
 await expect(card).toContainText('Hà Nội');await expect(card).toContainText('42')
 await page.keyboard.press('Escape');await expect(card).toHaveCount(0)
})
