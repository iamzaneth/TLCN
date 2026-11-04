import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { sourceModule } from './source-module.mjs'
const {VIETNAM_MAP_BOUNDS}=await import(sourceModule(new URL('../src/features/geography/vietnamMapViewport.ts',import.meta.url)))
const {placePointerCard}=await import(sourceModule(new URL('../src/features/geography/hoverCardPlacement.ts',import.meta.url)))

test('basemap viewport retains all Vietnamese provinces and both archipelago display geometries',()=>{
  const data=JSON.parse(readFileSync(new URL('../public/data/vietnam-provinces.geojson',import.meta.url),'utf8'))
  const [[south,west],[north,east]]=VIETNAM_MAP_BOUNDS
  assert.equal(data.features.filter(f=>f.properties.regionKind==='archipelago').length,2)
  const outside=data.features.filter(f=>f.geometry.coordinates.some(poly=>poly.some(ring=>ring.some(([lon,lat])=>lat<south||lat>north||lon<west||lon>east))))
  assert.deepEqual(outside.map(f=>f.properties.name),[])
})

test('pointer cards stay outside the cursor, align one corner and remain within wide and narrow viewports',()=>{
  for(const bounds of [{left:32,top:8,right:1000,bottom:992},{left:8,top:76,right:352,bottom:836},{left:32,top:8,right:316,bottom:700}]) {
    for(const naturalHeight of [160,400,1200])for(const fx of [.02,.25,.5,.75,.98])for(const fy of [.02,.5,.98]) {
      const p={x:bounds.left+(bounds.right-bounds.left)*fx,y:bounds.top+(bounds.bottom-bounds.top)*fy}
      const card=placePointerCard(p,bounds,310,naturalHeight)
      const right=card.left+card.width,bottom=card.top+Math.min(naturalHeight,card.maxHeight)
      assert.ok(card.left>=bounds.left && right<=bounds.right+.001)
      assert.ok(card.top>=bounds.top-.001 && bottom<=bounds.bottom+.001)
      assert.ok(card.width>0 && card.maxHeight>0)
      assert.ok(!(p.x>card.left&&p.x<right&&p.y>card.top&&p.y<bottom),'card must not cover the pointer')
      assert.ok([card.left-p.x,right-p.x,card.top-p.y,bottom-p.y].some(delta=>Math.abs(delta)<.001),'a corner must share the pointer axis')
    }
  }
})

test('pointer cards avoid zoom controls and preserve an exact horizontal corner gap',()=>{
  const bounds={left:8,top:8,right:900,bottom:700},obstacle={left:10,top:150,right:70,bottom:230}
  const ordinary=placePointerCard({x:400,y:300},bounds,310,200)
  assert.equal(ordinary.left,412);assert.equal(ordinary.top,300)
  for(const p of [{x:40,y:240},{x:80,y:160},{x:40,y:400}]) {
    const card=placePointerCard(p,bounds,310,500,12,obstacle)
    assert.ok(card.left>=obstacle.right||card.left+card.width<=obstacle.left||card.top>=obstacle.bottom||card.top+Math.min(500,card.maxHeight)<=obstacle.top)
  }
})
