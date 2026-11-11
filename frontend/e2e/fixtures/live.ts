import type { Page, WebSocketRoute } from '@playwright/test'
import type { LiveDetail, LiveLocation } from '../../src/features/live/types'

function location(source: 'waqi' | 'api_ninjas', key: string, lat: number, lon: number, province: string): LiveLocation {
  const now = new Date().toISOString()
  return { verification_status:'verified',id:`${source}:${key}`,source,source_key:key,display_name:source==='waqi'?'Hanoi test station':'Da Nang test proxy',latitude:lat,longitude:lon,province_code:province,province_name:province==='01'?'Hà Nội':'Đà Nẵng',declared_province_code:province,declared_province_name:null,spatial_candidates:[province],spatial_representation:source==='waqi'?'station':'city_proxy',spatial_validation_status:'valid',mapped:true,boundary_version:'test-boundary',overall_aqi:87,aqi_scheme:`${source}-provider-reported-v1`,applicability_profile:source==='waqi'?'station_reference':'proxy_estimate',dominant_pollutant:source==='waqi'?'pm25':null,observed_at_utc:source==='waqi'?now:null,scheduled_at_utc:now,collected_at_utc:now,latest_collected_at_utc:now,latest_snapshot_id:'1',snapshot_id:'1',attempt_number:1,collection_status:'succeeded',validation_status:'valid',freshness:{status:'fresh',basis:source==='waqi'?'observation':'collection',age_seconds:0,threshold_seconds:7200},version:'1' }
}
export async function liveFixture(page: Page) {
  await page.addInitScript(() => {
    const now = Math.floor(Date.now() / 1000)
    try { localStorage.setItem('sb-127-auth-token', JSON.stringify({
      access_token: 'e2e-access-token', token_type: 'bearer', expires_in: 3600, expires_at: now + 3600,
      refresh_token: 'e2e-refresh-token',
      user: { id: '11111111-1111-4111-8111-111111111111', aud: 'authenticated', role: 'authenticated', email: 'admin@example.test', app_metadata: { provider: 'email', providers: ['email'] }, user_metadata: { full_name: 'E2E Admin' }, created_at: new Date(now * 1000).toISOString() },
    })) } catch { /* The initial about:blank document has no storage origin. */ }
  })
  const station=location('waqi','1583',21.0285,105.8542,'01')
  const proxy=location('api_ninjas','da-nang',16.0544,108.2022,'48')
  const mismatch={...location('api_ninjas','wrong',16.0544,108.2022,'79'),display_name:'Mismatched proxy',mapped:false,province_code:null,spatial_validation_status:'mismatch',spatial_candidates:['48']}
  const records=[station,proxy,mismatch]
  for (const record of records) record.measurements = ['pm25','pm10','co','no2','so2','o3'].map((pollutant, i) => ({ pollutant, aqi: i === 0 ? record.overall_aqi : i === 5 ? null : i * 3, concentration_native: record.source === 'api_ninjas' ? 23.4 : null, native_unit: record.source === 'api_ninjas' ? 'µg/m³' : null, concentration_standard: null, standard_unit: null }))
  const metrics={live:0,gold:0,detail:0,connections:0,notModified:0}
  await page.route('http://127.0.0.1:54321/rest/v1/profiles**', route => route.fulfill({json:[{id:'11111111-1111-4111-8111-111111111111',full_name:'E2E Admin',role:'admin',is_active:true}]}))
  let socket: WebSocketRoute | undefined, join: string, topic: string
  await page.routeWebSocket('**/realtime/v1/websocket**', ws => {
    socket=ws;metrics.connections++
    ws.onMessage(message => {
      const frame=JSON.parse(String(message))
      const [joinRef,ref,currentTopic,event] = frame
      if(event==='phx_join') { join=joinRef;topic=currentTopic;ws.send(JSON.stringify([joinRef,ref,currentTopic,'phx_reply',{status:'ok',response:{postgres_changes:[{id:'changes',event:'*',schema:'public',table:'live_location_events'}]}}])) }
      if(event==='heartbeat'||event==='phx_leave') ws.send(JSON.stringify([joinRef,ref,currentTopic,'phx_reply',{status:'ok',response:{}}]))
    })
  })
  await page.route('http://127.0.0.1:5178/api/**', async route => {
    const path=new URL(route.request().url()).pathname
    if(path==='/api/live/locations') {
      metrics.live++
      const etag='"'+records.map(r=>`${r.id}:${r.version}:${r.overall_aqi}:${r.collected_at_utc}`).join('|')+'"'
      if(route.request().headers()['if-none-match']===etag) {metrics.notModified++;return route.fulfill({status:304,headers:{ETag:etag}})}
      return route.fulfill({headers:{ETag:etag},json:{locations:records,total:records.length,limit:1000,offset:0,generated_at_utc:new Date().toISOString()}})
    }
    if(path.startsWith('/api/live/locations/') && path.endsWith('/insights')) {
      return route.fulfill({json:{category:null,summary:null,health_guidance:null,dominant_pollutant:null,caveat:null,scale:'provider',observed_at_utc:null,collected_at_utc:null}})
    }
    if(path.startsWith('/api/live/locations/')) {
      metrics.detail++
      const record=records.find(l=>l.id===decodeURIComponent(path.split('/').pop()!))!
      const detail: LiveDetail={...record,measurements:[{pollutant:'pm25',aqi:record.overall_aqi,concentration_native:record.source==='waqi'?null:23.4,native_unit:record.source==='waqi'?null:'µg/m³',concentration_standard:record.source==='waqi'?null:23.4,standard_unit:record.source==='waqi'?null:'µg/m³'},{pollutant:'o3',aqi:null,concentration_native:null,native_unit:null,concentration_standard:null,standard_unit:null}],weather:{},attribution:[{name:record.source,url:null}],source_url:null,measurement_semantics:'Provider index',unit_contract_url:null,historical_available:false}
      return route.fulfill({json:detail})
    }
    if(path==='/api/admin/live/summary') return route.fulfill({json:{generated_at_utc:new Date().toISOString(),providers:['waqi','api_ninjas'].map(source=>({source,configured:source==='waqi'?1:2,available:source==='waqi'?1:2,fresh:source==='waqi'?1:2,stale:0,unavailable:0,partially_valid:0,invalid:0,geographic_issues:source==='waqi'?0:1,latest_successful_collection_utc:new Date().toISOString(),latest_run_status:'succeeded',expected_records:source==='waqi'?1:2,successful_records:source==='waqi'?1:2,failed_records:0})),diagnostics:[mismatch]}})
    if(path.startsWith('/api/public/emissions/')) return route.fulfill({json:{years:[],sectors:[]}})
    if(path.startsWith('/api/gold/')||path==='/api/dashboard'||path==='/api/admin/dashboard') metrics.gold++
    if(path==='/api/dashboard'||path==='/api/admin/dashboard') return route.fulfill({json:{provinceSnapshots:[{provinceCode:'01',provinceName:'Hà Nội',aqi:42,status:null,pm25:10,pm10:20},{provinceCode:'48',provinceName:'Đà Nẵng',aqi:68,status:null,pm25:12,pm10:25}],dashboardTrendRecords:[],emissionRecords:[],emissionSectors:[],priorityAreas:[],annualProvinceSummaries:[],metadata:{source:'cams',publishedTimelineId:'gold-pinned',compatibilityId:'cams-test',generation:'pinned',timezone:'Asia/Ho_Chi_Minh',availableYears:[],metrics:{},cadenceHours:1}}})
    return route.fulfill({status:503,json:{detail:'No published fixture for this optional Gold scope'}})
  })
  return {station,proxy,records,metrics,emit(version: string,source='waqi') { for (const record of records) record.measurements![0].aqi = record.overall_aqi; socket!.send(JSON.stringify([join,null,topic,'postgres_changes',{ids:['changes'],data:{schema:'public',table:'live_location_events',type:'UPDATE',commit_timestamp:new Date().toISOString(),record:{source,location_id:'11111111-1111-1111-1111-111111111111',version},old_record:{},columns:[{name:'source',type:'text'},{name:'location_id',type:'uuid'},{name:'version',type:'text'}]}}])) },disconnect() {socket!.close({code:1012,reason:'test reconnect'})}}
}
