"""Browser regression against the real app; API fixtures exist only in this test.
Run: backend/.venv/bin/python frontend/tests/expert_workspace_browser.py [--baseline]
"""
import asyncio, csv, io, json, math, os, statistics, sys, time
from pathlib import Path
from urllib.parse import urlencode, urlparse, parse_qs
from playwright.async_api import async_playwright
from table_geometry import geometry

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get('EXPERT_TEST_ARTIFACTS', Path('/tmp/tlcn-expert-workspace')))
BASE = os.environ.get('EXPERT_TEST_URL', 'http://127.0.0.1:5174')
NAMES = ['Hà Nội', 'Thành phố Hồ Chí Minh', 'Đà Nẵng', 'Bà Rịa – Vũng Tàu', 'Thừa Thiên Huế', 'Hải Phòng', 'Cần Thơ', 'An Giang']
METRICS = {'pm25': {'unit': 'µg/m³', 'quantity': 'concentration'}, 't2m': {'unit': '°C', 'quantity': 'temperature'}}
CATALOG = dict(source='cams', cadences=['monthly'], timeline='test-publication', start='2024-01-01', end='2025-12-31', locations=[dict(code=str(i), name=n) for i, n in enumerate(NAMES)], metrics=METRICS, limitations=['Test fixture: monthly model data.'])
CONFIG = dict(source='cams', locations=['0','1','2'], metrics=['pm25','t2m'], start='2024-01-01', end='2025-12-31', min_coverage=.8, min_pairs=6, rolling_window=3, comparison_year=2025, timeline_id='test-publication')

def stats(values, expected):
    a = sorted(x for x in values if x is not None)
    def q(p):
        if not a: return None
        i = (len(a)-1)*p
        return a[int(i)] + (a[min(int(i)+1,len(a)-1)]-a[int(i)])*(i-int(i))
    return dict(n=len(a), expected=expected, coverage=len(a)/expected if expected else None, mean=statistics.mean(a) if a else None, median=statistics.median(a) if a else None, std=statistics.stdev(a) if len(a)>1 else None, minimum=min(a) if a else None, maximum=max(a) if a else None, **{f'p{p}':q(p/100) for p in [25,75,90,95]})

def analysis(config, view):
    first = int(config['start'][:4])*12+int(config['start'][5:7])-1
    last = int(config['end'][:4])*12+int(config['end'][5:7])-1
    months = [f'{n//12:04d}-{n%12+1:02d}' for n in range(first,last+1)]
    series=[]
    for code in config['locations']:
        for metric in config['metrics']:
            points=[]
            for i,m in enumerate(months):
                # Zero, a long value and missing data deliberately exercise UI precision/state.
                value = None if (i==8 and code=='1') or code=='7' else 0 if i==0 else round((18 if metric=='t2m' else 25)+int(code)*3+i*.7+math.sin(i)*5,5)
                if code=='6' and metric=='pm25': value=1234567.89123
                if code=='5' and metric=='pm25' and i==18: value=2000.01
                points.append(dict(date=m,value=value,rolling=None))
            for i,p in enumerate(points):
                w=[x['value'] for x in points[max(0,i-2):i+1]]
                p['rolling']=statistics.mean(w) if len(w)==3 and None not in w else None
            st=stats([p['value'] for p in points],len(months))
            annual=[]
            for year in sorted(set(m[:4] for m in months)):
                ys=[p['value'] for p in points if p['date'].startswith(year)]
                ast=stats(ys,len(ys));annual.append(dict(year=int(year),eligible=bool(ast['n']) and ast['coverage']>=.8,**ast))
            seasonal=[dict(month=m,**stats([p['value'] for p in points if int(p['date'][5:])==m],sum(int(p['date'][5:])==m for p in points))) for m in range(1,13)]
            a=stats([p['value'] for p in points if p['date'].startswith('2024')],12);b=stats([p['value'] for p in points if p['date'].startswith('2025')],12)
            ok=bool(a['n'] and b['n']) and min(a['coverage'],b['coverage'])>=.8
            delta=b['mean']-a['mean'] if ok else None
            series.append(dict(location=code,name=NAMES[int(code)],metric=metric,unit=METRICS[metric]['unit'],points=points,statistics=st,eligible=bool(st['n']) and st['coverage']>=.8,annual=annual,seasonal=seasonal,histogram=[],comparison=dict(a=a,b=b,eligible=ok,delta=delta,percent=delta/a['mean']*100 if ok and a['mean'] else None)))
    pairs=[]
    if view!='series' and len(config['metrics'])>1:
        for code in config['locations']:
            local=[s for s in series if s['location']==code]
            paired = [dict(date=x['date'], x=x['value'], y=y['value']) for x, y in zip(local[0]['points'], local[1]['points'])
                      if x['value'] is not None and y['value'] is not None]
            pairs.append(dict(location=code,x=local[0]['metric'],y=local[1]['metric'],n=len(paired),pearson=.875,spearman=.912,pairs=paired,reason=None if local[0]['eligible'] else 'Chưa đủ độ phủ'))
    return dict(view=view,query=config,series=series,correlations=pairs,metadata=dict(source='CAMS',timeline='test-publication',generation='test-generation',timezone='Asia/Ho_Chi_Minh',cadence='monthly',method='test-type7-sample-std',metrics=METRICS,aggregation='Mean of monthly values; type 7; sample std.',coverageDefinition='Valid month values / requested calendar months'),limitations=['Dữ liệu mô hình, không phải quan trắc trạm.','Độ phủ tháng không phải độ đầy đủ mẫu giờ.'])

async def setup(context, role='expert'):
    env={}
    for line in (ROOT/'frontend/.env.local').read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            k,v=line.split('=',1);env[k]=v.strip().strip('\"').strip("'")
    host=urlparse(env['VITE_SUPABASE_URL']).hostname
    project=host.split('.')[0]
    user=dict(id='00000000-0000-0000-0000-000000000001',email='fixture@example.test',aud='authenticated',role='authenticated',app_metadata={},user_metadata={})
    session=dict(access_token='test-browser-session',refresh_token='test-refresh',expires_at=int(time.time())+3600,expires_in=3600,token_type='bearer',user=user)
    await context.add_init_script('localStorage.setItem('+json.dumps('sb-'+project+'-auth-token')+','+json.dumps(json.dumps(session))+');')
    await context.route('**/rest/v1/profiles*',lambda r:r.fulfill(json=dict(id=user['id'],full_name='Browser fixture',role=role,is_active=True)))
    calls=[]
    async def api(route):
        path=urlparse(route.request.url).path
        if path.endswith('/catalog'): await route.fulfill(json=CATALOG)
        elif path.endswith('/analysis'):
            config=route.request.post_data_json;calls.append(config)
            await route.fulfill(json=analysis(config,'correlation' if 'view=correlation' in route.request.url else 'series'))
        elif path == '/api/exceedances/standards':
            await route.fulfill(json=dict(regulation='QCVN 05:2023/BTNMT',version='test-registry',thresholds=[dict(pollutant='pm25',period='24h',limit=50,unit='µg/m³',effective_start='2023-09-12',effective_end=None,source='https://example.test/regulation')]))
        elif path == '/api/exceedances/summary':
            await route.fulfill(json=dict(candidate_count=0,eligible_count=0,eligible_percentage=None,exceeding_locations=None,exceeding_windows=None,exceeding_days=None,candidates=[],total=0,reasons={},message='Chưa đủ dữ liệu nồng độ phù hợp để đánh giá vượt ngưỡng QCVN.'))
        else: await route.fulfill(json={})
    await context.route('**/api/expert/**',api)
    await context.route('**/api/exceedances/**',api)
    return calls

async def load(page,module,config=CONFIG):
    await page.goto(BASE+'/expert/'+module+'?'+urlencode({'config':json.dumps(config)}))
    await page.locator('#expert-filters').wait_for()
    toggle=page.get_by_role('button',name='Bộ lọc +')
    if await toggle.is_visible(): await toggle.click()
    await page.get_by_role('button',name='Phân tích dữ liệu').click()
    await page.get_by_text('KẾT QUẢ ĐÃ ÁP DỤNG',exact=True).wait_for()
    await page.wait_for_timeout(200)

async def no_overflow(page):
    size=await page.evaluate('({width:document.documentElement.scrollWidth, viewport:innerWidth})')
    assert size['width']<=size['viewport'],size

async def table_alignment(page):
    table=page.locator('.ex-data-table:visible').first
    result=await table.evaluate("""table => {
      const headings=[...table.querySelectorAll('thead th')];
      const cells=[...table.querySelector('tbody tr').children];
      return headings.map((h,i)=>({column:h.dataset.column,head:h.getBoundingClientRect().toJSON(),cell:cells[i].getBoundingClientRect().toJSON(),ha:getComputedStyle(h).textAlign,ca:getComputedStyle(cells[i]).textAlign}));
    }""")
    for col in result:
        assert abs(col['head']['x']-col['cell']['x'])<1,col
        assert abs(col['head']['width']-col['cell']['width'])<1,col
        assert col['ha']==col['ca'],col
    region=table.locator('..')
    await region.evaluate('(e)=>e.scrollLeft=600')
    sticky=await table.locator('tbody th').first.bounding_box()
    box=await region.bounding_box()
    if await table.locator('tbody [data-column=name]').count():
        assert abs(sticky['x']-box['x'])<3,(sticky,box)
    await region.evaluate('(e)=>e.scrollLeft=0')
    if await region.evaluate('(e)=>e.scrollWidth>e.clientWidth'):
        await region.focus();await page.keyboard.press('ArrowRight');await page.wait_for_timeout(150)
        assert await region.evaluate('(e)=>e.scrollLeft')>0
    await region.evaluate('(e)=>e.scrollLeft=0')
    return max(max(abs(col['head']['x']-col['cell']['x']), abs(col['head']['width']-col['cell']['width'])) for col in result)

async def regressions(page,calls,out,measurements):
    await load(page,'timeseries')
    count=len(calls)
    month=page.get_by_label('Tháng đang tra cứu',exact=True)
    assert await month.input_value()=='2025-12'
    await page.get_by_role('button',name='Tháng trước',exact=True).click()
    assert await month.input_value()=='2025-11'
    await page.get_by_role('button',name='Tháng sau',exact=True).click()
    await month.fill('2024-09')
    assert 'Thiếu dữ liệu' in await page.locator('.ex-month-details').inner_text()
    assert await page.get_by_label('Bắt đầu khoảng biểu đồ').input_value()=='2024-01'
    assert await page.get_by_label('Kết thúc khoảng biểu đồ').input_value()=='2025-12'
    await page.get_by_label('Bắt đầu khoảng biểu đồ').fill('2025-01')
    assert await month.input_value()=='2025-01'
    await page.get_by_label('Biến hiển thị').select_option('t2m')
    assert await month.input_value()=='2025-01'
    assert '°C' in await page.locator('.ex-month-details').inner_text()
    assert len(calls)==count,'Month/metric lookup must reuse loaded data'
    await page.get_by_role('button',name='Đặt lại thu phóng').click()
    assert await month.input_value()=='2025-12'
    # Pointer coordinates, selected-month field, cursor and details use one index.
    target=page.locator('.ex-line-chart svg rect[fill=transparent]')
    await target.scroll_into_view_if_needed()
    hit=await target.bounding_box()
    await page.mouse.click(hit['x']+hit['width']*.25,hit['y']+hit['height']*.5)
    assert await month.input_value()=='2024-07',await month.input_value()
    assert '07/2024' in await page.locator('.ex-month-details').inner_text()
    assert len(calls)==count
    await page.get_by_role('button',name='Đặt lại thu phóng').click()
    await page.get_by_role('tab',name='Thống kê & điều kiện',exact=True).click()
    await table_alignment(page)
    await page.get_by_role('tab',name='Theo năm',exact=True).click()
    await table_alignment(page)
    await page.get_by_role('tab',name='Thống kê & điều kiện',exact=True).click()
    await page.locator('.ex-data-table:visible [data-column=mean] button').focus()
    assert await page.get_by_role('tooltip').is_visible()
    await page.keyboard.press('Escape')
    assert await page.get_by_role('tooltip').count()==0
    # Keyboard local-tab navigation and state preservation.
    await page.get_by_role('tab',name='Trực quan hóa',exact=True).focus()
    await page.keyboard.press('End')
    assert await page.get_by_role('tab',name='Nguồn & phương pháp').get_attribute('aria-selected')=='true'
    assert 'test-publication' in await page.get_by_role('tabpanel').filter(visible=True).inner_text()
    await page.get_by_role('tab',name='Trực quan hóa',exact=True).click()
    assert await month.input_value()=='2025-12'
    # Draft changes leave applied data and export identity intact.
    await page.get_by_text('Điều kiện nâng cao',exact=False).click()
    await page.get_by_role('button',name='1 năm',exact=True).click()
    assert 'Bạn đang chỉnh cấu hình' in await page.locator('.ex-filter-summary').inner_text()
    await page.get_by_text('Xuất và chia sẻ',exact=True).click()
    async with page.expect_download() as dl:
        await page.get_by_role('button',name='Cấu hình JSON',exact=True).click()
    download=await dl.value
    config=json.loads(Path(await download.path()).read_text())
    assert config['query']==CONFIG
    assert config['metadata']['timezone']=='Asia/Ho_Chi_Minh'
    async with page.expect_download() as dl:
        await page.get_by_role('button',name='CSV toàn bộ',exact=False).click()
    download=await dl.value
    rows=list(csv.reader(io.StringIO(Path(await download.path()).read_text(encoding='utf-8-sig'))))
    assert json.loads(rows[0][1])==config['metadata']
    assert len(rows)==148
    expected=analysis(CONFIG,'series')['series'][0]['points'][1]['value']
    assert float(rows[5][5])==expected,'CSV preserves raw precision'
    await page.get_by_role('tab',name='Thống kê & điều kiện',exact=True).click()
    async with page.expect_download() as dl:
        await page.get_by_role('button',name='Xuất SVG chính').click()
    svg=Path(await (await dl.value).path()).read_text()
    assert '<metadata>' in svg and 'Asia/Ho_Chi_Minh' in svg
    # Full 8-province table including missing-only and long-number series.
    await load(page,'distribution',{**CONFIG,'locations':[str(i) for i in range(8)]})
    await page.get_by_role('tab',name='Thống kê & điều kiện',exact=True).click()
    await table_alignment(page)
    assert await page.locator('.ex-data-table:visible tbody tr').count()==8
    assert '1.234.567,891' in await page.locator('.ex-data-table:visible').inner_text()
    last=page.locator('.ex-data-table:visible tbody tr').last
    assert await last.locator('[data-column=mean]').inner_text()=='—'
    assert 'Chưa đủ' in await last.inner_text()
    await page.evaluate('window.scrollTo(0,0);document.activeElement?.blur()')
    await page.screenshot(path=str(out/'after-statistics-desktop.png'),full_page=True)
    await page.get_by_role('tab',name='Giá trị tháng',exact=True).click()
    assert '192 dòng' in await page.locator('.ex-pagination').inner_text()
    await page.get_by_role('button',name='Sau →',exact=True).click()
    assert 'Trang 2' in await page.locator('.ex-pagination').inner_text()
    await page.get_by_label('Sắp xếp').select_option('value')
    assert 'Trang 1' in await page.locator('.ex-pagination').inner_text()
    await table_alignment(page)
    await page.get_by_role('tab',name='Trực quan hóa',exact=True).click()
    await page.get_by_role('tab',name='Histogram & ngoài IQR',exact=True).click()
    assert await page.get_by_label('Số khoảng histogram').is_visible()
    await page.get_by_label('Số khoảng histogram').select_option('12')
    await page.get_by_text('Giá trị ngoài 1,5 × IQR (1)', exact=True).first.click()
    await geometry(page.get_by_role('region',name='Giá trị ngoài IQR',exact=False).first, measurements)
    # Regression for controlled province/master-detail selection.
    await load(page,'seasonality')
    await page.get_by_label('Tỉnh đang xem').select_option('1')
    assert await page.locator('.ex-season:visible').count()==1
    assert 'Thành phố Hồ Chí Minh' in await page.locator('.ex-season:visible h3').inner_text()
    await geometry(page.get_by_role('region',name='Bản đồ nhiệt mùa vụ · Thành phố Hồ Chí Minh'), measurements)
    await page.get_by_text('Phân bố và thống kê từng tháng',exact=True).filter(visible=True).click()
    await geometry(page.get_by_role('region',name='Thống kê mùa vụ · Thành phố Hồ Chí Minh'), measurements)
    await load(page,'correlation')
    await page.get_by_label('Tỉnh trên ma trận').select_option('1')
    assert 'Thành phố Hồ Chí Minh' in await page.locator('.ex-correlation-matrix caption').inner_text()
    assert 'Thành phố Hồ Chí Minh' in await page.locator('.ex-correlation-layout > div').last.inner_text()
    await page.get_by_label('Hệ số',exact=True).select_option('spearman')
    assert 'Spearman' in await page.locator('.ex-correlation-matrix caption').inner_text()
    await geometry(page.get_by_role('region',name='Ma trận tương quan'), measurements)
    await page.get_by_text('Bảng hệ số & điều kiện',exact=False).click()
    await geometry(page.get_by_role('region',name='Hệ số tương quan'), measurements)
    scatter = page.get_by_role('slider',name='Tra cứu điểm scatter')
    await scatter.focus()
    await page.keyboard.press('End')
    assert '2025-12' in await page.locator('.ex-chart-tooltip:visible').inner_text()
    await load(page,'availability')
    await geometry(page.get_by_role('region',name='Khả dụng theo tỉnh và tháng'), measurements)

async def states_and_permissions(browser,page):
    await page.set_viewport_size(dict(width=1440,height=900))
    await page.goto(BASE+'/expert/timeseries?'+urlencode({'config':json.dumps(CONFIG)}))
    await page.get_by_text('Sẵn sàng cho câu hỏi của bạn',exact=True).wait_for()
    attempts=0
    async def fail_once(route):
        nonlocal attempts
        attempts+=1
        if attempts==1:
            await asyncio.sleep(.35)
            await route.fulfill(status=503,json={'detail':'Test: published source temporarily unavailable'})
        else: await route.fallback()
    await page.route('**/api/expert/analysis*',fail_once)
    await page.get_by_role('button',name='Phân tích dữ liệu').click()
    await page.get_by_text('Đang truy vấn dữ liệu đã công bố và tính thống kê…',exact=True).wait_for()
    await page.get_by_role('alert').filter(has_text='Test: published source').wait_for()
    await page.get_by_role('button',name='Thử phân tích lại',exact=True).click()
    await page.get_by_text('KẾT QUẢ ĐÃ ÁP DỤNG',exact=True).wait_for()
    await page.unroute('**/api/expert/analysis*',fail_once)
    await load(page,'timeseries',{**CONFIG,'locations':['7'],'metrics':['pm25']})
    assert 'Không có giá trị hợp lệ' in await page.locator('.ex-line-chart').inner_text()
    assert 'Thiếu dữ liệu' in await page.locator('.ex-month-details').inner_text()
    assert await page.get_by_label('Tháng đang tra cứu',exact=True).is_visible()
    await page.get_by_role('link',name='Phân bố',exact=True).click()
    assert await page.get_by_role('link',name='Phân bố',exact=True).get_attribute('aria-current')=='page'
    assert json.loads(parse_qs(urlparse(page.url).query)['config'][0])['locations']==['7']
    # Timezone of the browser must never shift a calendar month key from the API.
    alternate=await browser.new_context(viewport=dict(width=1280,height=900),timezone_id='America/Los_Angeles')
    await setup(alternate);other=await alternate.new_page()
    await load(other,'timeseries')
    await other.get_by_label('Tháng đang tra cứu',exact=True).fill('2024-09')
    assert '09/2024' in await other.locator('.ex-selected-month').inner_text()
    assert 'Asia/Ho_Chi_Minh' in await other.locator('.ex-selected-month').inner_text()
    await other.get_by_label('Tháng đang tra cứu',exact=True).fill('2025-01')
    await other.get_by_role('button',name='Tháng trước',exact=True).focus()
    await other.keyboard.press('Enter')
    assert await other.get_by_label('Tháng đang tra cứu',exact=True).input_value()=='2024-12'
    await alternate.close()
    touch=await browser.new_context(viewport=dict(width=390,height=844),has_touch=True,is_mobile=True,timezone_id='Asia/Ho_Chi_Minh')
    await setup(touch);other=await touch.new_page();await load(other,'timeseries')
    await other.get_by_role('button',name='Tháng trước',exact=True).tap()
    assert await other.get_by_label('Tháng đang tra cứu',exact=True).input_value()=='2025-11'
    await no_overflow(other);await touch.close()
    denied=await browser.new_context()
    calls=await setup(denied,role='user');other=await denied.new_page()
    await other.goto(BASE+'/expert/timeseries')
    await other.get_by_role('heading',name='403 — Không có quyền truy cập',exact=True).wait_for()
    assert not calls
    await denied.close()
    anonymous=await browser.new_context();other=await anonymous.new_page()
    await other.goto(BASE+'/expert/timeseries');await other.wait_for_url('**/login')
    await anonymous.close()

async def browsing_smoke(page, measurements=None):
    scope=dict(source='waqi',series_id='test-series',method_version='test-provider-method',applicability_profile='station',compatibility_id='test-compatible')
    async def browsing_api(route):
        path=urlparse(route.request.url).path
        if not path.startswith('/api/'):
            await route.fallback();return
        if path=='/api/gold/provider/history/catalog':
            await route.fulfill(json=dict(published_timeline_id='test-provider-publication',segments=[dict(compatibility_id='test-compatible',method_version='test-provider-method',start='2025-01-01',end='2026-01-01',series=[dict(source_system='waqi',series_id='test-series',applicability_profile='station')])]))
        elif path=='/api/gold/provider/history':
            await route.fulfill(json=dict(published_timeline_id='test-provider-publication',published_release_ids=['test-provider-release'],missing_scopes=[],next_cursor=None,rows=[dict(series_id='test-series',location_id='test-station',source='waqi',pollutant='pm25',provider_aqi=0,sub_index=None,provider_aqi_scheme='provider',hour_start_utc='2025-09-01T00:00:00Z',observation_time='2025-09-01T00:00:00Z')]))
        elif path=='/api/live/locations/test-point':
            await route.fulfill(json=dict(id='test-point',source='api_ninjas',display_name='Điểm đại diện test',latitude=21,longitude=105,province_name='Hà Nội',overall_aqi=42,aqi_scheme='provider',observed_at_utc='2025-09-01T00:00:00Z',collected_at_utc='2025-09-01T00:02:00Z',freshness=dict(status='fresh',basis='observed_at'),measurements=[dict(pollutant='pm25',aqi=0,concentration_native=None,native_unit='µg/m³',concentration_standard=None,standard_unit=None)]))
        elif path=='/api/live/locations':
            await route.fulfill(json=dict(generated_at_utc='2025-09-01T00:00:00Z',locations=[],total=0,limit=1000,offset=0,providers=[]))
        elif path.startswith('/api/expert/'):
            await route.fallback()
        else: await route.fulfill(status=503,json=dict(detail='Test source unavailable'))
    await page.route('**/api/**',browsing_api)
    for width in [1440,390]:
        await page.set_viewport_size(dict(width=width,height=900 if width==1440 else 844))
        await page.goto(BASE+'/expert')
        await page.get_by_text('Độ phủ bản xem trước',exact=True).wait_for()
        await page.locator('.ex-line-chart').wait_for();await no_overflow(page)
        await page.goto(BASE+'/expert/station?live_source=api_ninjas&location_id=test-point')
        await page.get_by_role('table').wait_for();await no_overflow(page);await table_alignment(page)
        assert 'không phải quan trắc trạm' in await page.locator('.ex-analysis').inner_text()
        assert await page.locator('[data-column=concentration] + [data-column=unit]').count()>0
        await page.goto(BASE+'/expert/history?'+urlencode(dict(history_view='provider',provider_scope=json.dumps(scope,separators=(',',':')))))
        provider = page.get_by_role('region', name='Lịch sử AQI nhà cung cấp')
        await provider.wait_for();await no_overflow(page)
        if measurements is not None:
            await geometry(provider, measurements)
        assert await page.get_by_role('region',name='Lịch sử AQI nhà cung cấp').locator('tbody td[data-align=right]').first.inner_text()=='0'
        assert await page.get_by_role('region',name='Lịch sử AQI nhà cung cấp').locator('tbody td[data-align=right]').last.inner_text()=='—'
        await page.goto(BASE+'/expert/live')
        await page.get_by_role('heading',name='Theo dõi không khí trực tiếp',exact=True).wait_for()
        await no_overflow(page)
        # Published-data unavailable states still permit navigation and stay contained.
        await page.goto(BASE+'/expert/province/01')
        await page.get_by_role('alert').wait_for();await no_overflow(page)
        await page.goto(BASE+'/expert/station?live_source=waqi')
        await page.locator('.ex-detail-page').wait_for();await no_overflow(page)
    await page.unroute('**/api/**',browsing_api)

async def main():
    baseline='--baseline' in sys.argv
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser=await p.chromium.launch(executable_path=str(next((Path.home()/'.cache/ms-playwright').glob('chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell'))))
        context=await browser.new_context(viewport=dict(width=1440,height=900),timezone_id='Asia/Ho_Chi_Minh',locale='vi-VN')
        calls=await setup(context);page=await context.new_page();page.set_default_timeout(10000)
        errors=[];measurements=[];page.on('pageerror',lambda e:errors.append(str(e)))
        if '--smoke' in sys.argv:
            try: await browsing_smoke(page)
            except Exception:
                print(await page.locator('body').inner_text(),flush=True);print(errors,flush=True);raise
            await browser.close();return
        if '--states' in sys.argv:
            await states_and_permissions(browser,page)
            assert not errors,errors
            print('States, permissions, timezone, keyboard and touch regression passed.')
            await browser.close();return
        if '--matrices' in sys.argv:
            for width in [1920,1440,1366,1280,1024,768,390,360]:
                await page.set_viewport_size(dict(width=width,height=900))
                for module in ['seasonality','availability']:
                    await load(page,module);await no_overflow(page)
                    name='Khả dụng theo tỉnh và tháng' if module=='availability' else 'Bản đồ nhiệt mùa vụ · Hà Nội'
                    region=page.get_by_role('region',name=name,exact=True)
                    assert await region.get_attribute('tabindex')=='0'
                    if module=='availability':
                        align=await region.evaluate("e=>[getComputedStyle(e.querySelector('thead [data-align=right]')).textAlign,getComputedStyle(e.querySelector('tbody [data-align=right]')).textAlign]")
                        assert align[0] == align[1] and align[0] in ('right', 'end'), align
                    if await region.evaluate('e=>e.scrollWidth>e.clientWidth'):
                        await region.focus();await page.keyboard.press('ArrowRight');await page.wait_for_timeout(150)
                        assert await region.evaluate('e=>e.scrollLeft')>0
            assert not errors,errors
            print('Heatmap alignment and keyboard scrolling passed at all 8 widths.')
            await browser.close();return
        if '--interactions' in sys.argv:
            await regressions(page,calls,OUT,measurements)
            assert not errors,errors
            print('Interaction regression passed, including pointer month lookup and export.')
            await browser.close();return
        report={}
        for module in ['timeseries','distribution','seasonality','correlation','spatial','availability']:
            await load(page,module)
            report[module]=await page.evaluate('({height:document.documentElement.scrollHeight,width:document.documentElement.scrollWidth,viewport:innerWidth})')
            await page.screenshot(path=str(OUT/f'{"before" if baseline else "after"}-{module}-desktop.png'),animations='disabled')
        (OUT/f'{"before" if baseline else "after"}-measurements.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
        if not baseline:
            await regressions(page,calls,OUT,measurements)
            responsive=[]
            for width in [1920,1440,1366,1280,1024,768,390,360]:
                await page.set_viewport_size(dict(width=width,height=900 if width>768 else 844))
                for module in ['timeseries','distribution','seasonality','correlation','spatial','availability']:
                    await load(page,module)
                    await no_overflow(page)
                    await page.get_by_role('tab',name='Thống kê & điều kiện',exact=True).click()
                    await no_overflow(page);geometry_error=await table_alignment(page)
                    for tab in ['Theo năm','Giá trị tháng','Nguồn & phương pháp']:
                        await page.get_by_role('tab',name=tab,exact=True).click();await no_overflow(page)
                    await page.get_by_role('tab',name='Trực quan hóa',exact=True).click()
                    if width==390:
                        if module == 'timeseries':
                            await page.get_by_label('Tháng đang tra cứu',exact=True).fill('2024-09')
                        await page.evaluate('window.scrollTo(0,0);document.activeElement?.blur()')
                        await page.screenshot(path=str(OUT/f'after-{module}-mobile.png'),animations='disabled')
                        if module == 'timeseries':
                            await page.get_by_role('tab',name='Thống kê & điều kiện',exact=True).click()
                            await page.evaluate('window.scrollTo(0,0);document.activeElement?.blur()')
                            await page.screenshot(path=str(OUT/'after-statistics-mobile.png'),full_page=True)
                    responsive.append(dict(width=width,module=module,overflow=False,alignment=True,max_alignment_error_px=geometry_error))
                print(f'Responsive analysis routes passed: {width}px',flush=True)
                await page.goto(BASE+'/expert/standards')
                await page.get_by_role('region',name='Bảng giới hạn QCVN').get_by_role('cell',name='50',exact=True).wait_for()
                await no_overflow(page)
                await page.get_by_text('Chưa đủ dữ liệu nồng độ phù hợp để đánh giá vượt ngưỡng QCVN.').wait_for()
                if width<=768:
                    await page.get_by_role('button',name='Mở menu chuyên gia').click()
                    assert await page.get_by_role('dialog',name='Điều hướng chuyên gia').is_visible()
                    await page.keyboard.press('Escape')
                    assert await page.get_by_role('button',name='Mở menu chuyên gia').evaluate('(e)=>e===document.activeElement')
                else:
                    await page.get_by_role('button',name='Thu gọn thanh điều hướng').click()
                    assert await page.locator('.ex-workspace').get_attribute('data-collapsed')=='true'
                    await no_overflow(page)
                    await page.get_by_role('button',name='Mở rộng thanh điều hướng').click()
            (OUT/'responsive-results.json').write_text(json.dumps(responsive,indent=2))
            await states_and_permissions(browser,page)
            await browsing_smoke(page, measurements)
            assert not errors,errors
            (OUT/'specialized-table-geometry.json').write_text(json.dumps(measurements,ensure_ascii=False,indent=2) + '\n')
        print(json.dumps(dict(measurements=report,responsive_checks=len(responsive) if not baseline else 0,page_errors=errors)))
        await browser.close()

if __name__=='__main__': asyncio.run(main())
