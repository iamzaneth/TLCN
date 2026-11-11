import test from 'node:test'
import assert from 'node:assert/strict'
import { sourceModule } from './source-module.mjs'
const { LiveStore } = await import(sourceModule(new URL('../src/features/live/store.ts', import.meta.url)))
const { dashboardMode, modeURL, markerPosition, filteredLocations, acceptEvent, displayValue } = await import(sourceModule(new URL('../src/features/live/model.ts', import.meta.url)))
const { clusterLocations } = await import(sourceModule(new URL('../src/features/live/clusters.ts', import.meta.url)))
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
const base = { id:'waqi:1',source:'waqi',latitude:21.0285,longitude:105.8542,mapped:true,display_name:'Hanoi',province_code:'01',freshness:{status:'fresh'} }
const proxy = { ...base,id:'api_ninjas:ha-noi',source:'api_ninjas',spatial_representation:'city_proxy' }
const event = version => ({ source:'waqi', location_id:'11111111-1111-1111-1111-111111111111', version })
const result = (locations=[base]) => ({locations,generated_at_utc:new Date().toISOString(),total:locations.length,limit:1000,offset:0})

test('mode URLs preserve Gold selections and historic deep links', () => {
  assert.equal(dashboardMode(''), 'live')
  assert.equal(dashboardMode('?source=cams&timeline_id=pin'), 'historical')
  assert.equal(dashboardMode('?mode=live&source=cams'), 'live')
  for (const role of ['user','admin']) {
    const url = modeURL(`https://test/${role}?source=cams&timeline_id=pin&live_province=01`, 'historical')
    assert.ok(url.includes('source=cams') && url.includes('timeline_id=pin') && url.includes('live_province=01'))
    assert.equal(dashboardMode(new URL(url, 'https://test').search), 'historical')
  }
})
test('provider positions, city proxies, missing AQI and province filtering', () => {
  assert.deepEqual(markerPosition(base), [21.0285,105.8542])
  assert.equal(markerPosition({...base,mapped:false}),null)
  assert.equal(markerPosition({...base,latitude:999}),null)
  assert.equal(displayValue(null),'—'); assert.equal(displayValue(0),'0')
  assert.deepEqual(filteredLocations([base,proxy,{...proxy,id:'bad',mapped:false}], 'api_ninjas','01','fresh').map(l=>l.id), [proxy.id])
  assert.equal(proxy.spatial_representation,'city_proxy')
})
test('clusters preserve overlapping identities and actual coordinates', () => {
  const groups=clusterLocations([base,proxy], ([lat,lon])=>({x:lon,y:lat}))
  assert.equal(groups.length,1); assert.equal(groups[0].length,2)
  assert.deepEqual(groups[0][0].position,[21.0285,105.8542])
  assert.equal(new Set(groups[0].map(p=>p.location.id)).size,2)
})
test('duplicate and out-of-order revisions are ignored without numeric precision loss', () => {
  const versions=new Map()
  assert.equal(acceptEvent(event('9007199254740994'),versions),true)
  assert.equal(acceptEvent(event('9007199254740993'),versions),false)
  assert.equal(acceptEvent(event('9007199254740994'),versions),false)
  assert.equal(acceptEvent(event('9007199254740995'),versions),true)
  assert.equal(acceptEvent({...event('1'),source:'raw'},versions),false)
})
test('one shared subscription; setup race and reconnect each reconcile authoritative state', async () => {
  let resolve,received,status,calls=0,connections=0,cleanups=0
  const store=new LiveStore({
    load:()=>{ calls++; if(calls===1)return new Promise(r=>{resolve=r}); return Promise.resolve(result([{...base,overall_aqi:91}])) },
    connect:(event,state)=>{connections++;received=event;status=state;return()=>cleanups++},
    visible:()=>true,visibility:()=>()=>{},
  },60000)
  const a=store.subscribe(()=>{}), b=store.subscribe(()=>{})
  assert.equal(connections,1); assert.equal(calls,1)
  status('connected'); resolve(result())
  await pause(10)
  assert.equal(calls,2); assert.equal(store.getSnapshot().locations[0].overall_aqi,91)
  received(event('1')); received(event('1')); received(event('0'))
  await pause(530)
  assert.equal(calls,3)
  status('reconnecting');assert.equal(store.getSnapshot().connection,'reconnecting')
  status('connected');await pause(10);assert.equal(calls,4)
  a();await pause(60);assert.equal(cleanups,0)
  b();await pause(60);assert.equal(cleanups,1)
})
test('visibility suspends subscription, missed events reconcile on resume, and cleanup aborts', async () => {
  let visible=true,visibility,cleanups=0,calls=0,signal
  const store=new LiveStore({load:(s)=>{signal=s;calls++;return Promise.resolve(result())},connect:()=>()=>cleanups++,visible:()=>visible,visibility:fn=>{visibility=fn;return()=>{} }},60000)
  const release=store.subscribe(()=>{});await pause(10)
  visible=false;visibility();store.refresh();assert.equal(calls,1);assert.equal(cleanups,1)
  visible=true;visibility();await pause(10);assert.equal(calls,2)
  assert.equal(signal.aborted,false);release();await pause(60);assert.equal(cleanups,2)
})
test('polling works without Realtime; outages retain prior data with explicit error', async () => {
  let calls=0
  const store=new LiveStore({load:()=>++calls===1?Promise.resolve(result()):Promise.reject(Error('offline')),connect:(_,status)=>{status('polling');return()=>{}},visible:()=>true,visibility:()=>()=>{}},25)
  const release=store.subscribe(()=>{});await pause(65)
  assert.equal(store.getSnapshot().connection,'polling');assert.ok(calls>=2)
  assert.equal(store.getSnapshot().locations[0].id,base.id);assert.ok(store.getSnapshot().error)
  release();await pause(60)
})

test('WAQI freshness ages by observation and proxies age by collection during an outage', async () => {
  const { ageLocations }=await import(sourceModule(new URL('../src/features/live/model.ts',import.meta.url)))
  const now=Date.parse('2026-11-04T00:00:00Z')
  const station={...base,validation_status:'valid',observed_at_utc:'2026-11-03T00:00:00Z',collected_at_utc:'2026-11-03T23:59:00Z',freshness:{status:'fresh',threshold_seconds:7200}}
  const city={...station,...proxy,observed_at_utc:null}
  const rows=ageLocations([station,city],now)
  assert.equal(rows[0].freshness.status,'stale');assert.equal(rows[0].freshness.basis,'observation')
  assert.equal(rows[1].freshness.status,'fresh');assert.equal(rows[1].freshness.basis,'collection')
})

test('leaving Live aborts pending work and rejects a late response after cleanup', async () => {
  let signal,resolve
  const store=new LiveStore({load:s=>{signal=s;return new Promise(r=>{resolve=r})},connect:()=>()=>{},visible:()=>true,visibility:()=>()=>{}},60000)
  const release=store.subscribe(()=>{});release();await pause(65)
  assert.equal(signal.aborted,true)
  resolve(result());await pause(10)
  assert.deepEqual(store.getSnapshot().locations,[])
})

test('initial API errors and Realtime errors remain separate; successful recovery clears API error',async()=>{
  const {LiveRequestError}=await import(sourceModule(new URL('../src/features/live/errors.ts',import.meta.url)))
  let fail=true,status
  const store=new LiveStore({load:()=>fail?Promise.reject(new LiveRequestError('database_not_configured',503)):Promise.resolve(result()),connect:(_,fn)=>{status=fn;fn('reconnecting');return()=>{}},visible:()=>true,visibility:()=>()=>{}},60000)
  const release=store.subscribe(()=>{});await pause(10)
  assert.ok(store.getSnapshot().error.includes('Nguồn dữ liệu chưa sẵn sàng.'))
  assert.ok(store.getSnapshot().error.includes('Chưa tải được dữ liệu.'))
  fail=false;store.refresh();await pause(10)
  assert.equal(store.getSnapshot().error,null);assert.equal(store.getSnapshot().connection,'reconnecting')
  assert.equal(store.getSnapshot().locations[0].id,base.id)
  status('connected');await pause(10);assert.equal(store.getSnapshot().connection,'connected')
  release();await pause(60)
})
test('national clustering does not collapse chains of separate cities into a giant cluster',()=>{
  const points=[0,30,60,90].map((x,i)=>({...base,id:`waqi:${i}`,longitude:100+x/10,latitude:10}))
  const groups=clusterLocations(points,([,lon])=>({x:(lon-100)*10,y:0}),38)
  assert.equal(groups.length,2)
  assert.equal(groups.reduce((sum,g)=>sum+g.length,0),4)
})

test('browser online recovery reconciles even when the old stream did not report a close',async()=>{
  let network,loads=0,connections=0
  const store=new LiveStore({load:()=>{loads++;return Promise.resolve(result())},connect:(_,status)=>{connections++;status('connected');return()=>{}},visible:()=>true,visibility:()=>()=>{},network:fn=>{network=fn;return()=>{}}},60000)
  const release=store.subscribe(()=>{});await pause(10)
  network(false);assert.equal(store.getSnapshot().connection,'reconnecting')
  const before=loads;network(true);await pause(10)
  assert.ok(loads>before);assert.equal(connections,2);assert.equal(store.getSnapshot().locations[0].id,base.id)
  release();await pause(60)
})

test('pending backend generation reconciles after SWR and updates the shared snapshot',async()=>{
  let calls=0
  const store=new LiveStore({load:()=>Promise.resolve({...result([{...base,overall_aqi:++calls===1?87:92}]),cache:{waqi:{state:calls===1?'refreshing':'ready'}}}),connect:()=>()=>{},visible:()=>true,visibility:()=>()=>{}},60000)
  const release=store.subscribe(()=>{})
  await pause(10);assert.equal(store.getSnapshot().locations[0].overall_aqi,87)
  await pause(1050);assert.equal(store.getSnapshot().locations[0].overall_aqi,92)
  assert.equal(calls,2)
  release();await pause(60)
})

test('cache publication refreshes data without claiming a disconnected Realtime transport is connected',async()=>{
  let ready,loads=0
  const store=new LiveStore({load:()=>{loads++;return Promise.resolve(result())},connect:(_,status,reconcile)=>{ready=reconcile;status('reconnecting');return()=>{}},visible:()=>true,visibility:()=>()=>{}},60000)
  const release=store.subscribe(()=>{});await pause(10)
  ready();await pause(10)
  assert.equal(loads,2)
  assert.equal(store.getSnapshot().connection,'reconnecting')
  release();await pause(60)
})

test('Live marker palette follows WAQI numeric bands without treating missing AQI as zero',async()=>{
  const {liveAqiColor}=await import(sourceModule(new URL('../src/features/live/aqiColors.ts',import.meta.url)))
  for (const [aqi,color] of [[0,'#009966'],[50,'#009966'],[51,'#ffde33'],[100,'#ffde33'],[101,'#ff9933'],[150,'#ff9933'],[151,'#cc0033'],[200,'#cc0033'],[201,'#660099'],[300,'#660099'],[301,'#7e0023']]) assert.equal(liveAqiColor(aqi).background,color)
  for (const value of [null,undefined,NaN,Infinity,-1]) assert.equal(liveAqiColor(value),null)
})
