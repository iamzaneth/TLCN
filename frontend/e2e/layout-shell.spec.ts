import {expect,test} from '@playwright/test'
import {liveFixture} from './fixtures/live'
import fixture from './fixtures/expert.json' with {type:'json'}

test('F5 session loading is centered and account actions use the existing header',async({page})=>{
 await liveFixture(page)
 let release!:()=>void
 const wait=new Promise<void>(resolve=>{release=resolve})
 await page.route('http://127.0.0.1:54321/rest/v1/profiles**',async route=>{
  await wait
  await route.fulfill({json:[{id:'11111111-1111-4111-8111-111111111111',role:'expert',full_name:'Expert Test',is_active:true}]})
 })
 await page.route('**/api/expert/catalog',route=>route.fulfill({json:fixture.catalog}))
 await page.goto('/expert')
 const loading=page.getByRole('status',{name:'Đang khôi phục phiên đăng nhập…'})
 await expect(loading).toBeVisible()
 const content=await loading.locator('.page-loading-content').boundingBox()
 const viewport=await page.evaluate(()=>({width:document.documentElement.clientWidth,height:window.innerHeight}))
 expect(Math.abs(content!.x+content!.width/2-viewport.width/2)).toBeLessThan(12)
 expect(Math.abs(content!.y+content!.height/2-viewport.height/2)).toBeLessThan(12)
 release()
 const trigger=page.getByRole('button',{name:'Tài khoản',exact:true})
 await expect(trigger).toBeVisible()
 await expect(page.locator('.page-loading')).toHaveCount(0)
 expect((await page.locator('.ex-header').boundingBox())!.y).toBe(0)
 await expect(page.getByText('admin@example.test',{exact:true})).not.toBeVisible()
 await trigger.click()
 await expect(page.getByText('admin@example.test',{exact:true})).toBeVisible()
 await expect(page.getByRole('button',{name:'Đăng xuất',exact:true})).toBeVisible()
 await page.keyboard.press('Escape')
 await expect(page.locator('.account-menu')).not.toHaveAttribute('open')
 await expect(trigger).toBeFocused()
 await trigger.click()
 await page.getByRole('heading',{name:'Khám phá dữ liệu. Hiểu rõ biến động.'}).click()
 await expect(page.locator('.account-menu')).not.toHaveAttribute('open')
 await page.screenshot({path:'/tmp/clkk-expert-account-desktop.png',fullPage:false})
})

test('mobile avatar stays within the Expert header and its popover fits the viewport',async({page})=>{
 await liveFixture(page)
 await page.route('**/api/expert/catalog',route=>route.fulfill({json:fixture.catalog}))
 await page.setViewportSize({width:390,height:844})
 await page.goto('/expert')
 const trigger=page.getByRole('button',{name:'Tài khoản',exact:true})
 await expect(trigger).toBeVisible()
 await expect(page.locator('.page-loading')).toHaveCount(0)
 await expect(trigger).toHaveCount(1)
 const header=await page.locator('.ex-header').boundingBox()
 expect(header!.y).toBe(0);expect(header!.height).toBeLessThan(100)
 await trigger.click()
 const popup=await page.locator('.account-popover').boundingBox()
 expect(popup!.x).toBeGreaterThanOrEqual(0)
 expect(popup!.x+popup!.width).toBeLessThanOrEqual(390)
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true)
 await page.screenshot({path:'/tmp/clkk-expert-account-mobile.png',fullPage:false})
})

test('Public and Admin Live have one compact account control inside their own header',async({page})=>{
 await liveFixture(page)
 for(const path of ['/','/admin?mode=live','/expert/live']){
  await page.goto(path)
  await expect(page.locator('.live-dashboard')).toBeVisible()
  await expect(page.locator('.page-loading')).toHaveCount(0)
  await expect(page.getByRole('button',{name:'Tài khoản',exact:true})).toHaveCount(1)
  if(path.startsWith('/expert'))await expect(page.locator('.ex-header .account-menu')).toHaveCount(1)
  else await expect(page.locator('.live-dashboard > header .account-menu')).toHaveCount(1)
 }
})
