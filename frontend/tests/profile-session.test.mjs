import {createHash} from 'node:crypto'
import assert from 'node:assert/strict'
import test from 'node:test'
import {sourceModule} from './source-module.mjs'
const {ProfileSessionCache,PROFILE_CACHE_TTL}=await import(sourceModule(new URL('../src/auth/profileSession.ts',import.meta.url)))
const profile={id:'a',role:'expert',is_active:true,full_name:'Expert A'}
function setup(){
 let clock=1_000_000
 const entries=new Map()
 const storage={getItem:k=>entries.get(k)??null,setItem:(k,v)=>entries.set(k,v),removeItem:k=>entries.delete(k)}
 const create=()=>new ProfileSessionCache(()=>storage,'profile-test',()=>clock,async t=>createHash('sha256').update(t).digest('hex'))
 const session={user:{id:'a'},access_token:'ACCESS-SECRET',expires_at:(clock+3_600_000)/1000}
 return {create,entries,storage,session,now:()=>clock,advance:n=>{clock+=n}}
}
test('reload reuses the verified UI profile without another query or storing credentials',async()=>{
 const s=setup();let calls=0
 const load=async()=>{calls++;return profile}
 await s.create().get(s.session,load)
 assert.equal((await s.create().get(s.session,load)).profile.role,'expert')
 assert.equal(calls,1)
 const raw=s.entries.get('profile-test')
 assert.equal(raw.includes('ACCESS-SECRET'),false)
 assert.equal(JSON.parse(raw).access_token,undefined)
 assert.equal(JSON.parse(raw).refresh_token,undefined)
})
test('TTL, token rotation, account changes and forced checks bypass old snapshots',async()=>{
 const s=setup();let calls=0;const cache=s.create(),load=async()=>{calls++;return profile}
 await cache.get(s.session,load)
 s.advance(PROFILE_CACHE_TTL+1);await cache.get(s.session,load);assert.equal(calls,2)
 await cache.get({...s.session,access_token:'rotated'},load);assert.equal(calls,3)
 await cache.get({...s.session,access_token:'rotated'},load,true);assert.equal(calls,4)
 const b={...s.session,user:{id:'b'},access_token:'b-token'}
 assert.equal((await cache.get(b,async()=>({...profile,id:'b',role:'user'}))).profile.id,'b')
})
test('concurrent auth callbacks share one profile query',async()=>{
 const s=setup(),cache=s.create();let release,calls=0
 const load=()=>{calls++;return new Promise(resolve=>{release=resolve})}
 const a=cache.get(s.session,load),b=cache.get(s.session,load)
 await new Promise(resolve=>setTimeout(resolve,0));assert.equal(calls,1)
 release(profile);await Promise.all([a,b])
})
test('logout prevents a late profile response from restoring storage',async()=>{
 const s=setup(),cache=s.create();let release
 const pending=cache.get(s.session,()=>new Promise(resolve=>{release=resolve}))
 await new Promise(resolve=>setTimeout(resolve,0));cache.clear();release(profile);await pending
 assert.equal(s.entries.size,0)
})
test('expired session, disabled account and malformed cache fail closed',async()=>{
 const s=setup(),cache=s.create()
 await assert.rejects(()=>cache.get({...s.session,expires_at:s.now()/1000},async()=>profile))
 s.entries.set('profile-test','broken-json')
 await assert.rejects(()=>cache.get(s.session,async()=>({...profile,is_active:false})))
 assert.equal(s.entries.size,0)
 await assert.rejects(()=>cache.get(s.session,async()=>({...profile,id:'other'})))
})
test('blocked storage and unavailable Web Crypto do not break verified login',async()=>{
 const s=setup()
 const cache=new ProfileSessionCache(()=>{throw new Error('blocked')},'key',s.now,async()=>null)
 assert.equal((await cache.get(s.session,async()=>profile)).profile.id,'a')
})

test('logout during token fingerprinting prevents even starting a stale profile request',async()=>{
 const s=setup();let release,calls=0
 const cache=new ProfileSessionCache(()=>s.storage,'key',s.now,()=>new Promise(resolve=>{release=resolve}))
 const pending=cache.get(s.session,async()=>{calls++;return profile})
 cache.clear();release('fingerprint')
 await assert.rejects(()=>pending)
 assert.equal(calls,0);assert.equal(s.entries.size,0)
})
