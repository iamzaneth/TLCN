"""Live data and operational diagnostics."""
import math
from hashlib import sha256
from time import monotonic
import asyncio
import json
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from app.api.auth import require_admin
from app.repositories.live import LiveUnavailable
from app.schemas.live import Freshness, LiveDetail, LiveLocations, LiveStatus, LiveSummary, ProviderState, Source

router = APIRouter(tags=['live'])


def service(request: Request, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    return request.app.state.live_service


@router.get('/live/status', response_model=LiveStatus)
def status(request: Request, response: Response):
    live = service(request, response)
    try:
        *_, realtime = live.snapshot()
        return LiveStatus(configuration=live.settings.live_configuration(), cache=live.cache.diagnostics(), available=True, realtime_configured=realtime, checked_at_utc=datetime.now(timezone.utc),
                          message='Hourly provider snapshots; freshness is reported per location.')
    except LiveUnavailable as exc:
        response.status_code = 503
        return LiveStatus(configuration=live.settings.live_configuration(), cache=live.cache.diagnostics(), error_code=exc.code, available=False, realtime_configured=False, checked_at_utc=datetime.now(timezone.utc),
                          message='Supabase Live is unavailable. Historical Analysis is independently available.')


@router.get('/live/locations', response_model=LiveLocations)
def locations(request: Request, response: Response, source: Source | None = None, province_code: str | None = None,
              bbox: str | None = None, freshness_status: Freshness | None = None,
              spatial_representation: Literal['station', 'city_proxy'] | None = None,
              limit: Annotated[int, Query(ge=1, le=1000)] = 500, offset: Annotated[int, Query(ge=0, le=2000)] = 0,
              refresh: bool = False):
    live = service(request, response)
    bounds = None
    if bbox:
        try:
            bounds = tuple(float(x) for x in bbox.split(','))
            assert len(bounds) == 4 and all(math.isfinite(x) for x in bounds)
            west, south, east, north = bounds
            assert -180 <= west < east <= 180 and -90 <= south < north <= 90
        except (ValueError, AssertionError):
            raise HTTPException(422, 'bbox must be west,south,east,north in EPSG:4326') from None
    if refresh:
        live.refresh()
    snapshot = live.snapshot(wait_seconds=0.05,allow_loading=True)
    rows = live.locations(source, province_code, bounds, freshness_status, spatial_representation, snapshot=snapshot)
    summary = live.summary(snapshot=snapshot)
    cache = snapshot.cache
    # Stable measurements and freshness transitions drive the validator. Volatile
    # refresh/age diagnostics travel in a header, also on a 304, so clients can
    # reconcile loading without repeatedly downloading identical measurements.
    token = repr(([(s,c['generation'],c['error_code']) for s,c in cache.items()],
        [(r.id,r.freshness.status) for r in rows],summary.model_dump(exclude={'cache','generated_at_utc','diagnostics'}),
        source,province_code,bounds,freshness_status,spatial_representation,offset,limit))
    etag = 'W/"' + sha256(token.encode()).hexdigest() + '"'
    response.headers['ETag'] = etag
    response.headers['Cache-Control'] = 'private, no-cache'
    response.headers['X-Live-Cache'] = json.dumps(cache,separators=(',',':'))
    validators=[v.strip().removeprefix('W/') for v in request.headers.get('if-none-match','').split(',')]
    if '*' in validators or etag.removeprefix('W/') in validators:
        return Response(status_code=304,headers=dict(response.headers))
    return LiveLocations(cache=cache, summary=summary, generated_at_utc=datetime.now(timezone.utc), locations=rows[offset:offset + limit], providers=[ProviderState(source=p.source, status=p.serving_status, issues=p.verification_issues, latest_run_status=p.latest_run_status) for p in summary.providers], total=len(rows), limit=limit, offset=offset)


@router.get('/live/locations/{identifier}', response_model=LiveDetail)
def detail(identifier: str, request: Request, response: Response):
    result = service(request, response).detail(identifier)
    if result is None:
        raise HTTPException(404, 'Live location not found')
    return result


@router.get('/live/locations/{identifier}/insights')
def location_insights(identifier: str, request: Request, response: Response):
    from app.services.live.insights import assess
    result = service(request, response).detail(identifier)
    if result is None:
        raise HTTPException(404, 'Live location not found')
    return assess(result)


@router.get('/live/locations/{identifier}/observations', response_model=list[LiveDetail])
def observations(identifier: str, request: Request, response: Response, limit: Annotated[int, Query(ge=1, le=168)] = 24):
    result = service(request, response).observations(identifier, limit)
    if result is None:
        raise HTTPException(404, 'Live location not found')
    return result


@router.get('/admin/live/summary', response_model=LiveSummary, dependencies=[Depends(require_admin)])
def summary(request: Request, response: Response):
    # Only counts, public measurement metadata and mapping issues; no raw payloads or internal errors.
    live = service(request, response)
    summary = live.summary()
    return summary


@router.get('/live/events')
async def live_events(request: Request):
    """Public read-only invalidations over the existing server authorization boundary."""
    hub = request.app.state.live_realtime

    async def stream():
        queue = await hub.subscribe()
        try:
            yield 'retry: 5000\n\n'
            lease_end = monotonic() + 300
            while monotonic() < lease_end and not await request.is_disconnected():
                try:
                    event, data = await asyncio.wait_for(queue.get(), timeout=15)
                    yield 'event: ' + event + '\ndata: ' + json.dumps(data, separators=(',', ':')) + '\n\n'
                except TimeoutError:
                    yield ': keepalive\n\n'
        finally:
            await hub.unsubscribe(queue)

    return StreamingResponse(stream(), media_type='text/event-stream', headers={
        'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no', 'Connection': 'keep-alive',
    })
