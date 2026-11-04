import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { sourceModule } from './source-module.mjs'
const {VIETNAM_MAP_BOUNDS}=await import(sourceModule(new URL('../src/features/geography/vietnamMapViewport.ts',import.meta.url)))

test('basemap viewport retains all Vietnamese provinces and both archipelago display geometries',()=>{
  const data=JSON.parse(readFileSync(new URL('../public/data/vietnam-provinces.geojson',import.meta.url),'utf8'))
  const [[south,west],[north,east]]=VIETNAM_MAP_BOUNDS
  assert.equal(data.features.filter(f=>f.properties.regionKind==='archipelago').length,2)
  const outside=data.features.filter(f=>f.geometry.coordinates.some(poly=>poly.some(ring=>ring.some(([lon,lat])=>lat<south||lat>north||lon<west||lon>east))))
  assert.deepEqual(outside.map(f=>f.properties.name),[])
})
