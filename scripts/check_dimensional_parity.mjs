// Compare the actual pre-rebuild frontend with the restored frontend against
// one real pinned Gold QA server. Only Live/auth transports use browser fixtures.
import { chromium } from '../frontend/node_modules/@playwright/test/index.mjs'
import { liveFixture } from '../frontend/e2e/fixtures/live.ts'
import { writeFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
const root=fileURLToPath(new URL('../',import.meta.url))
const output=process.env.AQ_VISUAL_OUTPUT||root+'reports/gold/aq_lakehouse/refinement'
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_BINARY||'/usr/bin/google-chrome'})
const cases=[
 ['user','/','.live-map'],
 ['admin-history','/admin?mode=historical&source=cams&resolution=daily&start=2003-01-02&end=2003-01-08','.historical-province-map'],
 ['expert-history','/expert/history?source=cams&provinceCode=01&resolution=daily&start=2003-01-02&end=2003-01-08','.historical-province-map'],
 ['expert-analysis','/expert','.ex-header'],
 ['admin-live','/admin?mode=live','.live-map'],
]
const result={baseline:'3dc692e',kind:'real pinned Gold; synthetic browser auth/Live fixtures; no cloud credentials in QA server',cases:[]}
for(const [name,path,selector] of cases)for(const width of [1440,390])for(const [version,base] of [['baseline',process.env.BASELINE_UI_URL||'http://127.0.0.1:5207'],['current',process.env.CURRENT_UI_URL||'http://127.0.0.1:5206']]){
 const context=await browser.newContext({viewport:{width,height:width===390?844:1000},reducedMotion:'reduce'})
 const page=await context.newPage();await page.clock.setFixedTime(new Date('2026-11-10T12:00:00Z'))
 const errors=[];const failed=[]
 page.on('pageerror',e=>errors.push(e.message));page.on('response',r=>{if(r.url().includes('/api/')&&r.status()>=400)failed.push({url:r.url(),status:r.status()})})
 const live=await liveFixture(page)
 await page.route('**/api/live/locations?**',route=>route.fulfill({json:{locations:live.records,total:live.records.length,limit:1000,offset:0,generated_at_utc:'2026-11-10T12:00:00Z'}}))
 await page.route('**/api/admin/live/summary',route=>route.fulfill({json:{providers:[],diagnostics:[]}}))
 await page.goto(base+path);await page.locator(selector).first().waitFor({timeout:30000})
 await page.locator('.page-loading').first().waitFor({state:'detached',timeout:30000})
 await page.evaluate(()=>document.fonts.ready);await page.mouse.move(1,1);await page.waitForTimeout(1600)
 const screenshot=`${name}-${width}-${version}.png`
 await page.screenshot({path:output+'/'+screenshot,fullPage:false,animations:'disabled'})
 result.cases.push({name,width,version,screenshot,errors,failed,horizontalOverflow:await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth)})
 await context.close()
}
await browser.close()
await writeFile(output+'/browser-real-gold-parity.json',JSON.stringify(result,null,2))
if(result.cases.some(r=>r.errors.length||r.failed.length||r.horizontalOverflow))process.exitCode=1
