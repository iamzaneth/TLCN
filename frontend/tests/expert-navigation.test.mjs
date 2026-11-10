import assert from 'node:assert/strict'
import test from 'node:test'
import { sourceModule } from './source-module.mjs'
const {historySelection,historySearch,analysisFromHistory,expertNavigation}=await import(sourceModule(new URL('../src/features/expert/navigation.ts',import.meta.url)))
const filters={source:'cams',resolution:'daily',provinceCode:'01',pollutant:'pm25',startDate:'2025-01-12',endDate:'2025-02-15',year:'all',month:'all',sector:'all'}
const metadata={source:'cams',publishedTimelineId:'t1',compatibilityId:'cams-v1',metrics:{pm25:{unit:'µg/m³'}}}

test('Expert history restores valid scope and never trusts role or access tokens',()=>{
 const selection=historySelection('?resolution=daily&provinceCode=01&metric=pm25&start=2025-01-12&end=2025-02-15&timeline_id=t1&role=admin&access_token=secret')
 assert.equal(selection.resolution,'daily');assert.equal(selection.provinceCode,'01');assert.equal(selection.startDate,'2025-01-12');assert.equal(selection.timelineId,'t1')
 const params=new URLSearchParams(historySearch({...filters,...selection},metadata,'?access_token=secret&live_source=waqi'))
 assert.equal(params.get('live_source'),'waqi');assert.equal(params.has('access_token'),false)
 assert.equal(historySelection('?resolution=bogus&metric=evil&provinceCode=../admin&start=bad').resolution,undefined)
})
test('monthly analysis preserves source/timeline/metric and makes full month bounds explicit',()=>{
 const url=new URL(analysisFromHistory(filters,metadata),'https://example.test')
 const config=JSON.parse(url.searchParams.get('config'))
 assert.deepEqual(config.locations,['01']);assert.deepEqual(config.metrics,['pm25']);assert.equal(config.start,'2025-01-01');assert.equal(config.end,'2025-02-28');assert.equal(config.timeline_id,'t1')
 assert.equal(url.searchParams.get('from_history'),'1');assert.equal(url.searchParams.get('origin_start'),'2025-01-12')
 const aqiConfig=JSON.parse(new URL(analysisFromHistory({...filters,pollutant:'aqi'},metadata),'https://example.test').searchParams.get('config'))
 assert.deepEqual(aqiConfig.metrics,['aqi'])
 assert.equal(analysisFromHistory(filters,{...metadata,source:'waqi'}),null)
 assert.equal(analysisFromHistory({...filters,seriesId:'other-series'},metadata),null)
})
test('hourly month selection respects the Vietnam-local month boundary',()=>{
 const url=new URL(analysisFromHistory({...filters,resolution:'hourly',startDate:'2024-12-31T18:00',endDate:'2025-01-31T18:00'},metadata),'https://example.test')
 const config=JSON.parse(url.searchParams.get('config'))
 assert.equal(config.start,'2025-01-01');assert.equal(config.end,'2025-02-28')
})
test('Live provider filters are not mistaken for a CAMS source',()=>{
 const url=new URL(expertNavigation('history','?live_province=01&live_source=waqi&live_freshness=fresh&access_token=secret'),'https://example.test')
 assert.equal(url.pathname,'/expert/history');assert.equal(url.searchParams.get('source'),'cams');assert.equal(url.searchParams.get('provinceCode'),'01');assert.equal(url.searchParams.get('live_source'),'waqi');assert.equal(url.searchParams.has('access_token'),false)
 const live=new URL(expertNavigation('live','?provinceCode=48&source=cams'),'https://example.test')
 assert.equal(live.searchParams.get('live_province'),'48');assert.equal(live.searchParams.has('source'),false)
})
test('analysis can return to monthly history without changing its publication or period',()=>{
 const config={source:'cams',locations:['01'],metrics:['pm25'],start:'2024-01-01',end:'2025-12-31',timeline_id:'t1'}
 const url=new URL(expertNavigation('history','?'+new URLSearchParams({config:JSON.stringify(config)})),'https://example.test')
 assert.equal(url.searchParams.get('resolution'),'monthly');assert.equal(url.searchParams.get('start'),config.start);assert.equal(url.searchParams.get('timeline_id'),'t1');assert.equal(url.searchParams.get('provinceCode'),'01')
})

test('multi-province analysis does not inherit an unrelated old Live province',()=>{
 const config={source:'cams',locations:['01','48'],metrics:['pm25'],start:'2024-01-01',end:'2025-12-31',timeline_id:'t1'}
 const url=new URL(expertNavigation('history','?'+new URLSearchParams({config:JSON.stringify(config),live_province:'80'})),'https://example.test')
 assert.equal(url.searchParams.get('provinceCode'),'all')
})
