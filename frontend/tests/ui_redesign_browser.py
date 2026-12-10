"""Public integration and protected-workspace browser regression.

Run with the local API and Vite. Authentication and protected datasets are
isolated Playwright routes; the public monitoring and CAMS reads use local services.
"""
import asyncio
import csv
import io
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from expert_workspace_browser import async_playwright, setup, no_overflow
from table_geometry import geometry

BASE = os.environ.get('UI_TEST_URL', 'http://127.0.0.1:5173')
OUT = Path(os.environ.get('UI_TEST_ARTIFACTS', '/tmp/tlcn-ui-redesign'))
WIDTHS = [1920, 1440, 1366, 1280, 1024, 768, 390, 360]
LONG_NAME = 'Thành phố Hồ Chí Minh · Trạm quan trắc môi trường khu vực phía Nam'
THRESHOLDS = [
    dict(pollutant='o3', period=period, limit=limit, unit='µg/m³', effective_start='2023-09-12', effective_end=None, source='https://example.test/regulation')
    for period, limit in [('8h', 120), ('24h', 100)]
]


async def screenshot(page, name, width):
    await page.evaluate('document.fonts.ready')
    await page.evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
    await page.evaluate('window.scrollTo(0,0); document.activeElement?.blur()')
    await page.screenshot(path=str(OUT / f'after-{name}-{width}.png'), animations='disabled')


async def public(page, measured):
    private_calls = []
    page.on('request', lambda request: private_calls.append(request.url) if '/api/admin/' in request.url or '/api/expert/' in request.url else None)
    await page.goto(BASE + '/?mode=historical&source=cams')
    await page.get_by_role('heading', name='Chất lượng không khí hôm nay').wait_for()
    await page.locator('.live-marker, .live-province-shape').first.wait_for()
    assert 'mode=' not in page.url and 'source=' not in page.url
    for width in WIDTHS:
        await page.set_viewport_size(dict(width=width, height=900 if width >= 768 else 844))
        await no_overflow(page)
        await page.wait_for_function("document.querySelector('.live-map')?.clientHeight >= 250")
        if width in [1440, 390]:
            await screenshot(page, 'map', width)
    await page.set_viewport_size(dict(width=1440, height=900))
    assert await page.evaluate("document.fonts.check('600 14px Inter', 'Tiếng Việt Đắk Lắk')")

    await page.get_by_role('button', name='Bộ lọc', exact=True).click()
    await page.get_by_label('Nguồn', exact=True).select_option('waqi')
    assert parse_qs(urlparse(page.url).query)['live_source'] == ['waqi']
    await page.get_by_label('Tìm địa điểm').fill('zz-test-no-location')
    await page.get_by_role('heading', name='Không có địa điểm phù hợp').wait_for()
    await page.get_by_role('button', name='Đặt lại bộ lọc').click()
    await page.get_by_role('button', name='Bộ lọc', exact=True).click()

    expand = page.get_by_role('button', name='Mở bản đồ toàn màn hình')
    await expand.click()
    fullscreen = page.get_by_role('dialog', name='Bản đồ Stream toàn màn hình')
    await fullscreen.wait_for()
    await fullscreen.get_by_role('button', name='Địa điểm', exact=True).click()
    drawer = fullscreen.get_by_role('region', name='Cửa sổ thông tin địa điểm')
    await drawer.wait_for()
    await page.keyboard.press('Escape')
    await drawer.wait_for(state='hidden')
    await page.keyboard.press('Escape')
    await fullscreen.wait_for(state='hidden')
    assert await expand.evaluate('element => element === document.activeElement')
    await no_overflow(page)
    await page.get_by_label('Tỉnh / Thành phố', exact=True).select_option('01')
    assert parse_qs(urlparse(page.url).query)['live_province'] == ['01']
    await page.get_by_label('Tỉnh / Thành phố', exact=True).select_option('')
    assert 'live_province' not in page.url
    map_region = page.get_by_role('region', name='Bản đồ địa điểm quan trắc')
    project_before = await map_region.locator('.live-province-shape').first.get_attribute('d')
    await map_region.get_by_role('button', name='Phóng to', exact=True).click()
    await page.wait_for_function('(before) => document.querySelector(".live-province-shape")?.getAttribute("d") !== before', arg=project_before)
    province = map_region.locator('.live-province-shape[role=button]').first
    await province.focus()
    await page.keyboard.press('Enter')
    await page.wait_for_function('new URLSearchParams(location.search).has("live_province")')
    await page.get_by_label('Tỉnh / Thành phố', exact=True).select_option('')
    await page.keyboard.press('Escape')
    palette = await map_region.get_by_label('Thang màu AQI chung').locator('i').evaluate_all(
        '(swatches) => swatches.map(s => getComputedStyle(s).backgroundColor)')
    assert palette == ['rgb(0, 228, 0)', 'rgb(255, 255, 0)', 'rgb(255, 126, 0)', 'rgb(255, 0, 0)', 'rgb(143, 63, 151)', 'rgb(126, 0, 35)'], palette

    # The local WAQI and API Ninjas readers expose different native quantities.
    for source, expected_columns in [('waqi', 2), ('api_ninjas', 3)]:
        await page.get_by_role('button', name='Bộ lọc', exact=True).click()
        await page.get_by_label('Nguồn', exact=True).select_option(source)
        await page.get_by_role('button', name='Bộ lọc', exact=True).click()
        await page.locator('.live-location-row:visible').first.click()
        pollutants = page.get_by_role('region', name='Bảng chất ô nhiễm')
        await pollutants.wait_for()
        assert await pollutants.get_by_role('columnheader').count() == expected_columns
        await page.get_by_role('heading', name='Đánh giá chất lượng không khí').wait_for()
        if source == 'waqi':
            history_link = page.get_by_role('link', name='Xem lịch sử đầy đủ của trạm', exact=False)
            assert (await history_link.get_attribute('href')).startswith('/station?')
        else:
            history_link = page.get_by_role('link', name='Xem lịch sử của tỉnh', exact=False)
            assert (await history_link.get_attribute('href')).startswith('/province/')
        await geometry(pollutants, measured)
        if source == 'waqi':
            await screenshot(page, 'map-selected', 1440)
        await page.set_viewport_size(dict(width=390,height=844))
        await no_overflow(page)
        await geometry(pollutants, measured)
        await page.set_viewport_size(dict(width=1440,height=900))
        await page.get_by_role('button', name='Danh sách địa điểm', exact=False).click()

    assert not private_calls, private_calls
    for path in ['/province/01', '/station', '/login']:
        await page.goto(BASE + path)
        await page.get_by_role('heading', level=1).wait_for()
        await no_overflow(page)
        name = 'province' if path.startswith('/province') else path[1:]
        await screenshot(page, name, 1440)
        await page.set_viewport_size(dict(width=390, height=844))
        await no_overflow(page)
        await screenshot(page, name, 390)
        await page.set_viewport_size(dict(width=1440, height=900))
    for path in ['/admin', '/expert', '/admin/exceedances/qcvn']:
        await page.goto(BASE + path)
        await page.wait_for_url('**/login')
    for path in ['/api/admin/dashboard', '/api/expert/catalog', '/api/exceedances/qcvn/catalog']:
        response = await page.request.get(BASE + path)
        assert response.status in [401, 403], (path, response.status)


async def fixtures(context, published):
    await setup(context, 'admin')
    requested = []
    rank_default = dict(year=2024, coverage=1, valid_samples=365, expected_samples=365,
                        previous_year_pm25=10, who_level='IT-3', eligible=True, reasons=[])
    rank_rows = [
        dict(rank_default, province_code='79', province_name=LONG_NAME, rank=1, annual_pm25=21.296, delta=11.296, delta_percent=112.96),
        dict(rank_default, province_code='01', province_name='Hà Nội', rank=2, annual_pm25=0, delta=-10, delta_percent=-100),
        dict(rank_default, province_code='48', province_name='Đà Nẵng', rank=None, annual_pm25=None, delta=None, delta_percent=None,
             eligible=False, valid_samples=0, coverage=0, reasons=['no_data']),
    ]
    emission_rows = [
        dict(source_id=str(500 + index), sector='power', subsector='electricity-generation', quantity=value, unit='tonnes',
             period_status='actual' if index < 2 else 'partial', latitude=10.78, longitude=106.69,
             province_code='79', province_name=LONG_NAME, province_status='assigned', boundary_version='fixture')
        for index, value in enumerate([1234567.89123, 0, -15.475])
    ]
    stamp = '2024-12-27T00:00:00Z'
    end = '2024-12-28T00:00:00Z'
    peak = dict(location_id='79', location_name=LONG_NAME, concentration='123.456', limit='100.0', amount='23.456',
                percentage='23.456', start=stamp, end=end)

    async def protected(route):
        path = urlparse(route.request.url).path
        params = parse_qs(urlparse(route.request.url).query)
        if path.startswith(('/api/admin/', '/api/exceedances/', '/api/chatbot/')):
            requested.append((path, params))
        if path == '/api/admin/dashboard':
            await route.fulfill(json={**published, 'metadata': {**published['metadata'], 'observationEnd': '2024-12-31T23:00:00+07:00'}, 'annualProvinceSummaries': [
                dict(provinceCode='79', provinceName=LONG_NAME, year=2024, exceedanceDays=0),
            ]})
        elif path == '/api/admin/priorities':
            await route.fulfill(json=dict(year=2024, years=[2024], rows=rank_rows, source='cams', timeline_id='fixture',
                compatibility_id='fixture', release_ids=[], aggregation_method='fixture', quality_policy='fixture', limitations='Dữ liệu kiểm thử.'))
        elif path == '/api/admin/emissions/catalog':
            await route.fulfill(json=dict(release_id='fixture', sectors=['power'],
                periods=[dict(pollutant='co2', period_type=grain, year=2024, periods=12 if grain == 'month' else 1, partial_periods=0) for grain in ['month', 'year']],
                source_options=[dict(pollutant='co2', year=2024, source_type=kind, records=28) for kind in ['point-source', 'gadm-aggregation']]))
        elif path == '/api/admin/emissions/overview':
            await route.fulfill(json=dict(release_id='fixture', pollutant='co2', period_type=params['period_type'][0],
                year=2024, unit='tonnes', total=695004.54, previous_total=682900.4, change_percent=1.77, periods=12, expected_periods=12, partial=False,
                sectors=[dict(sector='power', quantity=43209.51, periods=12)],
                trend=[dict(period=f'2024-{month:02}', quantity=(month * 13788) % 47394 + 28400, partial=False) for month in range(1,13)],
                subsectors=[dict(subsector='electricity-generation', quantity=43209.51, periods=12)]))
        elif path == '/api/admin/emissions/sources':
            page = int(params['page'][0])
            records = 0 if 'search' in params else 28
            rows = [] if records == 0 else [dict(emission_rows[index % 3], source_id=str(500 + page * 25 + index)) for index in range(3 if page else 25)]
            await route.fulfill(json=dict(release_id='fixture', pollutant='co2', year=2024,
                source_type=params['source_type'][0], unit='tonnes', records=records, maximum=1234567.89123,
                partial_records=1, page=page, page_size=25, rows=rows))
        elif path == '/api/exceedances/qcvn/catalog':
            await route.fulfill(json=dict(timeline='fixture', start='2024-01-01', end='2024-12-31',
                locations=[dict(code='79', name=LONG_NAME)], thresholds=THRESHOLDS, pollutants=['o3']))
        elif path == '/api/exceedances/qcvn':
            period = params['period'][0]
            await route.fulfill(json=dict(period=period, data_basis='cams_assumed', limits=[THRESHOLDS[0 if period == '8h' else 1]],
                evaluated=238, exceeded=8, days_with_exceedance=2, episode_count=7, page_size=3,
                peak=peak, timeline=[dict(date=f'2024-12-{day}', evaluated=34, exceeded=day % 4) for day in range(25,32)],
                areas=[dict(code='79', name=LONG_NAME, evaluated=7, exceeded=2)],
                episodes=[dict(location=LONG_NAME, start=stamp, end=end, windows=2, peak=peak)]))
        elif path == '/api/exceedances/standards':
            await route.fulfill(json=dict(regulation='QCVN 05:2023/BTNMT', version='fixture', thresholds=THRESHOLDS))
        elif path == '/api/exceedances/summary':
            await route.fulfill(json=dict(candidate_count=2, eligible_count=0, eligible_percentage=0, exceeding_locations=None,
                exceeding_windows=None, exceeding_days=None, total=2, scope='fixture', reasons={'quality_failure':2},
                publication_id=None, message='Bản ghi kiểm thử từ nguồn.', candidates=[
                    dict(location_id=f'fixture-{index}', location_name=LONG_NAME, province_code='79', source='api_ninjas', pollutant='pm25',
                         value=value, native_unit='µg/m³', observed_at=None, collected_at=stamp, measurement_type='concentration',
                         averaging_basis='snapshot', reasons=['quality_failure'], publication_id=None)
                    for index, value in enumerate([0, None])
                ]))
        elif path == '/api/chatbot/chat':
            assert route.request.post_data_json['context']['path'] == '/admin/operations'
            await route.fulfill(json=dict(message='| Nguồn | Trạng thái |\n| --- | --- |\n| WAQI | Đang phục vụ |'))
        else:
            await route.fallback()

    await context.route('**/api/**', protected)
    return requested


async def admin(page, requested, measured):
    await page.goto(BASE + '/admin?mode=historical&resolution=yearly&start=2024-01-01&end=2024-12-31')
    await page.get_by_role('heading', name='Chất lượng không khí lịch sử').wait_for()
    await page.get_by_role('tab', name='Chất lượng dữ liệu', exact=True).click()
    await page.get_by_text('Nguồn và chất lượng các chỉ số', exact=False).click()
    await geometry(page.get_by_role('region', name='Đơn vị và chất lượng chỉ số'), measured)
    await page.get_by_role('group', name='Xem dữ liệu theo').get_by_role('button',name='Tháng',exact=True).click()
    await page.get_by_role('button', name='Chọn khoảng thời gian', exact=True).click()
    period_dialog = page.get_by_role('dialog', name='Chọn khoảng thời gian')
    await period_dialog.get_by_role('button', name='Chọn nhanh khoảng thời gian').click()
    await period_dialog.get_by_role('button', name='Năm gần nhất').click()
    await period_dialog.get_by_role('button', name='Áp dụng', exact=True).click()
    await page.get_by_role('tab', name='Ngưỡng chất lượng không khí', exact=True).click()
    await geometry(page.get_by_role('region', name='Số ngày vượt ngưỡng do nguồn cung cấp'), measured)
    await page.get_by_role('tab', name='Tỉnh, thành phố', exact=True).click()
    ranked = page.get_by_role('region', name='Xếp hạng tỉnh theo PM2.5')
    await geometry(ranked, measured)
    assert '-10' in await ranked.inner_text() and '0' in await ranked.inner_text()
    await page.get_by_text('Chưa đủ điều kiện (1 tỉnh)', exact=True).click()
    await geometry(page.get_by_role('region', name='Tỉnh chưa đủ điều kiện'), measured)
    await screenshot(page, 'admin', 1440)
    await page.get_by_role('button', name='Theo dõi trực tiếp', exact=True).click()
    assert parse_qs(urlparse(page.url).query)['mode'] == ['live']
    await page.get_by_label('Nguồn', exact=True).select_option('waqi')
    await page.get_by_role('button', name='Phân tích lịch sử', exact=True).click()
    await page.get_by_role('heading', name='Chất lượng không khí lịch sử').wait_for()
    await ranked.wait_for()
    await page.get_by_role('button', name='Theo dõi trực tiếp', exact=True).click()
    assert await page.get_by_label('Nguồn', exact=True).input_value() == 'waqi'

    nav = page.get_by_role('navigation', name='Khu vực quản trị')
    await nav.get_by_role('link', name='Vận hành nguồn').click()
    await page.get_by_role('heading', name='Giám sát vận hành').wait_for()
    await page.locator('.live-location-row:visible').first.wait_for()
    await geometry(page.get_by_role('region', name='Địa điểm và chẩn đoán vị trí'), measured)
    assert await nav.get_by_role('link', name='Vận hành nguồn').get_attribute('aria-current') == 'page'
    await screenshot(page, 'operations', 1440)
    await page.get_by_role('button', name='Trợ lý AI').click()
    await page.get_by_role('textbox', name='Tin nhắn').fill('Kiểm tra nguồn')
    await page.get_by_role('button', name='Gửi').click()
    await geometry(page.get_by_role('region', name='Bảng trong câu trả lời'), measured)
    await page.keyboard.press('Escape')
    await page.get_by_role('region', name='Trợ lý chất lượng không khí').wait_for(state='hidden')
    assert await page.get_by_role('button', name='Trợ lý AI').evaluate('button => button === document.activeElement')

    await nav.get_by_role('link', name='Phát thải').click()
    await page.get_by_role('heading', name='Phân tích phát thải').wait_for()
    await page.get_by_role('heading', name='Cơ cấu phát thải', exact=False).wait_for()
    await screenshot(page, 'emissions', 1440)
    await page.get_by_role('tab', name='Nguồn phát thải').click()
    sources = page.get_by_role('region', name='Bảng nguồn phát thải')
    await geometry(sources, measured)
    await page.set_viewport_size(dict(width=390, height=844))
    await geometry(sources, measured)
    await page.set_viewport_size(dict(width=1440, height=900))
    assert '1.234.567' in await sources.inner_text()
    async with page.expect_download() as download:
        await page.get_by_role('button', name='Xuất CSV').click()
    contents = Path(await (await download.value).path()).read_text(encoding='utf-8-sig')
    rows = list(csv.DictReader(io.StringIO(contents)))
    assert len(rows) == 25 and float(rows[0]['Giá trị']) == 1234567.89123
    await page.get_by_role('button', name='Trang sau').click()
    await sources.get_by_role('row').nth(3).wait_for()
    assert await sources.get_by_role('row').count() == 4
    await page.get_by_label('Tìm mã nguồn').fill('empty')
    await page.get_by_role('button', name='Tìm', exact=True).click()
    await page.get_by_text('Không có nguồn phù hợp.', exact=False).wait_for()

    await nav.get_by_role('link', name='Vượt ngưỡng', exact=True).click()
    episodes = page.get_by_role('region', name='Bảng các đợt vượt ngưỡng')
    await geometry(episodes, measured)
    await screenshot(page, 'exceedances', 1440)
    assert await episodes.get_by_role('columnheader').count() == 7
    await page.get_by_label('Kỳ trung bình').select_option('8h')
    await page.get_by_role('button', name='Áp dụng', exact=True).click()
    await episodes.get_by_role('columnheader', name='Số ngày', exact=True).wait_for(state='detached')
    await episodes.get_by_role('columnheader', name='Kết thúc', exact=True).wait_for()
    await geometry(episodes, measured)
    assert await episodes.get_by_role('columnheader').count() == 6
    await page.set_viewport_size(dict(width=390, height=844))
    await geometry(episodes, measured)
    await page.set_viewport_size(dict(width=1440, height=900))

    await nav.get_by_role('link', name='Quy chuẩn QCVN').click()
    rules = page.get_by_role('region', name='Bảng giới hạn QCVN')
    await geometry(rules, measured)
    await geometry(page.get_by_role('region', name='Bằng chứng nồng độ'), measured)
    await screenshot(page, 'qcvn', 1440)
    await page.get_by_role('searchbox').fill('không tồn tại')
    await rules.get_by_text('Không có ngưỡng khớp tìm kiếm.').wait_for()
    await geometry(rules, measured)

    for width in WIDTHS:
        await page.set_viewport_size(dict(width=width, height=900 if width >= 768 else 844))
        for path in ['/admin', '/admin/operations', '/admin/emissions', '/admin/exceedances', '/admin/exceedances/qcvn']:
            await nav.locator(f'a[href="{path}"]').click()
            await no_overflow(page)
            if width == 390:
                await screenshot(page, 'admin' if path == '/admin' else path.split('/')[-1], 390)
        print(f'Admin responsive navigation: {width}px', flush=True)
    assert any(path.endswith('/sources') and values.get('search') == ['empty'] for path, values in requested)


async def historical(page, measured):
    await page.set_viewport_size(dict(width=1440, height=900))
    await page.goto(BASE + '/expert/history?resolution=monthly&source=cams&metric=pm25&start=2024-01-01&end=2024-12-31')
    await page.get_by_role('heading', name='Tra cứu dữ liệu lịch sử').wait_for()
    await screenshot(page, 'history', 1440)
    await page.get_by_text('Chi tiết quan sát và xuất CSV', exact=True).click()
    observation = page.get_by_role('region', name='Chi tiết dữ liệu theo tỉnh, thành phố')
    await geometry(observation, measured)
    await page.set_viewport_size(dict(width=390, height=844))
    await no_overflow(page)
    await geometry(observation, measured)
    await screenshot(page, 'history', 390)


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    measured = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=os.environ.get('UI_TEST_CHROME', '/usr/bin/google-chrome'))
        context = await browser.new_context(viewport=dict(width=1440, height=900), timezone_id='Asia/Ho_Chi_Minh', locale='vi-VN')
        page = await context.new_page()
        page.set_default_timeout(12000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        await public(page, measured)
        print('Public data, conditional tables, fullscreen and anonymous authorization passed.', flush=True)
        response = await page.request.get(BASE + '/api/dashboard?resolution=monthly&start=2024-01-01&end=2024-12-31')
        assert response.ok, await response.text()
        published = await response.json()
        assert published['provinceSnapshots'] and published['dashboardTrendRecords']
        await context.close()

        expert_context = await browser.new_context()
        await setup(expert_context, 'expert')
        denied = await expert_context.new_page()
        private_calls = []
        denied.on('request', lambda request: private_calls.append(request.url) if '/api/admin/' in request.url else None)
        await denied.goto(BASE + '/admin/operations')
        await denied.get_by_role('heading', name='403 — Không có quyền truy cập').wait_for()
        assert not private_calls, private_calls
        await expert_context.close()

        context = await browser.new_context(viewport=dict(width=1440, height=900), timezone_id='Asia/Ho_Chi_Minh', locale='vi-VN')
        requested = await fixtures(context, published)
        page = await context.new_page()
        page.set_default_timeout(12000)
        page.on('pageerror', lambda error: errors.append(str(error)))
        await admin(page, requested, measured)
        await historical(page, measured)
        assert not errors, errors
        report = dict(widths=WIDTHS, measurements=measured, page_errors=errors)
        (OUT / 'table-geometry.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        await browser.close()
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    asyncio.run(main())
