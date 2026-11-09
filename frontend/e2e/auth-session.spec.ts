import { expect, test, type Page } from '@playwright/test'
import fixture from './fixtures/expert.json' with {type:'json'}
const id='11111111-1111-4111-8111-111111111111'
async function authSession(page:Page) {
 await page.addInitScript(({id})=>{
  if(sessionStorage.getItem('test-auth-seeded'))return
  sessionStorage.setItem('test-auth-seeded','yes')
  localStorage.setItem('sb-127-auth-token',JSON.stringify({access_token:'session-token-first',refresh_token:'refresh-first',token_type:'bearer',expires_in:3600,expires_at:Math.floor(Date.now()/1000)+3600,user:{id,aud:'authenticated',role:'authenticated',email:'expert@example.test',app_metadata:{provider:'email',providers:['email']},user_metadata:{},created_at:new Date().toISOString()}}))
 },{id})
 let checks=0,refreshes=0
 let role='expert',active=true
 await page.route('http://127.0.0.1:54321/rest/v1/profiles**',route=>{checks++;return route.fulfill({json:[{id,role,is_active:active,full_name:'Session Expert'}]})})
 await page.route('http://127.0.0.1:54321/auth/v1/token**',route=>{
  refreshes++
  return route.fulfill({json:{access_token:'session-token-renewed',refresh_token:'refresh-renewed',token_type:'bearer',expires_in:3600,expires_at:Math.floor(Date.now()/1000)+3600,user:{id,aud:'authenticated',role:'authenticated',email:'expert@example.test',app_metadata:{provider:'email',providers:['email']},user_metadata:{},created_at:new Date().toISOString()}}})
 })
 await page.route('http://127.0.0.1:54321/auth/v1/logout**',route=>route.fulfill({status:204,body:''}))
 await page.route('**/api/expert/catalog',route=>route.fulfill({json:fixture.catalog}))
 return {checks:()=>checks,refreshes:()=>refreshes,setRole:(value:string)=>{role=value},disable:()=>{active=false}}
}
const ready=(page:Page)=>expect(page.getByRole('heading',{name:'Khám phá dữ liệu. Hiểu rõ biến động.'})).toBeVisible()

test('F5 and full navigation reuse a verified profile without a second role query',async({page})=>{
 const auth=await authSession(page)
 await page.goto('/expert');await ready(page)
 expect(auth.checks()).toBe(1)
 await page.reload();await ready(page)
 expect(auth.checks()).toBe(1)
 await page.goto('/expert/seasonality')
 await expect(page.getByRole('heading',{name:'Khám phá chu kỳ'})).toBeVisible()
 expect(auth.checks()).toBe(1)
 const entries=await page.evaluate(()=>Object.keys(sessionStorage).filter(key=>key.startsWith('clkk.profile.v1:')).map(key=>sessionStorage.getItem(key)!))
 expect(entries).toHaveLength(1)
 expect(entries[0]).not.toContain('session-token-first')
 expect(entries[0]).not.toContain('refresh-first')
})

test('expired UI cache is revalidated after reload and role revocation is applied',async({page})=>{
 const auth=await authSession(page)
 await page.goto('/expert');await ready(page)
 auth.setRole('user')
 await page.evaluate(()=>{
  const key=Object.keys(sessionStorage).find(key=>key.startsWith('clkk.profile.v1:'))!
  const entry=JSON.parse(sessionStorage.getItem(key)!)
  entry.verifiedAt=Date.now()-6*60000;entry.expiresAt=Date.now()-1;sessionStorage.setItem(key,JSON.stringify(entry))
 })
 await page.reload()
 await expect(page.getByRole('heading',{name:'403 — Không có quyền truy cập'})).toBeVisible()
 expect(auth.checks()).toBe(2)
})

test('logout clears the cached UI profile and cannot restore it on F5',async({page})=>{
 await authSession(page)
 await page.goto('/expert');await ready(page)
 await page.getByRole('button',{name:'Tài khoản',exact:true}).click()
 await page.getByRole('button',{name:'Đăng xuất'}).click()
 await expect(page).toHaveURL(/\/(login)?$/)
 expect(await page.evaluate(()=>Object.keys(sessionStorage).filter(key=>key.startsWith('clkk.profile.v1:')))).toEqual([])
 await page.goto('/expert')
 await expect(page).toHaveURL('/login')
})

test('concurrent API 401s rotate once and replay the original POST bodies',async({page})=>{
 const auth=await authSession(page),bodies:string[]=[]
 await page.route('**/api/expert/auth-probe',route=>{
  bodies.push(route.request().postData()??'')
  const valid=route.request().headers().authorization==='Bearer session-token-renewed'
  return route.fulfill({status:valid?200:401,json:valid?{ok:true}:{detail:'Expired access token'}})
 })
 await page.goto('/expert');await ready(page)
 const statuses=await page.evaluate(async()=>{
  const entry='/src/auth/client.ts'
  const {authenticatedFetch}=await import(/* @vite-ignore */entry)
  return Promise.all([1,2].map(async probe=>(await authenticatedFetch('/api/expert/auth-probe',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({probe})})).status))
 })
 expect(statuses).toEqual([200,200]);expect(auth.refreshes()).toBe(1)
 expect(bodies.filter(body=>body==='{"probe":1}')).toHaveLength(2)
 expect(bodies.filter(body=>body==='{"probe":2}')).toHaveLength(2)
 await expect.poll(auth.checks).toBe(2)
 await page.reload();await ready(page)
 expect(auth.checks()).toBe(2)
})

test('API 403 forces background profile revalidation despite a fresh cached role',async({page})=>{
 const auth=await authSession(page)
 await page.route('**/api/expert/auth-probe',route=>route.fulfill({status:403,json:{detail:'Role revoked'}}))
 await page.goto('/expert');await ready(page)
 auth.setRole('user')
 await page.evaluate(async()=>{const entry='/src/auth/client.ts';const {authenticatedFetch}=await import(/* @vite-ignore */entry);await authenticatedFetch('/api/expert/auth-probe')})
 await expect(page.getByRole('heading',{name:'403 — Không có quyền truy cập'})).toBeVisible()
 expect(auth.checks()).toBe(2)
})

test('background TTL expiry picks up role changes without remounting a fresh dashboard',async({page})=>{
 await page.clock.install({time:new Date()})
 const auth=await authSession(page)
 await page.goto('/expert');await ready(page)
 auth.setRole('user')
 await page.clock.fastForward(5*60000+1000)
 await expect(page.getByRole('heading',{name:'403 — Không có quyền truy cập'})).toBeVisible()
 expect(auth.checks()).toBe(2)
})

test('an invalid refresh token clears the UI cache and requires sign-in',async({page})=>{
 await authSession(page)
 await page.route('http://127.0.0.1:54321/auth/v1/token**',route=>route.fulfill({status:400,json:{error:'invalid_grant',error_description:'Invalid Refresh Token: Refresh Token Not Found',code:'refresh_token_not_found'}}))
 await page.route('**/api/expert/auth-probe',route=>route.fulfill({status:401,json:{detail:'Expired session'}}))
 await page.goto('/expert');await ready(page)
 await page.evaluate(async()=>{const entry='/src/auth/client.ts';const {authenticatedFetch}=await import(/* @vite-ignore */entry);await authenticatedFetch('/api/expert/auth-probe')}).catch(error=>{if(!String(error).includes('Execution context was destroyed'))throw error})
 await expect(page).toHaveURL('/login')
 expect(await page.evaluate(()=>Object.keys(sessionStorage).filter(key=>key.startsWith('clkk.profile.v1:')))).toEqual([])
})
