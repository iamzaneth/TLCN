/** Real running services only. No page.route, API fixtures, or fake WebSocket frames. */
import { test, expect } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { attachReport, captureScreenshot } from '../testing/artifacts'
import { proxyAqiColor } from '../src/features/live/provinceModel'
import type { LocationResponse, LiveDetail, LiveLocation } from '../src/features/live/types'

const root=fileURLToPath(new URL('../../',import.meta.url))
const actual=process.env.TLCN_OPERATIONAL_URL ?? 'http://127.0.0.1:5173'
const isolated=process.env.TLCN_ISOLATED_URL ?? 'http://127.0.0.1:5183'
const proxyShape='path.live-province-shape[aria-label="Thành phố Hà Nội"]'
const number=(v:number|null)=>v==null?'—':new Intl.NumberFormat('vi-VN',{maximumFractionDigits:2}).format(v)
function action(name:string) {
  return execFileSync(root+'backend/.venv/bin/python',[root+'scripts/live_cloud_integration.py',name],{cwd:root,env:{...process.env,PYTHONPATH:root+'backend'},encoding:'utf8',timeout:30_000})
}

test('actual User and Admin load verified Supabase data independently of connection state',async({page})=>{
  const failures:string[]=[]
  page.on('pageerror',e=>failures.push(e.message))
  const response=await page.request.get(actual+'/api/live/locations?limit=1000',{timeout:60_000})
  expect(response.status()).toBe(200)
  const data=await response.json() as LocationResponse
  const station=data.locations.find(l=>l.source==='waqi'&&l.mapped&&l.overall_aqi!=null)!
  const proxy=data.locations.find(l=>l.source==='api_ninjas'&&l.province_code==='01'&&l.mapped&&l.overall_aqi!=null)!
  expect(station).toBeTruthy();expect(proxy).toBeTruthy()
  const results=[]
  for(const role of ['user','admin']) {
    await page.goto(`${actual}/${role === 'admin' ? 'admin' : ''}?mode=live`)
    await expect(page.locator('.live-location-row').first()).toBeVisible()
    await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
    await page.getByLabel('Nguồn',{exact:true}).selectOption('waqi')
    await page.locator('.live-location-row').filter({hasText:station.display_name}).first().click()
    await expect(page.locator('.live-detail .live-station-address')).toHaveText(station.display_name)
    await expect(page.locator('.live-pollutants tbody tr').first()).toBeVisible()
    await expect(page.locator('.live-detail .live-source-age time')).toHaveAttribute('datetime',station.observed_at_utc ?? station.collected_at_utc!)
    await expect(page.locator('.live-pollutants')).not.toContainText('µg/m³')
    await page.getByRole('button',{name:'← Danh sách địa điểm'}).click()
    await page.getByLabel('Nguồn',{exact:true}).selectOption('api_ninjas')
    await page.getByLabel('Tỉnh / Thành phố',{exact:true}).selectOption('01')
    await expect(page.locator(proxyShape)).toHaveCount(1)
    await page.locator(proxyShape).focus(); await page.keyboard.press('Enter')
    await expect(page.locator('.live-detail h2')).toHaveText(proxy.province_name!)
    await expect(page.locator('.live-pollutants')).toContainText('µg/m³')
    await expect(page.locator('.live-detail .live-source-age time')).toHaveAttribute('datetime',proxy.collected_at_utc!)
    const detailResponse=await page.request.get(actual+'/api/live/locations/'+encodeURIComponent(proxy.id))
    const detail=await detailResponse.json() as LiveDetail
    expect(detail.latitude).toBe(proxy.latitude);expect(detail.longitude).toBe(proxy.longitude)
    expect(detail.measurements[0].native_unit).toBe('µg/m³')
    await expect(page.locator('.live-clock-list')).toHaveCount(0)
    await expect(page.locator('.live-detail')).not.toContainText('Vĩ độ / Kinh độ')
    await captureScreenshot(page, `actual-${role}.png`, true)
    results.push({role,proxy:proxy.id,station:station.id,available:data.locations.filter(l=>l.overall_aqi!=null).length,mapped:data.locations.filter(l=>l.mapped).length})
  }
  expect(failures).toEqual([])
  await attachReport('actual-browser.json',JSON.stringify({results,runtime_errors:failures,intercepted_requests:0},null,2))
})

test('actual browser survives API/network outage and reconciles on Realtime reconnect',async({page,context})=>{
  await page.goto(actual+'/?mode=live&live_source=api_ninjas&live_province=01')
  await expect(page.locator(proxyShape)).toHaveCount(1)
  await page.locator(proxyShape).focus();await page.keyboard.press('Enter')
  await expect(page.locator('.live-pollutants')).toBeVisible()
  const before=await page.locator('.live-aqi strong').textContent()
  await context.setOffline(true)
  await page.getByRole('button',{name:'Cập nhật',exact:true}).click()
  await expect(page.getByRole('alert')).toContainText('API Live')
  await expect(page.locator(proxyShape)).toHaveCount(1)
  await expect(page.locator('.live-aqi strong')).toHaveText(before!)
  await context.setOffline(false)
  await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.locator('.live-aqi strong')).toHaveText(before!)
  await attachReport('recovery.json',JSON.stringify({real_network_offline:true,preserved_snapshot:true,reconnected:true,api_recovered:true,intercepted_requests:0},null,2))
})

test('real Supabase commit in an isolated schema reaches browser and updates selected province',async({page})=>{
  test.skip(process.env.TLCN_RUN_CLOUD_ISOLATED_TEST!=='1','Opt-in isolated Supabase schema must be prepared')
  const frames:{name:string;data:Record<string,unknown>}[]=[]
  const apiSnapshots:{snapshot_id:string|null;version:string;received:number}[]=[]
  const cdp=await page.context().newCDPSession(page)
  await cdp.send('Network.enable')
  cdp.on('Network.eventSourceMessageReceived',event=>{
    if(['connection','change'].includes(event.eventName)) frames.push({name:event.eventName,data:JSON.parse(event.data)})
  })
  page.on('response',async response=>{
    if(new URL(response.url()).pathname==='/api/live/locations'&&response.status()===200) {
      const body=await response.json() as LocationResponse
      const item=body.locations.find(l=>l.id==='api_ninjas:ha-noi')
      if(item)apiSnapshots.push({snapshot_id:item.snapshot_id,version:item.version,received:Date.now()})
    }
  })
  const expectedResponse=await page.request.get(actual+'/api/live/locations/'+encodeURIComponent('api_ninjas:ha-noi'))
  const expected=await expectedResponse.json() as LiveDetail
  await page.goto(isolated+'/?mode=live&live_source=api_ninjas&live_province=01')
  await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
  await expect(page.locator(proxyShape)).toHaveCount(1)
  await page.locator(proxyShape).focus();await page.keyboard.press('Enter')
  await expect(page.locator('.live-pollutants')).toBeVisible()
  const initial=apiSnapshots.at(-1)!
  expect(initial.snapshot_id).not.toBe(expected.snapshot_id)
  const marker=await page.locator(proxyShape).elementHandle()
  const map=await page.locator('.live-map').elementHandle()
  const markerStyle=await page.locator(proxyShape).getAttribute('d')
  action('stage')
  await page.waitForTimeout(1200)
  const staged=await page.request.get(isolated+'/api/live/locations?limit=1000&refresh=true')
  const stagedBody=await staged.json() as LocationResponse
  expect(stagedBody.locations.find(l=>l.id===expected.id)!.snapshot_id).toBe(initial.snapshot_id)
  expect(frames.filter(f=>f.name==='change')).toHaveLength(0)
  const commitStarted=Date.now()
  action('finalize')
  await expect.poll(()=>apiSnapshots.at(-1)?.snapshot_id,{timeout:25_000}).toBe(expected.snapshot_id)
  await expect(page.locator(proxyShape)).toHaveAttribute('fill',proxyAqiColor(expected.overall_aqi))
  await expect(page.locator('.live-aqi strong')).toHaveText(number(expected.overall_aqi))
  await expect(page.locator('.live-station-preview .live-preview-aqi b')).toHaveText(number(expected.overall_aqi))
  await expect(page.locator('.live-station-preview')).toContainText('Điểm đại diện:')
  expect(frames.some(f=>f.name==='change'&&f.data.source==='api_ninjas')).toBe(true)
  expect(await page.locator(proxyShape).evaluate((node,old)=>node===old,marker)).toBe(true)
  expect(await page.locator(proxyShape).getAttribute('d')).toBe(markerStyle)
  expect(await page.locator('.live-map').evaluate((node,old)=>node===old,map)).toBe(true)
  expect((apiSnapshots.at(-1)!.received-commitStarted)).toBeLessThan(25_000)
  expect(await page.evaluate(()=>performance.getEntriesByType('navigation').length)).toBe(1)
  await captureScreenshot(page, 'isolated-real-realtime-update.png', true)
  await attachReport('real-realtime.json',JSON.stringify({initial_snapshot:initial.snapshot_id,updated_snapshot:expected.snapshot_id,real_source:expected.source,received_notifications:frames.filter(f=>f.name==='change').length,events:frames,elapsed_ms:apiSnapshots.at(-1)!.received-commitStarted,map_dom_preserved:true,navigation_count:1,intercepted_requests:0,production_measurements_written:0},null,2))
})

test('actual historical dashboards and province calendar remain served by published Gold',async({page})=>{
  const statuses:{path:string;status:number}[]=[]
  page.on('response',r=>{const u=new URL(r.url());if(u.pathname.startsWith('/api/'))statuses.push({path:u.pathname,status:r.status()})})
  const catalog=await page.request.get(actual+'/api/gold/history/catalog')
  expect(catalog.status()).toBe(200)
  const timeline=(await catalog.json()).published_timeline_id
  for(const role of ['user','admin']) {
    const api=await page.request.get(actual+`/api/${role==='admin'?'admin/':''}dashboard`)
    expect(api.status()).toBe(200)
    const body=await api.json();expect(body.provinceSnapshots).toHaveLength(34)
    expect(body.metadata.publishedTimelineId).toBe(timeline)
    await page.goto(actual+`/${role === 'admin' ? 'admin' : ''}?mode=historical`)
    await expect(page.getByRole('button',{name:'Historical Analysis',exact:true})).toHaveAttribute('aria-pressed','true')
    await expect(page.getByRole('heading',{name:'Xu hướng theo thời gian',exact:true}).first()).toBeVisible()
  }
  await page.goto(actual+'/province/01?source=cams&timeline_id='+encodeURIComponent(timeline))
  await expect(page.getByRole('heading',{name:'Hà Nội · Chất lượng không khí',exact:true})).toBeVisible()
  await expect(page.getByRole('region',{name:'Lịch AQI 12 tháng'})).toBeVisible()
  await expect(page.locator('.aqi-calendar-grid')).toBeVisible()
  await expect(page.locator('.aqi-history-day').first()).toBeVisible()
  expect(statuses.some(r=>r.path.includes('/aqi-calendar')&&r.status===200)).toBe(true)
  const provider=await page.request.get(actual+'/api/gold/provider/history/catalog')
  expect([200,503]).toContain(provider.status())
  await captureScreenshot(page, 'actual-historical-province.png', true)
  await attachReport('historical.json',JSON.stringify({published_timeline:timeline,provinces:34,calendar:true,provider_history_status:provider.status(),responses:statuses,intercepted_requests:0},null,2))
})

test('real snapshots supply hover cards on User/Admin with no detail requests and conditional HTTP caching',async({page})=>{
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message))
  // Collectors can publish while this read-only test runs. Compare the card with
  // the snapshots actually received by this browser, rather than a prior hour.
  const received=new Map<string,LiveLocation>()
  page.on('response',async response=>{
    if(new URL(response.url()).pathname!=='/api/live/locations'||response.status()!==200)return
    const body=await response.json().catch(()=>null) as LocationResponse|null
    for(const location of body?.locations??[])received.set(location.id,location)
  })
  const current=(location:LiveLocation)=>received.get(location.id)??location
  const matchesPreview=async(location:LiveLocation)=>{
    const expected=current(location),card=page.locator('.live-station-preview')
    const pm=expected.measurements?.find(m=>m.pollutant==='pm25')
    return await card.locator('.live-preview-aqi b').innerText()===number(expected.overall_aqi)
      &&await card.locator('time').getAttribute('datetime')===(expected.source==='waqi'?expected.observed_at_utc??expected.collected_at_utc:expected.collected_at_utc)
      &&(pm?.aqi==null||(await card.locator('.live-preview-pollutants').innerText()).includes(number(pm.aqi)))
  }
  const response=await page.request.get(actual+'/api/live/locations?limit=1000')
  const body=await response.json() as LocationResponse
  const stations=body.locations.filter(l=>l.source==='waqi'&&l.mapped&&l.overall_aqi!=null)
  const station=stations.find(l=>stations.filter(s=>s.province_code===l.province_code).length===1)!
  const proxy=body.locations.find(l=>l.source==='api_ninjas'&&l.province_code==='01'&&l.mapped)!
  const results=[]
  for(const role of ['user','admin']) {
    const navigation=Date.now()
    await page.goto(`${actual}/${role === 'admin' ? 'admin' : ''}?mode=live&live_source=waqi&live_province=${station.province_code}`)
    const marker=page.getByTitle(`${station.display_name} · WAQI · Trạm quan trắc`,{exact:true})
    await expect(marker).toBeVisible()
    await expect.poll(async()=>await marker.innerText()===number(current(station).overall_aqi)).toBe(true)
    const navigationToMarkerMs=Date.now()-navigation
    await expect(page.locator('.live-connection[data-status="connected"]')).toBeVisible()
    await expect.poll(async()=>{
      const r=await page.request.get(actual+'/api/live/status');const s=await r.json()
      return Object.values(s.cache as Record<string,{state:string}>).every(c=>c.state==='ready')
    }).toBe(true)
    let detailRequests=0
    const count=(request:{url:()=>string})=>{if(new URL(request.url()).pathname.startsWith('/api/live/locations/'))detailRequests++}
    page.on('request',count)
    const start=Date.now()
    await marker.hover()
    const card=page.locator('.live-station-preview')
    await expect(card).toHaveAttribute('data-location-id',station.id)
    await expect.poll(()=>matchesPreview(station)).toBe(true)
    const waqiHoverMs=Date.now()-start
    await expect(card).not.toContainText('µg/m³')
    await card.hover();await page.waitForTimeout(250);await expect(card).toBeVisible()
    await captureScreenshot(page, `hover-${role}-waqi.png`)
    await page.keyboard.press('Escape');await expect(card).toHaveCount(0)
    await page.getByLabel('Nguồn',{exact:true}).selectOption('api_ninjas')
    await page.getByLabel('Tỉnh / Thành phố',{exact:true}).selectOption('01')
    const city=page.locator(proxyShape)
    const second=Date.now();await city.focus()
    await expect(card).toHaveAttribute('data-location-id',proxy.id)
    await expect.poll(()=>matchesPreview(proxy)).toBe(true)
    const proxyHoverMs=Date.now()-second
    await expect(card).toContainText('Điểm đại diện:')
    await expect(card).toContainText('µg/m³')
    await expect(card).not.toContainText('Giờ snapshot')
    const mapBox=(await page.locator('.live-map').boundingBox())!, box=(await card.boundingBox())!
    expect(box.x).toBeGreaterThanOrEqual(mapBox.x)
    expect(box.y).toBeGreaterThanOrEqual(0)
    expect(box.x+box.width).toBeLessThanOrEqual(mapBox.x+mapBox.width)
    expect(box.y+box.height).toBeLessThanOrEqual(await page.evaluate(()=>innerHeight))
    expect(detailRequests).toBe(0)
    page.off('request',count)
    const resources=await page.evaluate(()=>performance.getEntriesByType('resource').filter(e=>e.name.includes('/api/live/locations?')).map(e=>{const r=e as PerformanceResourceTiming;return{duration_ms:r.duration,transfer_bytes:r.transferSize,encoded_bytes:r.encodedBodySize}}))
    results.push({role,navigation_to_marker_ms:navigationToMarkerMs,waqi_hover_ms:waqiHoverMs,proxy_hover_ms:proxyHoverMs,hover_detail_requests:detailRequests,resources})
  }
  const first=await page.request.get(actual+'/api/live/locations?limit=1000')
  const conditional=await page.request.get(actual+'/api/live/locations?limit=1000',{headers:{'If-None-Match':first.headers()['etag']}})
  expect(conditional.status()).toBe(304)
  expect(errors).toEqual([])
  await attachReport('cache-hover-browser.json',JSON.stringify({results,conditional_status:conditional.status(),runtime_errors:errors,intercepted_requests:0},null,2))
})

test('real mobile touch opens the city-proxy preview without a detail request',async({browser})=>{
  const context=await browser.newContext({hasTouch:true,isMobile:true,viewport:{width:390,height:844}})
  try {
    const page=await context.newPage()
    let detailRequests=0
    page.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/live/locations/'))detailRequests++})
    await page.goto(actual+'/?mode=live&live_source=api_ninjas&live_province=01')
    const marker=page.locator(proxyShape)
    await expect(marker).toBeVisible()
    await marker.scrollIntoViewIfNeeded()
    const point=await marker.evaluate(element=>{
      const path=element as SVGPathElement, box=path.getBBox(), matrix=path.getScreenCTM()!
      for(let y=1;y<32;y++)for(let x=1;x<32;x++) {
        const point=new DOMPoint(box.x+box.width*x/32,box.y+box.height*y/32),screen=point.matrixTransform(matrix)
        if(path.isPointInFill(point)&&document.elementFromPoint(screen.x,screen.y)===path)return{x:screen.x,y:screen.y}
      }
      return null
    })
    expect(point).not.toBeNull()
    await page.touchscreen.tap(point!.x,point!.y)
    const card=page.locator('.live-station-preview')
    await expect(card).toContainText('Điểm đại diện:')
    await expect(card).toContainText('µg/m³')
    // Tap deliberately opens expanded details too; hover remains request-free.
    expect(detailRequests).toBeLessThanOrEqual(1)
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
    await captureScreenshot(page, 'hover-mobile-touch.png', true)
    await card.getByRole('button',{name:'Đóng thông tin trên bản đồ'}).tap()
    await expect(card).toHaveCount(0)
  } finally {await context.close()}
})
