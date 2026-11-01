"""Compact multi-pollutant dashboard reads over bounded, snapshot-pinned pages."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json
from app.repositories.gold.history_pages import window
from app.repositories.gold.serving import instant

MAX_ROWS = 150000  # The previous six-pollutant limit was 25000 rows per pollutant.


def read_dashboard_history(history, context, resolution, lower, upper, selection):
    lower, upper = instant(lower), instant(upper)
    segments, _, _, _ = history.select(context, lower, upper, **selection)
    pages = []
    page = 0
    while True:
        pages.append(page)
        if resolution != 'hourly' and context.get('_daily_serving_snapshot'):
            break
        _, _, _, following = window(segments, resolution, lower, upper, page)
        if following is None:
            break
        page = following

    def read_page(page):
        cursor = None
        rows = []
        while True:
            result = history.air_quality(resolution, lower, upper, pollutant=None,
                context=context, timeline_id=context['timeline_id'], limit=25000,
                cursor=cursor, _dashboard=True, _page=page, **selection)
            rows.extend(result['rows'])
            if len(rows) > MAX_ROWS:
                raise ValueError('Dashboard scope exceeds rendering limit; use paginated Gold history API')
            cursor = result['next_cursor']
            if not cursor or json.loads(base64.urlsafe_b64decode(cursor))['page'] != page:
                return result, rows

    rows = []
    # At most three independent Trino statements; every read uses the same context.
    with ThreadPoolExecutor(max_workers=min(3, len(pages))) as pool:
        for result, page_rows in pool.map(read_page, pages):
            rows.extend(page_rows)
            if len(rows) > MAX_ROWS:
                raise ValueError('Dashboard scope exceeds rendering limit; use paginated Gold history API')
    result['rows'] = rows
    result['next_cursor'] = None
    return result
