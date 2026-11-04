import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { sourceModule } from './source-module.mjs'
const { formatRelativeObservationTime: relative, sourceInstant, observationClock, currentFreshness } = await import(sourceModule(new URL('../src/features/live/relativeTime.ts',import.meta.url)))
const { localTime } = await import(sourceModule(new URL('../src/features/live/model.ts',import.meta.url)))
const { provinceProxies, proxyAqiColor, PROXY_NO_DATA, liveCoverage } = await import(sourceModule(new URL('../src/features/live/provinceModel.ts',import.meta.url)))
const {liveAqiColor}=await import(sourceModule(new URL('../src/features/live/aqiColors.ts',import.meta.url)))
const now=Date.parse('2026-11-04T03:00:00Z'), at=minutes=>new Date(now-minutes*60000).toISOString()
for (const [minutes,label] of [[0,'Dưới 1 phút trước'],[.9,'Dưới 1 phút trước'],[1,'1 phút trước'],[4,'4 phút trước'],[5,'5 phút trước'],[7,'5 phút trước'],[10,'10 phút trước'],[17,'15 phút trước'],[30,'30 phút trước'],[45,'45 phút trước'],[60,'1 giờ trước'],[67,'1 giờ 5 phút trước'],[121,'2 giờ trước'],[1440,'1 ngày trước'],[2940,'2 ngày 1 giờ trước'],[14400,'10 ngày trước']]) test(`relative bucket ${minutes} minutes`,()=>assert.equal(relative(at(minutes),now),label))
test('explicit instant parsing, timezone equivalence, missing/future clock policy',()=>{
 assert.equal(sourceInstant('2026-11-04T10:00:00+07:00'),now)
 assert.equal(sourceInstant('2026-11-04T03:00:00'),null)
 for(const invalid of [null,'bad','2026-11-04T03:00:00']) assert.equal(relative(invalid,now),'Không có thời gian cập nhật')
 assert.match(relative(at(-6),now),/Sai lệch đồng hồ/)
 assert.match(relative(at(-1),now),/phía trước/)
 assert.equal(relative('2026-11-04T09:45:00+07:00',now),'15 phút trước')
})
const base={id:'api_ninjas:city',source_key:'city',source:'api_ninjas',spatial_representation:'city_proxy',province_code:'01',latitude:21,longitude:105,mapped:true,spatial_validation_status:'valid',validation_status:'valid',verification_status:'verified',overall_aqi:75,collected_at_utc:at(10),observed_at_utc:null,freshness:{threshold_seconds:7200}}
const codes=new Set(['01','48'])
test('API Ninjas and WAQI share every numeric color boundary without altering values',()=>{
 for(const [value,color] of [[0,'#009966'],[50,'#009966'],[50.1,'#ffde33'],[100,'#ffde33'],[100.1,'#ff9933'],[150,'#ff9933'],[151,'#cc0033'],[200,'#cc0033'],[201,'#660099'],[300,'#660099'],[301,'#7e0023'],[500,'#7e0023'],[700,'#7e0023']]) {
  assert.equal(proxyAqiColor(value),color)
  assert.equal(proxyAqiColor(value),liveAqiColor(value).background)
 }
 for(const missing of [null,undefined,-1,NaN,Infinity])assert.equal(proxyAqiColor(missing),PROXY_NO_DATA)
})
test('provider clocks never use snapshot/cache refresh metadata',()=>{
 const waqi={...base,source:'waqi',observed_at_utc:at(121),collected_at_utc:at(5)}
 assert.equal(observationClock(waqi).timestamp,at(121))
 assert.equal(observationClock({...base,observed_at_utc:at(121)}).timestamp,at(10))
 assert.equal(observationClock({...waqi,observed_at_utc:null}).timestamp,at(5))
 assert.equal(currentFreshness(waqi,now),'stale')
 assert.equal(relative(observationClock({...waqi,version:'new-cache',generated_at_utc:at(0)}).timestamp,now),'2 giờ trước')
})
test('proxy join excludes WAQI, invalid/mismatched/unverified rows and unknown parents',()=>{
 const bad=[{source:'waqi'},{mapped:false},{validation_status:'invalid'},{verification_status:'invalid'},{verification_status:undefined},{province_code:'999'},{spatial_validation_status:'mismatch'},{overall_aqi:null},{overall_aqi:NaN}].map((change,i)=>({...base,id:`bad:${i}`,...change}))
 assert.equal(provinceProxies([base,...bad],codes).get('01').id,base.id)
 assert.equal(provinceProxies(bad,codes).size,0)
 assert.equal(proxyAqiColor(null),PROXY_NO_DATA)
 assert.notEqual(proxyAqiColor(75),proxyAqiColor(121))
 assert.equal(proxyAqiColor(500),proxyAqiColor(600))
})
test('duplicate proxies select newest eligible collection then stable key; no average',()=>{
 const newer={...base,id:'new',source_key:'z',collected_at_utc:at(5),overall_aqi:120}
 const tied={...newer,id:'tie',source_key:'a',overall_aqi:80}
 for(const records of [[base,newer,tied],[tied,newer,base]]) assert.equal(provinceProxies(records,codes).get('01').overall_aqi,80)
 assert.equal(provinceProxies([{...base,collected_at_utc:at(180)}],codes).size,1)
})
test('independent source revisions update only their layer',()=>{
 const station={...base,source:'waqi',id:'waqi:1',overall_aqi:121}
 assert.equal(provinceProxies([base,station],codes).get('01').overall_aqi,75)
 assert.equal(provinceProxies([base,{...station,overall_aqi:300}],codes).get('01').overall_aqi,75)
 assert.equal(provinceProxies([{...base,version:'2',overall_aqi:90},station],codes).get('01').overall_aqi,90)
 assert.equal(station.overall_aqi,121)
})
test('canonical parent joins preserve 34 units and two archipelago geometries',()=>{
 const data=JSON.parse(readFileSync(new URL('../public/data/vietnam-provinces.geojson',import.meta.url)))
 const parents=data.features.filter(f=>f.properties.regionKind!=='archipelago')
 assert.equal(parents.length,34)
 const archipelagos=data.features.filter(f=>f.properties.regionKind==='archipelago')
 assert.equal(archipelagos.length,2)
 for(const feature of archipelagos) {
  const code=feature.properties.parentProvinceCode
  assert.ok(parents.some(f=>f.properties.code===code))
  const mapping=provinceProxies([{...base,province_code:code}],new Set(parents.map(f=>f.properties.code)))
  assert.equal(mapping.get(code).overall_aqi,75)
 }
 assert.equal(liveCoverage([base],codes).missing,1)
})

test('exact Vietnam time display is offset-aware and independent of daylight saving',()=>{
 assert.match(localTime('2026-11-04T03:00:00Z'),/10:00/)
 assert.match(localTime('2026-06-04T03:00:00Z'),/10:00/)
 assert.equal(localTime('2026-11-04T10:00:00+07:00'),localTime('2026-11-04T03:00:00Z'))
 assert.equal(localTime('2026-11-04T03:00:00'),'Không có')
})

test('missing eligible AQI is distinct from a verified geographic mismatch',async()=>{
 const {hasGeographicIssue,spatialStatusLabel}=await import(sourceModule(new URL('../src/features/live/model.ts',import.meta.url)))
 const missing={...base,source:'waqi',mapped:false,verification_status:'not_applicable',overall_aqi:null,latitude:null,longitude:null,spatial_validation_status:'invalid_coordinates'}
 assert.equal(hasGeographicIssue(missing),false)
 assert.equal(spatialStatusLabel(missing),'Chưa có bản ghi AQI đủ điều kiện')
 const mismatch={...base,mapped:false,spatial_validation_status:'out_of_coverage'}
 assert.equal(hasGeographicIssue(mismatch),true)
 assert.equal(spatialStatusLabel(mismatch),'Ngoài ranh giới tỉnh trên bản đồ')
 assert.equal(hasGeographicIssue({...mismatch,verification_status:'unavailable'}),false)
})


test('Vietnamese proxy labels keep province and representative city distinct without mutating source data',async()=>{
 const {locationLabel,proxyCityLabel}=await import(sourceModule(new URL('../src/features/live/locationLabels.ts',import.meta.url)))
 const point={...base,province_code:'91',province_name:'An Giang',display_name:'Rach Gia'}
 const original=structuredClone(point)
 assert.equal(locationLabel(point),'An Giang')
 assert.equal(proxyCityLabel(point),'Rạch Giá')
 assert.deepEqual(point,original)
 assert.equal(locationLabel({...base,province_name:'Hà Nội',display_name:'Hanoi'}),'Hà Nội')
 assert.equal(proxyCityLabel({...base,province_name:'Đắk Lắk',display_name:'Buon Ma Thuot'}),'Buôn Ma Thuột')
 assert.equal(locationLabel({...point,source:'waqi'}),'Rach Gia')
 assert.equal(locationLabel({...point,mapped:false,declared_province_name:null,display_name:'Unknown source city'}),'Unknown source city')
})

test('proxy search accepts both Vietnamese and provider spelling for province and city',async()=>{
 const {filteredLocations}=await import(sourceModule(new URL('../src/features/live/model.ts',import.meta.url)))
 const point={...base,province_code:'91',province_name:'An Giang',source_key:'an-giang',display_name:'Rach Gia'}
 for(const query of ['Rạch Giá','rach gia','Rach Gia','An Giang','an-giang']) assert.deepEqual(filteredLocations([point],'','','',query),[point])
 assert.deepEqual(filteredLocations([point],'','','','Đà Nẵng'),[])
})

test('explorer groups by administrative code with canonical names and independent source lists', async () => {
 const {groupLocationsByProvince: group}=await import(sourceModule(new URL('../src/features/live/locationGroups.ts',import.meta.url)))
 const provinces=[{code:'01',name:'Hà Nội'},{code:'48',name:'Đà Nẵng'}]
 const proxy={...base,display_name:'Hanoi',province_name:'Ha Noi'}
 const station={...proxy,id:'waqi:1',source:'waqi',display_name:'Station',province_name:'Hà Nội'}
 const other={...proxy,id:'api_ninjas:da-nang',province_code:'48',province_name:'Da Nang'}
 const records=[station,proxy,other], original=structuredClone(records)
 const groups=group(records,provinces)
 assert.deepEqual(groups.map(g=>[g.code,g.name]),[['48','Đà Nẵng'],['01','Hà Nội']])
 assert.deepEqual(groups[1].proxies,[proxy])
 assert.deepEqual(groups[1].stations,[station])
 assert.deepEqual(records,original)
 // A filtered list has no empty province or source sections; no new data fetched.
 assert.deepEqual(group([station],provinces).map(g=>[g.code,g.proxies.length,g.stations.length]),[['01',0,1]])
 assert.deepEqual(group([],provinces),[])
})

test('explorer retains mismatched and missing rows without asserting geographic validity', async () => {
 const {groupLocationsByProvince: group}=await import(sourceModule(new URL('../src/features/live/locationGroups.ts',import.meta.url)))
 const provinces=[{code:'01',name:'Hà Nội'},{code:'79',name:'TP. Hồ Chí Minh'}]
 const mismatch={...base,province_code:'48',province_name:'Đà Nẵng',mapped:false,spatial_validation_status:'mismatch',declared_province_code:'79',declared_province_name:'Ho Chi Minh'}
 const missing={...base,id:'waqi:missing',source:'waqi',mapped:false,province_code:null,declared_province_code:null,spatial_validation_status:'not_evaluated'}
 const groups=group([missing,mismatch,base],provinces)
 assert.deepEqual(groups.map(g=>g.code),['01','79',null])
 assert.equal(groups[1].name,'TP. Hồ Chí Minh')
 assert.equal(groups[1].proxies[0],mismatch)
 assert.equal(groups[1].proxies[0].mapped,false)
 assert.equal(groups[2].name,'Chưa xác định tỉnh/thành')
 assert.equal(groups[2].stations[0],missing)
 assert.equal(group([mismatch],[])[0].name,'Ho Chi Minh')
})
