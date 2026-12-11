"""Measure visible data, requests, and retained resources in headless Chromium."""
import argparse
import asyncio
from collections import Counter
import json
import math
from pathlib import Path
import re
import time
from urllib.parse import urlencode, urlsplit

from expert_workspace_browser import async_playwright, setup

HISTORY = '/expert/history?source=cams&resolution=daily&start=2025-02-01&end=2025-02-28'
CHART = '.expert-history-dashboard svg[aria-label*="điểm dữ liệu"]'
LIVE = '.live-marker,.live-province-shape'
INSTRUMENT = """
window.profile = {longTasks: [], events: [], commits: []};
for (const type of ['longtask','event']) new PerformanceObserver(list => {
    const entries = list.getEntries();
    if (type === 'longtask') profile.longTasks.push(...entries.map(x => x.duration));
    else profile.events.push(...entries.filter(x => x.interactionId).map(x => x.duration));
}).observe({type, buffered: true, ...(type === 'event' ? {durationThreshold: 16} : {})});
window.__REACT_DEVTOOLS_GLOBAL_HOOK__ = {
    supportsFiber: true,
    inject: () => 1,
    onCommitFiberRoot: (_, root) => {
        const duration = root.current.actualDuration;
        if (Number.isFinite(duration) && duration >= 0) profile.commits.push(duration);
    },
};
document.addEventListener('click', () => {
    window.lastAction = performance.now();
    requestAnimationFrame(() => requestAnimationFrame(() => {
        profile.feedback = performance.now() - lastAction;
    }));
}, true);
"""

def quantiles(samples):
    data = sorted(samples)
    return {f'p{p}': round(data[math.ceil(len(data)*p/100)-1], 1) for p in (50, 95, 99)}


async def navigate(page, path):
    await page.evaluate("""path => {
      const link = document.createElement('a');
      link.href = path; document.body.append(link); link.click(); link.remove();
    }""", path)


async def ready(page, selector, expected=None):
    element = page.locator(f':is({selector}):visible').first
    await element.wait_for(timeout=30_000)
    if expected:
        await page.wait_for_function("([selector, label]) => [...document.querySelectorAll(selector)].some(e => e.getClientRects().length && e.getAttribute('aria-label')?.includes(label))",
                                     arg=[selector, expected], timeout=30_000)


async def run(args):
    records = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chrome, args=['--no-sandbox', '--disable-dev-shm-usage'])
        context = await browser.new_context(viewport={'width': 1440, 'height': 900})
        await setup(context, 'admin')
        if args.fixture:
            # Use the normal Expert endpoints on this loopback-only API.
            await context.unroute('**/api/expert/**')
            await context.set_extra_http_headers({'X-Benchmark-Scale': str(args.fixture)})
        else:
            # Keep public history and Live on the real API. Admin fixture
            # auth supplies a published historical payload for role UI tests.
            async def admin(route):
                url = urlsplit(route.request.url)
                conditional = route.request.headers.get('if-none-match')
                headers = {'If-None-Match': conditional} if conditional else {}
                response = await context.request.get(f'{args.url}/api/dashboard?{url.query}', headers=headers)
                await route.fulfill(response=response)
            await context.route('**/api/admin/dashboard*', admin)
        await context.add_init_script(INSTRUMENT)
        page = await context.new_page()
        cdp = await context.new_cdp_session(page)
        await cdp.send('Performance.enable')
        await page.goto(args.url + (HISTORY if args.fixture else '/'))
        await ready(page, CHART if args.fixture else LIVE)
        requests = []
        page.on('request', lambda req: requests.append(urlsplit(req.url).path + '?' + urlsplit(req.url).query) if '/api/' in req.url else None)

        async def step(label, action, selector, expected=None):
            before = {item['name']: item['value'] for item in (await cdp.send('Performance.getMetrics'))['metrics']}
            await page.evaluate("""() => {
                performance.clearResourceTimings();
                profile.longTasks.length=profile.events.length=profile.commits.length=0;
                profile.feedback=null;
                window.lastAction=null;
            }""")
            requests.clear()
            start = time.perf_counter()
            await action()
            await ready(page, selector, expected)
            await page.evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
            elapsed = (time.perf_counter() - start) * 1000
            data = await page.evaluate("""() => ({
                ...profile,
                dataReadyMs:window.lastAction == null ? null : performance.now() - window.lastAction,
                screens:document.querySelectorAll('[data-route-screen]').length,
                hiddenMaps:document.querySelectorAll('[hidden] .leaflet-container').length,
                resources:performance.getEntriesByType('resource').filter(e=>e.name.includes('/api/'))
                    .map(e=>({path:new URL(e.name).pathname, start:e.startTime, ms:e.duration, wire:e.transferSize,
                        decoded:e.decodedBodySize, server:e.serverTiming.map(x=>[x.name,x.duration])})),
            })""")
            await cdp.send('HeapProfiler.collectGarbage')
            final = {item['name']: item['value'] for item in (await cdp.send('Performance.getMetrics'))['metrics']}
            counts = Counter(requests)
            records.append(dict(label=label, ms=elapsed, requests=len(requests), duplicate_requests=sum(n-1 for n in counts.values()),
                                heap=final['JSHeapUsedSize'], nodes=final['Nodes'], listeners=final['JSEventListeners'],
                                blocking_ms=sum(max(ms-50, 0) for ms in data['longTasks']),
                                script_ms=1000*(final['ScriptDuration']-before['ScriptDuration']),
                                layout_ms=1000*(final['LayoutDuration']-before['LayoutDuration']), **data))
            args.output.write_text(json.dumps({'records': records}, indent=2))

        if not args.fixture:
            for index in range(args.rounds):
                phase = 'cold' if index == 0 else 'warm'
                for label, path, selector in [
                    ('history', HISTORY, CHART), ('expert', '/expert', '#expert-filters'),
                    ('admin', '/admin', '.admin-page svg[aria-label*="điểm dữ liệu"]'),
                    ('user', '/', LIVE),
                ]:
                    await step(f'{phase}_{label}', lambda path=path: navigate(page, path), selector)
            await navigate(page, HISTORY)
            await ready(page, CHART)
        else:
            # Record the already-ready first data render under the fixed query.
            initial = await page.evaluate("""() => ({
                resources:performance.getEntriesByType('resource').filter(e=>e.name.includes('/api/dashboard')).map(e=>({
                    ms:e.duration, wire:e.transferSize, decoded:e.decodedBodySize,
                })), chart:document.querySelector('svg[aria-label*="điểm dữ liệu"]').getAttribute('aria-label'),
                commits:profile.commits,
            })""")
            records.append(dict(label='initial_fixture', **initial))

        async def choose(control, name):
            await page.locator('.expert-history-dashboard').get_by_role('button', name=control, exact=True).click()
            await page.get_by_role('listbox', name=control).get_by_role('option', name=name).click()

        async def province_count():
            await page.locator('.expert-history-dashboard').get_by_role('button', name='Khu vực', exact=True).click()
            options = page.get_by_role('listbox', name='Khu vực').get_by_role('option')
            await options.first.wait_for()
            count = await options.count()
            await page.keyboard.press('Escape')
            await options.first.wait_for(state='hidden')
            return count

        expected_provinces = await province_count()
        assert expected_provinces > 30
        for index in range(args.rounds):
            for region in ('Hà Nội', 'Hồ Chí Minh'):
                await step('province', lambda region=region: choose('Khu vực', re.compile(region)), CHART, region)
            for metric in ('PM10', 'PM2.5'):
                await step('metric', lambda metric=metric: choose('Chỉ số', metric), CHART, metric)
        async def table():
            await page.get_by_text('Chi tiết quan sát và xuất CSV', exact=True).click()
        await step('table', table, '.observation-panel tbody tr')
        if args.fixture:
            started = time.perf_counter()
            await page.goto(args.url + HISTORY + '&provinceCode=01')
            await ready(page, CHART, 'Hà Nội')
            elapsed = (time.perf_counter() - started) * 1000
            scoped = await page.evaluate("""() => ({
                resources:performance.getEntriesByType('resource').filter(e=>e.name.includes('/api/dashboard')).map(e=>({
                    ms:e.duration, wire:e.transferSize, decoded:e.decodedBodySize,
                    scope: new URL(e.name).searchParams.get('province_code'),
                })), commits:profile.commits,
            })""")
            assert any(row['scope'] == '01' and row['decoded'] > 0 for row in scoped['resources'])
            # The direct route has no warm national payload to borrow.
            await page.wait_for_function("""() => performance.getEntriesByType('resource').some(
                entry => new URL(entry.name).searchParams.get('view') === 'snapshot' && entry.decodedBodySize > 0)""")
            await page.locator('.expert-history-dashboard .leaflet-interactive').first.wait_for()
            assert await province_count() == expected_provinces
            records.append(dict(label='direct_province', ms=elapsed, **scoped))
            config = {'source': 'cams', 'locations': ['01', '79'], 'metrics': ['aqi', 'pm25'], 'start': '2025-01-01',
                      'end': '2025-12-31', 'timeline_id': f'benchmark-{args.fixture}'}
            await navigate(page, '/expert/timeseries?' + urlencode({'config': json.dumps(config)}))
            await ready(page, '#expert-filters')
            toggle = page.get_by_role('button', name='Bộ lọc +', exact=True)
            if await toggle.is_visible():
                await toggle.click()
            analysis = page.get_by_role('button', name='Phân tích dữ liệu')
            await step('expert_analysis', analysis.click, '.ex-analysis-canvas svg')
            for _ in range(args.rounds):
                for tab, selector in [
                    ('Giá trị tháng', '.ex-tabs [role=tabpanel]:not([hidden]) tbody tr'),
                    ('Trực quan hóa', '.ex-analysis-canvas svg'),
                ]:
                    await step('analysis_tab', page.get_by_role('tab', name=tab, exact=True).click, selector)
        else:
            for code in ('01','04','08','11','12','14','15','19','20','22','24','25','26','27'):
                await step('detail_route', lambda code=code: navigate(page, '/province/' + code), '.record-page')
            await step('after_churn', lambda: navigate(page, HISTORY), CHART)
        await browser.close()
    summary = {}
    for label in {row['label'] for row in records if 'ms' in row}:
        summary[label] = quantiles([row['ms'] for row in records if row['label'] == label])
    args.output.write_text(json.dumps({'summary': summary, 'records': records}, indent=2))
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--chrome', default='/usr/bin/google-chrome')
    parser.add_argument('--rounds', type=int, default=8)
    parser.add_argument('--fixture', type=int, choices=(2, 5, 10, 20))
    asyncio.run(run(parser.parse_args()))
