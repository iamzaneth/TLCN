import assert from 'node:assert/strict'
import test from 'node:test'
import { sourceModule } from './source-module.mjs'
const { aqiLevel, getMapColorScale } = await import(sourceModule(new URL('../src/features/geography/mapColorScale.ts', import.meta.url)))
test('all six VN AQI boundaries preserve zero and missing', () => {
 const levels = [[0,0],[50,0],[51,1],[100,1],[101,2],[150,2],[151,3],[200,3],[201,4],[300,4],[301,5]]
 const colors = ['#00e400','#ffff00','#ff7e00','#ff0000','#8f3f97','#7e0023']
 for (const [value,index] of levels) assert.equal(aqiLevel(value).color, colors[index])
 for (const value of [null,undefined,NaN,Infinity,-1]) assert.equal(aqiLevel(value),null)
 assert.deepEqual(getMapColorScale('aqi').colors, colors)
})
