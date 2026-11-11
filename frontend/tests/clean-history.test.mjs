import test from 'node:test'
import assert from 'node:assert/strict'
import { sourceModule } from './source-module.mjs'
const {sourceOptions,valueLabel,coverageLabel,compatibleRows,dailyCalendar,coverageDescription}=await import(sourceModule(new URL('../src/features/historical/model.ts',import.meta.url)))
test('clean history keeps province sources separate and labels analytical period means',()=>{
 assert.deepEqual(sourceOptions('province').map(r=>r.value),['cams','api_ninjas'])
 assert.deepEqual(sourceOptions('station').map(r=>r.value),['waqi'])
 assert.match(valueLabel({unit:'AQI',value_kind:'analytical_mean_daily_aqi'}),/phân tích/)
 assert.ok(valueLabel({unit:'ug/m3',value_kind:'mean_instantaneous_samples_not_regulatory_window'}).includes('ug/m3'))
 assert.equal(coverageLabel(null),'Không có coverage')
 assert.equal(coverageLabel(0),'0.0%')
 assert.deepEqual(compatibleRows([{series_id:'a',value:0},{series_id:'b',value:100}],'a'),[{series_id:'a',value:0}])
})

test('daily heatmap retains unpublished dates, leap day and valid zero',()=>{
 const row={series_id:'s',period_start:'2024-02-01',value:0,coverage_ratio:1,quality_status:'complete'}
 const cells=dailyCalendar([row],'2024-02-01','2024-03-01')
 assert.equal(cells.length,29);assert.equal(cells[0].value,0);assert.equal(cells[28].period_start,'2024-02-29')
 assert.equal(cells[1].value,null);assert.equal(cells[1].quality_status,'unpublished_or_missing_day')
 assert.equal(cells[1].coverage_ratio,null)
})

test('coverage distinguishes model area from provider hours and eligible days',()=>{
 assert.match(coverageDescription('spatial_area'),/diện tích/)
 assert.match(coverageDescription('valid_hour_slots'),/24 giờ/)
 assert.match(coverageDescription('eligible_daily_values'),/ngày lịch/)
 assert.match(coverageDescription('source_samples'),/mẫu nguồn/)
})
